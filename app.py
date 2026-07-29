"""
MovieFlix Web Terminal — Flask + WebSocket backend
Browser-based terminal powered by xterm.js. No Playwright.
Fits Render free plan (512 MB RAM). Fully responsive tables.
"""
# Gevent monkey-patch must be first
try:
    from gevent import monkey; monkey.patch_all()
except ImportError:
    pass

import io, json, os, random, time, threading
import requests

from flask import Flask, render_template
from flask_sock import Sock
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.align import Align
from rich import box
from rich.rule import Rule
import pyfiglet

import moviesflix_core as core

# ── Flask ─────────────────────────────────────────────────────────────────────
app  = Flask(__name__)
sock = Sock(app)

# ── Keep-Alive (Prevents Render Free Tier Sleep) ──────────────────────────────
_keepalive_started = False

def _keep_alive():
    """Periodically ping the application URL every 10 minutes to stay awake 24/7."""
    time.sleep(15)  # Wait for server startup
    url = os.environ.get("RENDER_EXTERNAL_URL") or os.environ.get("SELF_URL")
    if not url:
        return
    while True:
        try:
            requests.get(url, timeout=10)
        except Exception:
            pass
        time.sleep(600)  # Ping every 10 minutes (Render sleeps after 15m)

@app.before_request
def _start_keepalive_once():
    global _keepalive_started
    if not _keepalive_started:
        _keepalive_started = True
        threading.Thread(target=_keep_alive, daemon=True).start()

# ── Palette ───────────────────────────────────────────────────────────────────
G  = "#00ff41"
C  = "#00d4ff"
M  = "#ff00ff"
R  = "#ff0040"
Y  = "#ffd700"
DG = "#0a5f1c"
DM = "#333333"

BANNER_WIDE = r"""
 ███╗   ███╗ ██████╗ ██╗   ██╗██╗███████╗███████╗██╗     ██╗██╗  ██╗
 ████╗ ████║██╔═══██╗██║   ██║██║██╔════╝██╔════╝██║     ██║╚██╗██╔╝
 ██╔████╔██║██║   ██║██║   ██║██║█████╗  █████╗  ██║     ██║ ╚███╔╝ 
 ██║╚██╔╝██║██║   ██║╚██╗ ██╔╝██║██╔══╝  ██╔══╝  ██║     ██║ ██╔██╗ 
 ██║ ╚═╝ ██║╚██████╔╝ ╚████╔╝ ██║███████╗██║     ███████╗██║██╔╝ ██╗
 ╚═╝     ╚═╝ ╚═════╝   ╚═══╝  ╚═╝╚══════╝╚═╝     ╚══════╝╚═╝╚═╝  ╚═╝
"""

def rhex(n=8): return "".join(random.choice("0123456789abcdef") for _ in range(n))
def rip():     return ".".join(str(random.randint(1, 254)) for _ in range(4))


# ── WebSocket file wrapper ────────────────────────────────────────────────────
class WSFile(io.RawIOBase):
    def __init__(self, ws): self.ws = ws

    def write(self, text):
        if not text: return 0
        text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\r\n')
        try: self.ws.send(text)
        except: pass
        return len(text)

    def flush(self): pass
    def isatty(self): return True
    def fileno(self): raise io.UnsupportedOperation("fileno")


