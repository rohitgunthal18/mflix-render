#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MovieFlix v2.0 - Terminal Hacker Movie & TV Player
Direct VLC playback via Playwright m3u8 interception or yt-dlp
"""

import json
import sys
import os
import time
import subprocess
import random
import re
import base64
from typing import Optional, List, Dict, Tuple

# ============================================================
# AUTO-INSTALL DEPENDENCIES
# ============================================================
def _install(pkg):
    subprocess.check_call(
        [sys.executable, "-m", "pip", "install", pkg, "-q", "--disable-pip-version-check"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )

for _p in ["requests", "rich", "pyfiglet"]:
    try:
        __import__(_p)
    except ImportError:
        print(f"Installing {_p}...")
        _install(_p)

def _ensure_playwright():
    """Install playwright + chromium on first use."""
    try:
        from playwright.sync_api import sync_playwright
        return True
    except ImportError:
        pass
    try:
        _install("playwright")
        subprocess.check_call(
            [sys.executable, "-m", "playwright", "install", "chromium", "--with-deps"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        return True
    except Exception:
        return False

import requests
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.align import Align
from rich import box
from rich.rule import Rule
import pyfiglet

# ============================================================
# WINDOWS ANSI ENABLE
# ============================================================
if os.name == "nt":
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleMode(
            ctypes.windll.kernel32.GetStdHandle(-11), 7
        )
    except Exception:
        pass

# ============================================================
# THEME
# ============================================================
console = Console()
G   = "#00ff41"   # neon green
C   = "#00d4ff"   # cyan
M   = "#ff00ff"   # magenta
R   = "#ff0040"   # red
Y   = "#ffd700"   # gold
DG  = "#0a5f1c"   # dim green
DM  = "#333333"   # dim grey

# ============================================================
# CONFIG
# ============================================================
_OBFUSCATED_KEY = b"M2IyNDgzYjkzOTRiYWQ5Mjg2ODAzNzc5MjM5ZTc0OGY="
TMDB_KEY      = base64.b64decode(_OBFUSCATED_KEY).decode("utf-8")
TMDB_BASE     = "https://api.themoviedb.org/3"
VIDEASY_NET   = "https://player.videasy.net"
VIDEASY_TO    = "https://player.videasy.to"
ARISE_URL     = "https://arise-str.vercel.app"

VLC_PATHS = [
    r"C:\Program Files\VideoLAN\VLC\vlc.exe",
    r"C:\Program Files (x86)\VideoLAN\VLC\vlc.exe",
]

# ============================================================
# UTILITIES
# ============================================================
def clear():
    os.system("cls" if os.name == "nt" else "clear")

def rhex(n=8):
    return "".join(random.choice("0123456789abcdef") for _ in range(n))

def rip():
    return ".".join(str(random.randint(1, 254)) for _ in range(4))

def find_vlc() -> Optional[str]:
    for p in VLC_PATHS:
        if os.path.exists(p):
            return p
    try:
        r = subprocess.run(["where", "vlc"], capture_output=True, text=True, timeout=3)
        if r.returncode == 0:
            return r.stdout.strip().split("\n")[0].strip()
    except Exception:
        pass
    return None

def find_mpv() -> Optional[str]:
    paths = [
        r"C:\tools\mpv\mpv.exe",
        r"C:\Program Files\mpv\mpv.exe",
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    try:
        r = subprocess.run(["where", "mpv"], capture_output=True, text=True, timeout=3)
        if r.returncode == 0:
            return r.stdout.strip().split("\n")[0].strip()
    except Exception:
        pass
    return None

def find_ffplay() -> Optional[str]:
    try:
        r = subprocess.run(["where", "ffplay"], capture_output=True, text=True, timeout=3)
        if r.returncode == 0:
            return r.stdout.strip().split("\n")[0].strip()
    except Exception:
        pass
    return None

def hacker_spin(msg: str, secs: float = 1.2):
    with Progress(
        SpinnerColumn("dots2", style=f"bold {G}"),
        TextColumn(f"[{G}]{msg}[/]"),
        console=console, transient=True,
    ) as p:
        p.add_task("", total=None)
        time.sleep(secs)

def scan_lines(steps: List[str], delay=0.3):
    for s in steps:
        console.print(f"  [{DG}]>> {s}[/]")
        time.sleep(delay)

# ============================================================
# ASCII BANNER
# ============================================================
BANNER = r"""
 ███╗   ███╗ ██████╗ ██╗   ██╗██╗███████╗███████╗██╗     ██╗██╗  ██╗
 ████╗ ████║██╔═══██╗██║   ██║██║██╔════╝██╔════╝██║     ██║╚██╗██╔╝
 ██╔████╔██║██║   ██║██║   ██║██║█████╗  █████╗  ██║     ██║ ╚███╔╝ 
 ██║╚██╔╝██║██║   ██║╚██╗ ██╔╝██║██╔══╝  ██╔══╝  ██║     ██║ ██╔██╗ 
 ██║ ╚═╝ ██║╚██████╔╝ ╚████╔╝ ██║███████╗██║     ███████╗██║██╔╝ ██╗
 ╚═╝     ╚═╝ ╚═════╝   ╚═══╝  ╚═╝╚══════╝╚═╝     ╚══════╝╚═╝╚═╝  ╚═╝
