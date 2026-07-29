"""
MovieFlix Core — TMDB API + lightweight stream extraction
No Playwright. Uses yt-dlp subprocess + HTTP fallback → fits 512MB RAM.
"""

import base64
import re
import subprocess
import sys
from typing import Optional, Dict

import requests

# ── Config ────────────────────────────────────────────────────────────────────
_OBFUSCATED_KEY = b"M2IyNDgzYjkzOTRiYWQ5Mjg2ODAzNzc5MjM5ZTc0OGY="
TMDB_KEY    = base64.b64decode(_OBFUSCATED_KEY).decode()
TMDB_BASE   = "https://api.themoviedb.org/3"
VIDEASY_NET = "https://player.videasy.net"
VIDEASY_TO  = "https://player.videasy.to"
ARISE_URL   = "https://arise-str.vercel.app"

# ── HTTP Session ──────────────────────────────────────────────────────────────
_sess = requests.Session()
_sess.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/125.0.0.0 Safari/537.36"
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


# ── TMDB API ──────────────────────────────────────────────────────────────────
def tmdb(endpoint, extra=None):
    p = {"api_key": TMDB_KEY}
    if extra:
        p.update(extra)
    j, _, _ = _get(f"{TMDB_BASE}{endpoint}", p)
    return j


def tmdb_search(query: str, mtype: str = "movie"):
    res_global = tmdb(f"/search/{mtype}", {"query": query}).get("results", [])
    res_india  = tmdb(f"/search/{mtype}", {"query": query, "region": "IN"}).get("results", [])
    seen, merged = set(), []
    for r in (res_global + res_india):
        rid = r.get("id")
        if rid and rid not in seen:
            seen.add(rid)
            merged.append(r)
    return merged


def tmdb_details(tmdb_id: int, mtype: str = "movie"):
    return tmdb(f"/{mtype}/{tmdb_id}", {"append_to_response": "external_ids"})


def tmdb_season(tmdb_id: int, season: int):
    return tmdb(f"/tv/{tmdb_id}/season/{season}")


def tmdb_popular(mtype: str = "movie"):
    return tmdb(f"/{mtype}/popular").get("results", [])


def tmdb_trending(mtype: str = "movie"):
    return tmdb(f"/trending/{mtype}/week").get("results", [])


# ── Stream URL Builder ────────────────────────────────────────────────────────
def build_videasy_url(tmdb_id: int, mtype: str,
                      season=None, episode=None) -> str:
    if mtype == "movie":
        return f"{VIDEASY_NET}/movie/{tmdb_id}"
    ep_part = f"/{season}/{episode}" if season and episode else ""
    return f"{VIDEASY_NET}/tv/{tmdb_id}{ep_part}"


def build_arise_url(tmdb_id: int, mtype: str) -> str:
    seg = "movie" if mtype == "movie" else "tv"
    return f"{ARISE_URL}/{seg}/{tmdb_id}"


# ── Extraction Methods ────────────────────────────────────────────────────────
def ytdlp_extract(url: str, progress_cb=None) -> Optional[str]:
    """Run yt-dlp as subprocess to extract a direct stream URL."""
    if progress_cb:
        progress_cb("Running yt-dlp extractor...")
    try:
        cmd = [
            sys.executable, "-m", "yt_dlp",
            "-g", "--no-warnings", "--no-check-certificates",
            "--add-header", f"Origin:{VIDEASY_TO}",
            "--add-header", f"Referer:{VIDEASY_TO}/",
            "--user-agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            url,
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if r.returncode == 0 and r.stdout.strip():
            lines = [ln for ln in r.stdout.strip().split("\n")
                     if ln.startswith("http")]
            if lines:
                if progress_cb:
                    progress_cb("Stream URL extracted via yt-dlp!")
                return lines[0]
        if progress_cb:
            progress_cb("yt-dlp: no direct stream found")
    except FileNotFoundError:
        if progress_cb:
            progress_cb("yt-dlp not available")
    except subprocess.TimeoutExpired:
        if progress_cb:
            progress_cb("yt-dlp timed out")
    except Exception as e:
        if progress_cb:
            progress_cb(f"yt-dlp error: {e}")
    return None


def http_extract(url: str, progress_cb=None) -> Optional[str]:
    """Try to find m3u8 URLs via HTTP request + regex."""
    if progress_cb:
        progress_cb("Intercepting HTTP stream packets...")
    try:
        headers = {
            "Origin": VIDEASY_TO,
            "Referer": VIDEASY_TO + "/",
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 Chrome/125.0.0.0 Safari/537.36"
            ),
        }
        r = _sess.get(url, headers=headers, timeout=20)
        pattern = re.compile(r'https?://[^\s\'"<>]+\.m3u8[^\s\'"<>]*')
        matches = pattern.findall(r.text)
        if matches:
            if progress_cb:
                progress_cb(f"HLS manifest located — {len(matches)} endpoint(s)")
            return matches[0]
        if progress_cb:
            progress_cb("No m3u8 found in page source")
    except Exception as e:
        if progress_cb:
            progress_cb(f"HTTP intercept failed: {e}")
    return None


# ── Master Extraction Pipeline ────────────────────────────────────────────────
def extract_stream(tmdb_id: int, mtype: str,
                   season=None, episode=None,
                   progress_cb=None) -> Dict:
    """
    Try all extraction methods in order.
    Returns dict:
      stream_url : direct .m3u8 URL (or None)
      embed_url  : Videasy embed URL (always present)
      arise_url  : Arise fallback URL (always present)
      method     : method that succeeded
    """
    videasy_url = build_videasy_url(tmdb_id, mtype, season, episode)
    arise_url   = build_arise_url(tmdb_id, mtype)

    result = {
        "stream_url": None,
        "embed_url":  videasy_url,
        "arise_url":  arise_url,
        "method":     "embed-fallback",
    }

    # Method 1: yt-dlp (best chance, handles many CDNs)
    stream = ytdlp_extract(videasy_url, progress_cb)
    if stream:
        result["stream_url"] = stream
        result["method"]     = "yt-dlp"
        return result

    # Method 2: HTTP page scrape for m3u8
    stream = http_extract(videasy_url, progress_cb)
    if stream:
        result["stream_url"] = stream
        result["method"]     = "http-intercept"
        return result

    if progress_cb:
        progress_cb("Returning embed URL — use VLC 'Open Network Stream'")
    return result