# ── Terminal Session ──────────────────────────────────────────────────────────
class TerminalSession:
    def __init__(self, ws, cols=100, rows=24):
        self.ws   = ws
        self.cols = max(40, min(220, cols))
        self.rows = rows
        self._ibuf: list = []
        self._last_url = None
        self._wsfile   = WSFile(ws)
        self.console   = Console(
            file=self._wsfile, force_terminal=True,
            width=self.cols, color_system="truecolor", highlight=False,
        )

    # ── Width helpers ─────────────────────────────────────────────────────────
    @property
    def is_narrow(self) -> bool:
        """Narrow terminal (mobile/portrait) — cols < 70."""
        return self.cols < 70

    @property
    def is_very_narrow(self) -> bool:
        """Very narrow (small phone) — cols < 50."""
        return self.cols < 50

    def _cap(self, text: str, n: int) -> str:
        """Truncate text to n chars with ellipsis."""
        return text if len(text) <= n else text[:n - 1] + "…"

    # ── Raw I/O ───────────────────────────────────────────────────────────────
    def send(self, text: str):
        text = text.replace('\r\n', '\n').replace('\r', '\n').replace('\n', '\r\n')
        try: self.ws.send(text)
        except: pass

    def _next_char(self) -> str:
        while True:
            if self._ibuf: return self._ibuf.pop(0)
            data = self.ws.receive()
            if data is None: raise ConnectionError("disconnected")
            if data and data[0] == '{':
                try:
                    msg = json.loads(data)
                    if msg.get('t') == 'resize':
                        self.cols = max(40, min(220, int(msg.get('c', self.cols))))
                        self.rows = max(10, min(60,  int(msg.get('r', self.rows))))
                        self.console._width = self.cols
                    elif msg.get('t') == 'ping':
                        continue
                except: pass
            for ch in data: self._ibuf.append(ch)
            if self._ibuf: return self._ibuf.pop(0)

    def readline(self) -> str:
        buf = ""
        while True:
            ch = self._next_char()
            if ch in ('\r', '\n'):
                self.send('\r\n'); return buf
            elif ch in ('\x7f', '\x08'):
                if buf: buf = buf[:-1]; self.send('\b \b')
            elif ch == '\x03':
                self.send('^C\r\n'); return ''
            elif ch == '\x1b': pass   # swallow escape sequences
            elif ch and len(ch) == 1 and ord(ch) >= 32:
                buf += ch; self.send(ch)

    def input(self, prompt: str = "") -> str:
        if prompt: self.console.print(prompt, end="")
        return self.readline()

    def cprint(self, *a, **kw): self.console.print(*a, **kw)

    # ── UX helpers ────────────────────────────────────────────────────────────
    def clear(self): self.send('\033[2J\033[H')

    def hacker_spin(self, msg: str, secs: float = 1.2):
        fr = ['⠋','⠙','⠹','⠸','⠼','⠴','⠦','⠧','⠇','⠏']
        end, i = time.time() + secs, 0
        while time.time() < end:
            self.send(f'\r  \033[38;2;0;255;65m{fr[i%len(fr)]} {msg}\033[0m')
            time.sleep(0.1); i += 1
        self.send('\r' + ' ' * (len(msg) + 6) + '\r')

    def scan_lines(self, steps: list, delay: float = 0.3):
        for s in steps:
            self.cprint(f"  [{DG}]>> {s}[/]"); time.sleep(delay)

    # ── Banner (3 tiers: wide / medium / compact) ─────────────────────────────
    def _simple_banner(self):
        """Text-only banner for very narrow terminals (cols < 50)."""
        pad = max(0, (self.cols - 22) // 2)
        sp  = " " * pad
        self.cprint(f"[{DG}]{sp}╔════════════════════╗[/]")
        self.cprint(f"[{DG}]{sp}║[/][bold {G}]  M·O·V·I·E·F·L·I·X  [/][{DG}]║[/]")
        self.cprint(f"[{DG}]{sp}║[/][{DG}]  HACKER TERMINAL v2  [/][{DG}]║[/]")
        self.cprint(f"[{DG}]{sp}╚════════════════════╝[/]")

    def print_banner(self):
        self.clear()
        if self.cols >= 76:
            self.cprint(f"[bold {G}]{BANNER_WIDE}[/]", highlight=False)
        elif self.cols >= 50:
            try:
                mid = pyfiglet.figlet_format("MFLIX", font="small")
                self.cprint(f"[bold {G}]{mid}[/]", highlight=False)
            except Exception:
                self._simple_banner()
        else:
            self._simple_banner()

        self.cprint(Align.center(
            f"[bold {C}][ Hack & Play — by \"Rohit G\" ][/]\n"
            f"[{DG}]Browser Terminal · VLC Streaming · No Manual Clicks[/]"
        ))
        self.cprint(Align.center(
            f"[{DM}]NODE:{rip()}  SID:0x{rhex(10)}  PROTO:VIDEASY/TLS[/]"
        ))
        self.cprint()

    # ── Responsive Results Table ──────────────────────────────────────────────
    def show_results(self, items: list, mtype: str = "movie"):
        if not items:
            self.cprint(f"[{R}]No results found.[/]"); return None

        cap = min(15, len(items))

        if self.is_narrow:
            # Compact: # | TITLE | YEAR  — fits ~44 chars → any mobile
            t = Table(
                title=f"[bold {C}]RESULTS — {len(items)} FOUND[/]",
                box=box.SIMPLE_HEAD, border_style=G,
                header_style=f"bold {C}", show_lines=False, padding=(0, 1),
            )
            title_w = max(16, self.cols - 14)   # dynamic width
            t.add_column("#",     style=f"bold {M}", width=3, justify="right")
            t.add_column("TITLE", style=f"bold {G}", max_width=title_w)
            t.add_column("YEAR",  style=Y, width=4)
            for i, item in enumerate(items[:cap], 1):
                nm = item.get("title" if mtype == "movie" else "name", "?")
                dt = (item.get("release_date" if mtype == "movie" else "first_air_date", "") or "")
                t.add_row(str(i), nm, dt[:4] or "—")
        else:
            # Full: # | TITLE | YEAR | RATING | ID
            t = Table(
                title=f"[bold {C}]SCAN RESULTS — {len(items)} TARGETS[/]",
                box=box.HEAVY_EDGE, border_style=G,
                header_style=f"bold {C}", show_lines=True,
            )
            t.add_column("#",      style=f"bold {M}", width=4, justify="right")
            t.add_column("TITLE",  style=f"bold {G}", min_width=20, max_width=38)
            t.add_column("YEAR",   style=Y, width=6)
            t.add_column("RATING", style=C, width=10)
            t.add_column("ID",     style=DG, width=8)
            for i, item in enumerate(items[:cap], 1):
                nm  = item.get("title" if mtype == "movie" else "name", "Unknown")
                dt  = (item.get("release_date" if mtype == "movie" else "first_air_date", "") or "")
                yr  = dt[:4] or "—"
                rtg = item.get("vote_average", 0)
                stars = "".join(["★" if j < int(rtg / 2) else "☆" for j in range(5)])
                t.add_row(str(i), nm, yr, f"{stars} {rtg:.1f}", str(item.get("id", "")))

        self.cprint(t)
        try:
            r = self.input(f"\n[bold {C}]SELECT [1-{cap}] (0=back) >> [/]")
            if r.strip() == "0": return None
            idx = int(r.strip()) - 1
            if 0 <= idx < cap: return items[idx]
        except (ValueError, IndexError): pass
        self.cprint(f"[{R}]Invalid selection[/]"); return None

    # ── Responsive Episode Picker ─────────────────────────────────────────────
    def pick_episode(self, tmdb_id: int, show_title: str):
        self.hacker_spin("Scanning show metadata...", 0.7)
        det     = core.tmdb_details(tmdb_id, "tv")
        seasons = [s for s in det.get("seasons", []) if s.get("season_number", 0) > 0]
        if not seasons:
            self.cprint(f"[{R}]No seasons found.[/]"); return None

        show_lbl = self._cap(show_title, 22 if self.is_narrow else 40)

        if self.is_narrow:
            st = Table(
                title=f"[bold {C}]{show_lbl.upper()} — SEASONS[/]",
                box=box.SIMPLE_HEAD, border_style=G,
                header_style=f"bold {C}", show_lines=False, padding=(0, 1),
            )
            st.add_column("#",      style=f"bold {M}", width=3, justify="right")
            st.add_column("SEASON", style=f"bold {G}", min_width=10)
            st.add_column("EPS",    style=Y, width=4)
            for s in seasons:
                sn = s.get("season_number", 0)
                st.add_row(str(sn), f"Season {sn}", str(s.get("episode_count", "?")))
        else:
            st = Table(
                title=f"[bold {C}]{show_lbl.upper()} — SEASONS[/]",
                box=box.HEAVY_EDGE, border_style=G,
                header_style=f"bold {C}", show_lines=True,
            )
            st.add_column("#",         style=f"bold {M}", width=4, justify="right")
            st.add_column("SEASON",    style=f"bold {G}", min_width=14)
            st.add_column("EPISODES",  style=Y, width=10)
            st.add_column("PREMIERED", style=C, width=12)
            for s in seasons:
                sn = s.get("season_number", 0)
                st.add_row(str(sn), f"Season {sn}",
                           str(s.get("episode_count", "?")),
                           (s.get("air_date") or "—")[:10])

        self.cprint(st)
        try:
            sn = int(self.input(f"\n[bold {C}]SEASON (0=back) >> [/]").strip())
            if sn == 0: return None
        except ValueError: return None

        self.hacker_spin(f"Loading Season {sn} episodes...", 0.7)
        eps = core.tmdb_season(tmdb_id, sn).get("episodes", [])
        if not eps:
            self.cprint(f"[{R}]No episodes found.[/]"); return None

        ep_title_w = max(18, self.cols - 12)

        if self.is_narrow:
            et = Table(
                title=f"[bold {C}]S{sn:02d} — {len(eps)} EPISODES[/]",
                box=box.SIMPLE_HEAD, border_style=G,
                header_style=f"bold {C}", show_lines=False, padding=(0, 1),
            )
            et.add_column("#",       style=f"bold {M}", width=3, justify="right")
            et.add_column("EPISODE", style=f"bold {G}", max_width=ep_title_w)
            for ep in eps:
                en = ep.get("episode_number", 0)
                nm = ep.get("name", f"Episode {en}")
                et.add_row(str(en), f"E{en:02d}: {nm}")
        else:
            et = Table(
                title=f"[bold {C}]SEASON {sn} — {len(eps)} EPISODES[/]",
                box=box.HEAVY_EDGE, border_style=G,
                header_style=f"bold {C}", show_lines=True,
            )
            et.add_column("#",       style=f"bold {M}", width=4, justify="right")
            et.add_column("EPISODE", style=f"bold {G}", min_width=28, max_width=42)
            et.add_column("RATING",  style=Y, width=8)
            et.add_column("AIRED",   style=C, width=12)
            for ep in eps:
                en = ep.get("episode_number", 0)
                nm = ep.get("name", f"Episode {en}")
                rt = ep.get("vote_average", 0)
                et.add_row(str(en), f"E{en:02d}: {nm}",
                           f"★ {rt:.1f}" if rt else "—",
                           (ep.get("air_date") or "—")[:10])

        self.cprint(et)
        try:
            en = int(self.input(f"\n[bold {C}]EPISODE (0=back) >> [/]").strip())
            if en == 0: return None
            if 1 <= en <= len(eps): return (sn, en)
        except ValueError: pass
        self.cprint(f"[{R}]Invalid selection[/]"); return None

    # ── Play Content ──────────────────────────────────────────────────────────
    def play_content(self, tmdb_id: int, mtype: str = "movie",
                     title: str = None, year: str = None,
                     season: int = None, episode: int = None):
        if not (title and year):
            self.hacker_spin("Acquiring target metadata...", 0.8)
            det = core.tmdb_details(tmdb_id, mtype)
            if mtype == "movie":
                title = title or det.get("title", f"Movie {tmdb_id}")
                year  = year  or (det.get("release_date") or "")[:4]
            else:
                title = title or det.get("name", f"Show {tmdb_id}")
                year  = year  or (det.get("first_air_date") or "")[:4]

        display = title
        if season and episode: display = f"{title} S{season:02d}E{episode:02d}"

        self.cprint()
        self.cprint(Panel(
            f"[bold {C}]>>> {self._cap(display, self.cols - 8)}[/]\n"
            f"[{DG}]TMDB:{tmdb_id}  YEAR:{year or '?'}  TYPE:{mtype.upper()}[/]",
            border_style=M, title=f"[bold {G}]TARGET LOCKED[/]",
            subtitle=f"[{DG}]0x{rhex(16)}[/]", box=box.DOUBLE_EDGE,
        ))

        fake_logs = [
            "Decrypting AES-256 payload...", "Analysing WebRTC leak vectors...",
            "Intercepting XHR responses...",  "Bypassing Cloudflare shield...",
            "Extracting HLS manifest...",     "Mapping chunk fragments...",
            "Resolving m3u8 master playlist...",
        ]

        def progress_cb(msg: str):
            self.cprint(f"  [{DG}]>> [0x{rhex(8)}] {msg}[/]")
            if random.random() < 0.5:
                self.cprint(f"  [{DG}]>> [0x{rhex(8)}] {random.choice(fake_logs)}[/]")

        self.cprint(f"\n[bold {G}][ STREAM CAPTURE ] Initialising extraction...[/]")
        self.scan_lines(["Connecting to Videasy CDN...",
                          "Probing HLS endpoint...",
                          "Launching extraction module..."], 0.3)

        result     = core.extract_stream(tmdb_id, mtype, season, episode, progress_cb)
        stream_url = result.get("stream_url")
        embed_url  = result.get("embed_url")
        method     = result.get("method")

        if stream_url:
            self._show_stream_url(display, stream_url, method)
        else:
            self._show_fallback(display, embed_url)

    def _show_stream_url(self, title: str, url: str, method: str):
        self.cprint()
        # OSC 8 hyperlink — clickable in xterm.js web-links addon
        self.send(f"\033]8;;{url}\007{url}\033]8;;\007\r\n")

        url_display = self._cap(url, self.cols - 6)
        if self.is_narrow:
            self.cprint(Panel(
                f"[bold {G}]✔ STREAM READY[/]\n\n"
                f"[{C}]Method:[/] [{Y}]{method}[/]\n\n"
                f"[bold {Y}]{url_display}[/]\n\n"
                f"[bold {C}]↓ Use the PLAY VIDEO button below[/]",
                border_style=G,
                title=f"[bold {G}]STREAM: {self._cap(title, 20)}[/]",
                box=box.DOUBLE_EDGE,
            ))
        else:
            sep = "─" * min(self.cols - 4, 54)
            self.cprint(Panel(
                f"[bold {G}]✔  STREAM READY[/]\n\n"
                f"[{C}]Method :[/] [{Y}]{method}[/]\n\n"
                f"[{C}]URL :[/]\n[bold {Y}]{url}[/]\n\n"
                f"[{G}]{sep}[/]\n"
                f"[bold {C}]USE THE BUTTON BELOW:[/]\n"
                f"[{DG}]  ▶ PLAY VIDEO   — watch right here in browser[/]",
                border_style=G,
                title=f"[bold {G}]NOW STREAMING: {self._cap(title, 36)}[/]",
                box=box.DOUBLE_EDGE,
            ))

        # Signal browser JS → show the URL action strip
        self.send(f"\033]1337;StreamURL={url}\007")
        self.cprint(f"\n[{DG}]↑ Use the PLAY VIDEO button at the bottom of screen[/]")

    def _show_fallback(self, title: str, embed_url: str):
        self.cprint()
        if self.is_narrow:
            self.cprint(Panel(
                f"[{Y}]Direct stream unavailable.[/]\n\n"
                f"[bold {C}]Watch in BROWSER:[/]\n"
                f"[bold {Y}]{self._cap(embed_url, self.cols - 6)}[/]",
                border_style=Y,
                title=f"[bold {Y}]FALLBACK: {self._cap(title, 18)}[/]",
                box=box.DOUBLE_EDGE,
            ))
        else:
            self.cprint(Panel(
                f"[{Y}]Direct stream extraction unavailable.[/]\n\n"
                f"[bold {C}]OPTION 1 — Watch in BROWSER:[/]\n"
                f"[bold {Y}]{embed_url}[/]",
                border_style=Y,
                title=f"[bold {Y}]FALLBACK OPTIONS: {title}[/]",
                box=box.DOUBLE_EDGE,
            ))
        self.send(f"\033]1337;StreamURL={embed_url}\007")
        self.cprint(f"\n[{DG}]↑ Tap the native buttons below to play ↓[/]")

    # ── Flow Controllers ──────────────────────────────────────────────────────
    def flow_search(self, mtype: str = "movie"):
        label = "MOVIE" if mtype == "movie" else "TV SHOW"
        self.cprint(Rule(f"[bold {C}]SEARCH {label}[/]", style=G))
        q = self.input(f"\n[bold {C}]ENTER {label} NAME >> [/]").strip()
        if not q: return
        self.hacker_spin(f"Scanning TMDB for '{q}'...", 0.8)
        results = core.tmdb_search(q, mtype)
        item    = self.show_results(results, mtype)
        if not item: return
        tid = item["id"]
        if mtype == "movie":
            self.play_content(tid, "movie")
        else:
            name   = item.get("name", f"Show {tid}")
            result = self.pick_episode(tid, name)
            if result: self.play_content(tid, "tv", season=result[0], episode=result[1])

    def flow_browse(self, category: str = "popular", mtype: str = "movie"):
        lbl  = "POPULAR"  if category == "popular" else "TRENDING"
        tlbl = "MOVIES"   if mtype    == "movie"   else "TV SHOWS"
        self.cprint(Rule(f"[bold {C}]{lbl} {tlbl}[/]", style=G))
        self.hacker_spin("Fetching data from TMDB...", 0.7)
        results = core.tmdb_popular(mtype) if category == "popular" else core.tmdb_trending(mtype)
        item    = self.show_results(results, mtype)
        if not item: return
        tid = item["id"]
        if mtype == "movie":
            self.play_content(tid, "movie")
        else:
            name   = item.get("name", f"Show {tid}")
            result = self.pick_episode(tid, name)
            if result: self.play_content(tid, "tv", season=result[0], episode=result[1])

    def flow_random(self):
        self.cprint(Rule(f"[bold {C}]RANDOM PICK[/]", style=G))
        self.hacker_spin("Rolling quantum dice...", 0.8)
        movies = core.tmdb_popular("movie") or core.tmdb_trending("movie")
        if not movies: return
        m = random.choice(movies)
        overview = (m.get('overview', 'No overview'))[:200 if self.is_narrow else 300]
        self.cprint(Panel(
            f"[bold {G}]{self._cap(m.get('title','Unknown'), self.cols - 8)}[/] "
            f"[{Y}]({(m.get('release_date','') or '')[:4]})[/]\n\n"
            f"[{DG}]{overview}[/]\n\n"
            f"[{C}]Rating: [bold {Y}]{m.get('vote_average',0):.1f}[/] / 10[/]",
            border_style=M, title=f"[{C}]RANDOM SELECTION[/]", box=box.DOUBLE_EDGE,
        ))
        if self.input(f"\n[bold {C}]LAUNCH? [y/n] >> [/]").strip().lower() == "y":
            self.play_content(m["id"], "movie")

    def flow_by_id(self):
        self.cprint(Rule(f"[bold {C}]DIRECT ID[/]", style=G))
        mt    = self.input(f"[bold {C}]TYPE [movie/tv] >> [/]").strip().lower()
        mtype = "tv" if mt in ("tv", "show", "series") else "movie"
        raw   = self.input(f"[bold {C}]TMDB ID >> [/]").strip()
        if not raw.isdigit():
            self.cprint(f"[{R}]Invalid ID[/]"); return
        tid = int(raw)
        if mtype == "tv":
            det    = core.tmdb_details(tid, "tv")
            name   = det.get("name", f"Show {tid}")
            result = self.pick_episode(tid, name)
            if result: self.play_content(tid, "tv", season=result[0], episode=result[1])
        else:
            self.play_content(tid, "movie")

    # ── Responsive Main Menu ──────────────────────────────────────────────────
    def main_menu(self):
        while True:
            self.print_banner()

            self.cprint(Panel(
                f"[{C}]TMDB:[/] [bold {G}]CONNECTED[/]   "
                f"[{C}]VIDEASY:[/] [bold {G}]READY[/]   "
                f"[{C}]SID:[/] [{M}]0x{rhex(10)}[/]",
                border_style=DG, box=box.ROUNDED,
            ))
            self.cprint()

            if self.is_narrow:
                # Compact 2-column menu — fits any mobile screen
                menu = Table(
                    box=box.SIMPLE_HEAD, border_style=G,
                    show_header=False, padding=(0, 1),
                )
                menu.add_column("", style=f"bold {M}", width=7)
                menu.add_column("", style=f"bold {G}")
                menu.add_row("[ 1 ]", "SEARCH MOVIE")
                menu.add_row("[ 2 ]", "SEARCH TV SHOW")
                menu.add_row("[ 3 ]", "POPULAR MOVIES")
                menu.add_row("[ 4 ]", "TRENDING MOVIES")
                menu.add_row("[ 5 ]", "POPULAR TV SHOWS")
                menu.add_row("[ 6 ]", "TRENDING TV")
                menu.add_row("[ 7 ]", "RANDOM MOVIE")
                menu.add_row("[ 8 ]", "PLAY BY TMDB ID")
                menu.add_row("[ 0 ]", "EXIT")
            else:
                # Full 3-column menu for desktop
                menu = Table(
                    box=box.SIMPLE_HEAVY, border_style=G,
                    show_header=False, padding=(0, 2),
                )
                menu.add_column("", style=f"bold {M}", width=6)
                menu.add_column("", style=f"bold {G}", min_width=20)
                menu.add_column("", style=DG)
                menu.add_row("[ 1 ]", "SEARCH MOVIE",     "Find & stream any movie")
                menu.add_row("[ 2 ]", "SEARCH TV SHOW",   "Find & stream any series")
                menu.add_row("",      "",                  "")
                menu.add_row("[ 3 ]", "POPULAR MOVIES",   "Top movies right now")
                menu.add_row("[ 4 ]", "TRENDING MOVIES",  "This week's hottest films")
                menu.add_row("[ 5 ]", "POPULAR TV SHOWS", "Top series right now")
                menu.add_row("[ 6 ]", "TRENDING TV",      "This week's hottest shows")
                menu.add_row("",      "",                  "")
                menu.add_row("[ 7 ]", "RANDOM MOVIE",     "Feeling lucky?")
                menu.add_row("[ 8 ]", "PLAY BY TMDB ID",  "Direct ID injection")
                menu.add_row("[ 0 ]", "EXIT",             "Terminate session")

            self.cprint(Panel(
                menu, title=f"[bold {C}]COMMAND CENTER[/]",
                border_style=G, box=box.DOUBLE_EDGE,
            ))

            ch = self.input(f"\n[bold {C}]COMMAND >> [/]").strip()

            if   ch == "0": break
            elif ch == "1": self.flow_search("movie")
            elif ch == "2": self.flow_search("tv")
            elif ch == "3": self.flow_browse("popular",  "movie")
            elif ch == "4": self.flow_browse("trending", "movie")
            elif ch == "5": self.flow_browse("popular",  "tv")
            elif ch == "6": self.flow_browse("trending", "tv")
            elif ch == "7": self.flow_random()
            elif ch == "8": self.flow_by_id()
            else: self.cprint(f"[{R}]Unknown command: {ch}[/]")

            self.input(f"\n[{DG}]Press ENTER to return...[/]")

        self.cprint(f"\n[bold {R}]Session terminated. Stay in the shadows.\n[/]")

    def run(self):
        try: self.main_menu()
        except ConnectionError: pass
        except KeyboardInterrupt: pass
        except Exception as e:
            try: self.send(f'\r\n\033[31mFATAL: {e}\033[0m\r\n')
            except: pass


# ── Routes ────────────────────────────────────────────────────────────────────
@app.route("/")
def index(): return render_template("index.html")

@sock.route("/terminal")
def terminal_ws(ws):
    cols, rows = 100, 24
    try:
        init = ws.receive()
        if init and init.startswith('{'):
            msg = json.loads(init)
            if msg.get('t') == 'size':
                cols = max(40, min(220, int(msg.get('c', 100))))
                rows = max(10, min(60,  int(msg.get('r', 24))))
    except Exception: pass
    
    TerminalSession(ws, cols=cols, rows=rows).run()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