"""

def print_banner():
    clear()
    console.print(f"[bold {G}]{BANNER}[/]", highlight=False)
    console.print(Align.center(
        f"[bold {C}][ Hack and play created by \"Rohit G\" ][/]\n"
        f"[{DG}]Direct VLC Stream  |  No Browser  |  No Manual Clicks[/]"
    ))
    console.print(Align.center(
        f"[{DM}]NODE:{rip()}  SESSION:0x{rhex(12)}  PROTO:VIDEASY/TLS[/]"
    ))
    console.print()

# ============================================================
# HTTP SESSION
# ============================================================
_sess = requests.Session()
_sess.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
})

def _get(url, params=None, headers=None, timeout=15):
    h = dict(_sess.headers)
    if headers:
        h.update(headers)
    try:
        r = _sess.get(url, params=params, headers=h, timeout=timeout)
        try:
            return r.json(), r.text, r.status_code
        except Exception:
            return {}, r.text, r.status_code
    except Exception as e:
        return {"_error": str(e)}, "", 0

# ============================================================
# TMDB API
# ============================================================
def tmdb(endpoint, extra=None):
    p = {"api_key": TMDB_KEY}
    if extra:
        p.update(extra)
    j, _, _ = _get(f"{TMDB_BASE}{endpoint}", p)
    return j

def tmdb_search(query, mtype="movie"):
    # Fetch global results
    res_global = tmdb(f"/search/{mtype}", {"query": query}).get("results", [])
    # Fetch India-specific results to prioritize regional releases
    res_india = tmdb(f"/search/{mtype}", {"query": query, "region": "IN"}).get("results", [])
    
    # Merge both lists while keeping unique entries
    seen = set()
    merged = []
    for r in (res_global + res_india):
        rid = r.get("id")
        if rid and rid not in seen:
            seen.add(rid)
            merged.append(r)
    return merged

def tmdb_details(tmdb_id, mtype="movie"):
    return tmdb(f"/{mtype}/{tmdb_id}", {"append_to_response": "external_ids"})

def tmdb_season(tmdb_id, season):
    return tmdb(f"/tv/{tmdb_id}/season/{season}")

def tmdb_popular(mtype="movie"):
    return tmdb(f"/{mtype}/popular").get("results", [])

def tmdb_trending(mtype="movie"):
    return tmdb(f"/trending/{mtype}/week").get("results", [])

# ============================================================
# YT-DLP EXTRACTOR
# ============================================================
def ytdlp_extract(url: str) -> Optional[str]:
    """Try yt-dlp to get a direct stream URL."""
    try:
        r = subprocess.run(
            ["yt-dlp", "-g", "--no-warnings", "--no-check-certificates",
             "--add-header", f"Origin:{VIDEASY_TO}",
             "--add-header", f"Referer:{VIDEASY_TO}/",
             url],
            capture_output=True, text=True, timeout=40,
        )
        if r.returncode == 0 and r.stdout.strip():
            lines = [l for l in r.stdout.strip().split("\n") if l.startswith("http")]
            if lines:
                return lines[0]
    except FileNotFoundError:
        pass
    except Exception:
        pass
    return None

# ============================================================
# PLAYWRIGHT M3U8 INTERCEPTOR  (primary method)
# ============================================================
def playwright_get_stream(videasy_url: str, timeout_s: int = 40) -> Optional[str]:
    """
    Launch Chromium via Playwright, navigate to the Videasy
    embed page, bypass ad overlays with multiple clicks, 
    intercept all network requests, and return the .m3u8 URL.
    """
    try:
        from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
    except ImportError:
        console.print(f"  [{Y}]Installing Playwright (first time only, ~200MB)...[/]")
        if not _ensure_playwright():
            console.print(f"  [{R}]Playwright install failed[/]")
            return None
        try:
            from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
        except ImportError:
            return None

    found_url: Optional[str] = None

    try:
        with sync_playwright() as pw:
            # headless=False avoids some bot detections, we mute audio
            browser = pw.chromium.launch(
                headless=False,
                args=[
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                    "--disable-web-security",
                    "--allow-running-insecure-content",
                    "--mute-audio",
                    "--window-position=-2000,-2000"
                ]
            )
            ctx = browser.new_context(
                extra_http_headers={
                    "Origin": VIDEASY_TO,
                    "Referer": VIDEASY_TO + "/",
                },
                user_agent=(
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/125.0.0.0 Safari/537.36"
                ),
            )
            page = ctx.new_page()

            def on_request(req):
                nonlocal found_url
                u = req.url
                if ".m3u8" in u and found_url is None:
                    found_url = u

            page.on("request", on_request)
            page.goto(videasy_url, wait_until="networkidle", timeout=timeout_s * 1000)
            time.sleep(2)

            # Bypass ad overlays / click to play
            console.print(f"  [{DG}]>> Bypassing CDN firewalls & injecting click payloads...[/]")
            for _ in range(5):
                try:
                    page.mouse.click(400, 300)
                    time.sleep(0.5)
                except:
                    pass

            console.print(f"  [{DG}]>> Sniffing network packets for encrypted STREAMCRYPTO chunk...[/]")
            # Wait up to timeout_s for m3u8 to appear
            deadline = time.time() + timeout_s - 5
            
            fake_logs = [
                "Decrypting AES-256 payload...",
                "Analyzing WebRTC leak vectors...",
                "Intercepting XHR responses...",
                "Bypassing Cloudflare Turnstile...",
                "Extracting HLS manifest...",
                "Mapping chunk fragments...",
                "Resolving m3u8 master playlist..."
            ]
            
            while time.time() < deadline:
                if found_url:
                    break
                if random.random() < 0.25:
                    msg = random.choice(fake_logs)
                    console.print(f"  [{DG}]>> [0x{rhex(8)}] {msg}[/]")
                time.sleep(0.5)

            browser.close()
    except Exception as e:
        console.print(f"  [{Y}]Playwright error: {e}[/]")
        return None

    return found_url

# ============================================================
# MULTI-PLAYER LAUNCHER (VLC, MPV, FFplay)
# ============================================================
def play_in_player(url: str, title: str = "MovieFlix") -> Optional[str]:
    """Tries playing video URL in VLC, then MPV, then FFplay. Returns player name on success."""
    vlc = find_vlc()
    if vlc:
        try:
            cmd = [
                vlc, url,
                f"--meta-title={title}",
                "--no-video-title-show",
                "--http-referrer=" + VIDEASY_TO + "/",
                "--http-user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "--quiet"
            ]
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "VLC"
        except:
            pass

    mpv = find_mpv()
    if mpv:
        try:
            cmd = [
                mpv, url, 
                f"--title={title}", 
                "--http-header-fields=Referer: " + VIDEASY_TO + "/",
                "--user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
                "--no-terminal"
            ]
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "MPV"
        except:
            pass

    ffplay = find_ffplay()
    if ffplay:
        try:
            cmd = [
                ffplay, url, 
                "-window_title", title, 
                "-headers", f"Referer: {VIDEASY_TO}/\r\nUser-Agent: Mozilla/5.0\r\n",
                "-loglevel", "quiet"
            ]
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return "FFplay"
        except:
            pass

    return None

# ============================================================
# MASTER PLAYBACK ENGINE
# ============================================================
def play_content(tmdb_id: int, mtype: str = "movie",
                 title: str = None, year: str = None, imdb_id: str = None,
                 season: int = None, episode: int = None):
    """
    Playback priority chain:
      1. Playwright headless browser -> intercept m3u8 -> VLC  (no browser window)
      2. yt-dlp on Videasy embed URL -> VLC
      3. VLC direct on Videasy embed URL
      4. Browser fallback (Arise page)
    """
    # ─ Resolve metadata if missing ──────────────────────────
    if not all([title, year]):
        hacker_spin("Acquiring target metadata...", 0.8)
        det = tmdb_details(tmdb_id, mtype)
        if mtype == "movie":
            title   = title   or det.get("title", f"Movie {tmdb_id}")
            year    = year    or (det.get("release_date") or "")[:4]
        else:
            title   = title   or det.get("name", f"Show {tmdb_id}")
            year    = year    or (det.get("first_air_date") or "")[:4]
        ext = det.get("external_ids") or {}
        imdb_id = imdb_id or ext.get("imdb_id", "")

    display = title
    if season and episode:
        display = f"{title} S{season:02d}E{episode:02d}"

    # ─ Now-playing panel ────────────────────────────────────
    console.print()
    console.print(Panel(
        f"[bold {C}]>>> {display}[/]\n"
        f"[{DG}]TMDB:{tmdb_id}  IMDB:{imdb_id or 'N/A'}  "
        f"YEAR:{year}  TYPE:{mtype.upper()}[/]",
        border_style=M, title=f"[bold {G}]TARGET LOCKED[/]",
        subtitle=f"[{DG}]0x{rhex(16)}[/]", box=box.DOUBLE_EDGE,
    ))

    has_player = find_vlc() or find_mpv() or find_ffplay()
    if not has_player:
        console.print(f"[bold {R}]NO PLAYER FOUND — VLC, MPV, or FFplay is required for CLI streaming[/]")
        _fallback_browser(tmdb_id, mtype, season, episode)
        return

    # Build Videasy URL (with season/episode for TV)
    if mtype == "movie":
        videasy_url = f"{VIDEASY_NET}/movie/{tmdb_id}"
    else:
        ep_part = f"/{season}/{episode}" if season and episode else ""
        videasy_url = f"{VIDEASY_NET}/tv/{tmdb_id}{ep_part}"

    # ─ METHOD 1: Playwright m3u8 interception ───────────────
    console.print(f"\n[bold {G}][ METHOD 1 ] Playwright Headless Stream Capture[/]")
    scan_lines([
        "Launching headless Chromium browser...",
        f"Navigating to Videasy player: {videasy_url[:60]}...",
        "Intercepting network traffic for HLS stream...",
    ], 0.3)

    stream = playwright_get_stream(videasy_url, timeout_s=45)
    if stream:
        console.print(f"  [bold {G}]m3u8 captured: {stream[:75]}[/]")
        active_player = play_in_player(stream, display)
        if active_player:
            _success(display, active_player)
            return
        else:
            console.print(f"  [{Y}]Failed to launch captured stream in local player[/]")
    else:
        console.print(f"  [{Y}]No m3u8 detected in {45}s (player may need interaction)[/]")

    # ─ METHOD 2: yt-dlp on Videasy embed ────────────────────
    console.print(f"\n[bold {G}][ METHOD 2 ] yt-dlp Stream Extraction[/]")
    console.print(f"  [{DG}]Target: {videasy_url}[/]")
    scan_lines(["Running yt-dlp extractor..."], 0.3)

    stream = ytdlp_extract(videasy_url)
    if stream:
        console.print(f"  [bold {G}]Stream: {stream[:70]}[/]")
        active_player = play_in_player(stream, display)
        if active_player:
            _success(display, active_player)
            return
    else:
        console.print(f"  [{Y}]yt-dlp could not extract stream[/]")

    # ─ METHOD 3: Direct Embed URL ────────────
    console.print(f"\n[bold {G}][ METHOD 3 ] Direct Embed URL[/]")
    console.print(f"  [{DG}]Feeding embed URL directly to player...[/]")
    active_player = play_in_player(videasy_url, display)
    if active_player:
        console.print(f"  [{Y}]{active_player} opened with embed URL — playback depends on codec support[/]")
        _success(display, active_player)
        return

    # ─ METHOD 4: Browser fallback ────────────────────────────
    console.print(f"\n[{Y}]All direct methods exhausted. Launching browser...[/]")
    _fallback_browser(tmdb_id, mtype, season, episode)


def _success(title: str, player_name: str):
    console.print()
    console.print(Panel(
        f"[bold {G}]NOW STREAMING: {title}[/]\n[{DG}]Playing in {player_name}[/]",
        border_style=G, box=box.DOUBLE_EDGE,
    ))


def _fallback_browser(tmdb_id, mtype, season=None, episode=None):
    import webbrowser
    url = f"{ARISE_URL}/{'movie' if mtype == 'movie' else 'tv'}/{tmdb_id}"
    console.print(f"  [{DG}]Opening: {url}[/]")
    webbrowser.open(url)
    console.print(f"  [{Y}]NOTE: Click Play manually in the browser[/]")


# ============================================================
# UI COMPONENTS
# ============================================================
def show_results(items: List[Dict], mtype="movie") -> Optional[Dict]:
    if not items:
        console.print(f"[{R}]No results found.[/]")
        return None

    t = Table(
        title=f"[bold {C}]SCAN RESULTS — {len(items)} TARGETS[/]",
        box=box.HEAVY_EDGE, border_style=G,
        header_style=f"bold {C}", show_lines=True,
    )
    t.add_column("#", style=f"bold {M}", width=4, justify="right")
    t.add_column("TITLE", style=f"bold {G}", min_width=30, max_width=45)
    t.add_column("YEAR", style=Y, width=6)
    t.add_column("RATING", style=C, width=13)
    t.add_column("ID", style=DG, width=8)

    cap = min(15, len(items))
    for i, item in enumerate(items[:cap], 1):
        name = item.get("title" if mtype == "movie" else "name", "Unknown")
        dt   = item.get("release_date" if mtype == "movie" else "first_air_date", "") or ""
        yr   = dt[:4] or "—"
        rtg  = item.get("vote_average", 0)
        stars = "".join(["★" if j < int(rtg / 2) else "☆" for j in range(5)])
        t.add_row(str(i), name, yr, f"{stars} {rtg:.1f}", str(item.get("id", "")))

    console.print(t)
    try:
        r = console.input(f"\n[bold {C}]SELECT TARGET [1-{cap}] (0=back) >> [/]")
        if r.strip() == "0":
            return None
        idx = int(r.strip()) - 1
        if 0 <= idx < cap:
            return items[idx]
    except (ValueError, IndexError):
        pass
    console.print(f"[{R}]Invalid selection[/]")
    return None


def pick_episode(tmdb_id: int, show_title: str) -> Optional[Tuple[int, int]]:
    """Season + episode picker."""
    hacker_spin("Scanning show metadata...", 0.7)
    det = tmdb_details(tmdb_id, "tv")
    seasons = [s for s in det.get("seasons", []) if s.get("season_number", 0) > 0]
    if not seasons:
        console.print(f"[{R}]No seasons found.[/]")
        return None

    # Seasons table
    st = Table(
        title=f"[bold {C}]{show_title.upper()} — SEASONS[/]",
        box=box.HEAVY_EDGE, border_style=G, header_style=f"bold {C}", show_lines=True,
    )
    st.add_column("#", style=f"bold {M}", width=4, justify="right")
    st.add_column("SEASON", style=f"bold {G}", min_width=18)
    st.add_column("EPISODES", style=Y, width=10)
    st.add_column("PREMIERED", style=C, width=12)
    for s in seasons:
        sn = s.get("season_number", 0)
        st.add_row(str(sn), f"Season {sn}", str(s.get("episode_count", "?")),
                   (s.get("air_date") or "—")[:10])
    console.print(st)

    try:
        sn = int(console.input(f"\n[bold {C}]SELECT SEASON (0=back) >> [/]").strip())
        if sn == 0:
            return None
    except ValueError:
        return None

    # Episodes table
    hacker_spin(f"Loading Season {sn} episodes...", 0.7)
    eps = tmdb_season(tmdb_id, sn).get("episodes", [])
    if not eps:
        console.print(f"[{R}]No episodes found.[/]")
        return None

    et = Table(
        title=f"[bold {C}]SEASON {sn} — {len(eps)} EPISODES[/]",
        box=box.HEAVY_EDGE, border_style=G, header_style=f"bold {C}", show_lines=True,
    )
    et.add_column("#", style=f"bold {M}", width=4, justify="right")
    et.add_column("EPISODE", style=f"bold {G}", min_width=35, max_width=55)
    et.add_column("RATING", style=Y, width=10)
    et.add_column("AIRED", style=C, width=12)
    for ep in eps:
        en = ep.get("episode_number", 0)
        nm = ep.get("name", f"Episode {en}")
        rt = ep.get("vote_average", 0)
        et.add_row(str(en), f"E{en:02d}: {nm}",
                   f"★ {rt:.1f}" if rt else "—",
                   (ep.get("air_date") or "—")[:10])
    console.print(et)

    try:
        en = int(console.input(f"\n[bold {C}]SELECT EPISODE (0=back) >> [/]").strip())
        if en == 0:
            return None
        if 1 <= en <= len(eps):
            return (sn, en)
    except ValueError:
        pass
    console.print(f"[{R}]Invalid selection[/]")
    return None

# ============================================================
# FLOW CONTROLLERS
# ============================================================
def flow_search(mtype="movie"):
    label = "MOVIE" if mtype == "movie" else "TV SHOW"
    console.print(Rule(f"[bold {C}]SEARCH {label}[/]", style=G))
    q = console.input(f"\n[bold {C}]KEYWORD >> [/]").strip()
    if not q:
        return
    hacker_spin(f"Scanning TMDB for '{q}'...", 0.8)
    results = tmdb_search(q, mtype)
    item = show_results(results, mtype)
    if not item:
        return
    tid = item["id"]
    if mtype == "movie":
        play_content(tid, "movie")
    else:
        name = item.get("name", f"Show {tid}")
        result = pick_episode(tid, name)
        if result:
            play_content(tid, "tv", season=result[0], episode=result[1])


def flow_browse(category="popular", mtype="movie"):
    label = "POPULAR" if category == "popular" else "TRENDING"
    type_label = "MOVIES" if mtype == "movie" else "TV SHOWS"
    console.print(Rule(f"[bold {C}]{label} {type_label}[/]", style=G))
    hacker_spin("Fetching data...", 0.7)
    results = tmdb_popular(mtype) if category == "popular" else tmdb_trending(mtype)
    item = show_results(results, mtype)
    if not item:
        return
    tid = item["id"]
    if mtype == "movie":
        play_content(tid, "movie")
    else:
        name = item.get("name", f"Show {tid}")
        result = pick_episode(tid, name)
        if result:
            play_content(tid, "tv", season=result[0], episode=result[1])


def flow_random():
    console.print(Rule(f"[bold {C}]RANDOM PICK[/]", style=G))
    hacker_spin("Rolling quantum dice...", 0.8)
    movies = tmdb_popular("movie") or tmdb_trending("movie")
    if not movies:
        return
    m = random.choice(movies)
    console.print(Panel(
        f"[bold {G}]{m.get('title', 'Unknown')}[/] [{Y}]({(m.get('release_date','') or '')[:4]})[/]\n\n"
        f"[{DG}]{(m.get('overview','No overview'))[:300]}[/]\n\n"
        f"[{C}]Rating: [{Y}]{m.get('vote_average',0):.1f}/10[/]",
        border_style=M, title=f"[{C}]RANDOM SELECTION[/]", box=box.DOUBLE_EDGE,
    ))
    if console.input(f"\n[bold {C}]LAUNCH? [y/n] >> [/]").strip().lower() == "y":
        play_content(m["id"], "movie")


def flow_by_id():
    console.print(Rule(f"[bold {C}]DIRECT ID[/]", style=G))
    mt = console.input(f"[bold {C}]TYPE [movie/tv] >> [/]").strip().lower()
    mtype = "tv" if mt in ("tv", "show", "series") else "movie"
    raw = console.input(f"[bold {C}]TMDB ID >> [/]").strip()
    if not raw.isdigit():
        console.print(f"[{R}]Invalid ID[/]")
        return
    tid = int(raw)
    if mtype == "tv":
        det = tmdb_details(tid, "tv")
        name = det.get("name", f"Show {tid}")
        result = pick_episode(tid, name)
        if result:
            play_content(tid, "tv", season=result[0], episode=result[1])
    else:
        play_content(tid, "movie")

# ============================================================
# MAIN MENU
# ============================================================
def main_menu():
    while True:
        print_banner()

        vlc = find_vlc()
        vlc_s = f"[bold {G}]VLC ONLINE[/]" if vlc else f"[bold {R}]VLC OFFLINE[/]"
        console.print(Panel(
            f"{vlc_s}   [{C}]TMDB:[/] [bold {G}]CONNECTED[/]   "
            f"[{C}]VIDEASY:[/] [bold {G}]READY[/]   "
            f"[{C}]SID:[/] [{M}]0x{rhex(10)}[/]",
            border_style=DG, box=box.ROUNDED,
        ))
        console.print()

        menu = Table(box=box.SIMPLE_HEAVY, border_style=G, show_header=False, padding=(0, 2))
        menu.add_column("", style=f"bold {M}", width=5)
        menu.add_column("", style=f"bold {G}", min_width=26)
        menu.add_column("", style=DG)

        menu.add_row("[ 1 ]", "SEARCH MOVIE",     "Find & play any movie")
        menu.add_row("[ 2 ]", "SEARCH TV SHOW",   "Find & play any series")
        menu.add_row("", "", "")
        menu.add_row("[ 3 ]", "POPULAR MOVIES",   "Top movies right now")
        menu.add_row("[ 4 ]", "TRENDING MOVIES",  "This week's hottest films")
        menu.add_row("[ 5 ]", "POPULAR TV SHOWS", "Top series right now")
        menu.add_row("[ 6 ]", "TRENDING TV",      "This week's hottest shows")
        menu.add_row("", "", "")
        menu.add_row("[ 7 ]", "RANDOM MOVIE",     "Feeling lucky?")
        menu.add_row("[ 8 ]", "PLAY BY TMDB ID",  "Direct ID injection")
        menu.add_row("[ 0 ]", "EXIT",             "Terminate session")

        console.print(Panel(
            menu, title=f"[bold {C}]COMMAND CENTER[/]",
            border_style=G, box=box.DOUBLE_EDGE,
        ))

        ch = console.input(f"\n[bold {C}]COMMAND >> [/]").strip()

        if   ch == "0": break
        elif ch == "1": flow_search("movie")
        elif ch == "2": flow_search("tv")
        elif ch == "3": flow_browse("popular", "movie")
        elif ch == "4": flow_browse("trending", "movie")
        elif ch == "5": flow_browse("popular", "tv")
        elif ch == "6": flow_browse("trending", "tv")
        elif ch == "7": flow_random()
        elif ch == "8": flow_by_id()
        else:
            console.print(f"[{R}]Unknown command: {ch}[/]")

        console.input(f"\n[{DG}]Press ENTER to return...[/]")

    clear()
    try:
        bye = pyfiglet.figlet_format("GOODBYE", font="slant")
    except Exception:
        bye = "GOODBYE"
    console.print(f"[bold {R}]{bye}[/]", highlight=False)
    console.print(f"[{G}]Session terminated. Stay in the shadows.\n[/]")

# ============================================================
# ENTRY POINT
# ============================================================
if __name__ == "__main__":
    try:
        if len(sys.argv) > 1:
            q = " ".join(sys.argv[1:])
            print_banner()
            if q.isdigit():
                play_content(int(q), "movie")
            else:
                hacker_spin(f"Searching '{q}'...", 0.5)
                res = tmdb_search(q, "movie")
                sel = show_results(res, "movie")
                if sel:
                    play_content(sel["id"], "movie")
            console.input(f"\n[{DG}]Press ENTER to exit...[/]")
        else:
            main_menu()
    except KeyboardInterrupt:
        console.print(f"\n[bold {R}]Session interrupted.[/]")
        sys.exit(0)
    except Exception as e:
        console.print(f"\n[bold {R}]FATAL: {e}[/]")
        import traceback; traceback.print_exc()
        sys.exit(1)