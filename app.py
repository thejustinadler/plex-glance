"""Standalone Plex image feeds for Glance Scroll."""
import hashlib
import http.client
import ipaddress
import io
import json
import os
import random
import re
import threading
import time
import unicodedata
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, ImageOps

SIZE = (192, 32)
LIMIT = 8 * 1024 * 1024
Image.MAX_IMAGE_PIXELS = 12_000_000
VIEWS = {"plex-now": None, "plex-picks": 0, "plex-picks-2": 1, "plex-picks-3": 2}
MEDIA_PATH = re.compile(r"/library/metadata/[0-9]+(?:/(?:art|thumb|clearLogo)(?:/[0-9]+)?)?\Z")
FONT_CACHE = {}
PALETTE = ((25, 35, 60), (35, 23, 51), (18, 47, 43), (58, 30, 24))


def media_title(item):
    if item.get("type") == "episode":
        return "show", str(item.get("grandparentTitle") or item.get("title") or ""), item.get("grandparentYear")
    return str(item.get("type") or ""), str(item.get("title") or ""), item.get("year")


def artwork_name(item):
    kind, title, year = media_title(item)
    simple = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", simple).strip("-")[:140]
    suffix = "-" + str(year) if re.fullmatch(r"[0-9]{4}", str(year)) else ""
    if kind not in {"movie", "show"} or not slug:
        return None
    return f"{kind}-{slug}{suffix}.png"


def font(size):
    if size not in FONT_CACHE:
        FONT_CACHE[size] = ImageFont.load_default(size=size)
    return FONT_CACHE[size]


def image_bytes(img):
    clean = Image.new("RGB", SIZE)
    clean.paste(img.convert("RGB"))
    out = io.BytesIO()
    clean.save(out, "PNG")
    return out.getvalue()


def render(title, caption, background=None):
    # Supersample typography and artwork; still return one exact-size PNG.
    canvas = Image.new("RGB", (384, 64), (12, 15, 22))
    draw = ImageDraw.Draw(canvas)
    hue = PALETTE[hashlib.sha256(title.encode()).digest()[0] % len(PALETTE)]
    draw.rectangle((213, 0, 383, 63), fill=hue)
    if background:
        try:
            with Image.open(io.BytesIO(background)) as art:
                if art.width * art.height <= Image.MAX_IMAGE_PIXELS:
                    canvas.paste(ImageOps.fit(art.convert("RGB"), (170, 64)), (214, 0))
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    draw.rectangle((0, 0, 5, 63), fill=(233, 166, 68))
    title = " ".join(title.split())[:160]
    for size in (28, 25, 22, 19, 16):
        fitted = font(size)
        if draw.textlength(title, font=fitted) <= 198:
            break
    if draw.textlength(title, font=fitted) > 198:
        while title and draw.textlength(title + "…", font=fitted) > 198:
            title = title[:-1]
        title = title.rstrip() + "…"
    draw.text((13, 8), title, font=fitted, fill=(250, 247, 238))
    draw.text((13, 43), caption, font=font(13), fill=(248, 186, 88))
    return image_bytes(canvas.resize(SIZE, Image.Resampling.LANCZOS))


class Plex:
    def __init__(self, origin, token):
        self.origin = urlsplit(origin)
        if (self.origin.scheme not in {"http", "https"} or not self.origin.hostname
                or self.origin.username or self.origin.password or self.origin.path not in {"", "/"}
                or self.origin.query or self.origin.fragment or not token or "\n" in token or "\r" in token):
            raise ValueError("Configure a bare Plex origin and a token through the environment.")
        self.token = token

    def request(self, path, accept):
        conn_t = http.client.HTTPSConnection if self.origin.scheme == "https" else http.client.HTTPConnection
        conn = conn_t(self.origin.hostname, self.origin.port, timeout=5)
        try:
            conn.request("GET", path, headers={"Accept": accept, "X-Plex-Token": self.token,
                         "X-Plex-Product": "Plex Glance", "X-Plex-Client-Identifier": "plex-glance"})
            response = conn.getresponse()
            # No redirects: never forward a token to another origin.
            if response.status != 200:
                raise OSError("Plex request failed")
            data = response.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise OSError("Plex response exceeded limit")
            return data
        finally:
            conn.close()

    def json(self, path):
        container = json.loads(self.request(path, "application/json")).get("MediaContainer", {})
        if not isinstance(container, dict):
            raise ValueError("Unexpected Plex response")
        return container

    def sessions(self):
        return self.json("/status/sessions").get("Metadata", [])

    def movies(self, section):
        result = []
        for offset in range(0, 20_000, 250):
            page = self.json(f"/library/sections/{section}/all?type=1&X-Plex-Container-Start={offset}&X-Plex-Container-Size=250")
            batch = page.get("Metadata", [])
            result.extend(m for m in batch if m.get("type") == "movie")
            if len(batch) < 250 or len(result) >= int(page.get("totalSize", 20_000)):
                break
        return result

    def art(self, path):
        if not isinstance(path, str) or not MEDIA_PATH.fullmatch(path):
            return None
        return self.request(path, "image/*")


class Feed:
    def __init__(self, plex=None, section=None, player="", art_dir="artwork", timezone="UTC", show_art=False):
        self.plex, self.section, self.player = plex, section, player
        self.art_dir, self.timezone, self.show_art = Path(art_dir), ZoneInfo(timezone), show_art
        self.lock = threading.Lock()
        self.seen = {}
        self.daily, self.picks = None, []
        self.idle = render("PLEX", "READY TO WATCH")

    def now(self):
        eligible = []
        for item in self.plex.sessions():
            player = item.get("Player") or {}
            if (str(player.get("local", "")).lower() not in {"1", "true"}
                    or str(player.get("relayed", "")).lower() in {"1", "true"}
                    or str(player.get("state", "")).lower() != "playing"
                    or item.get("type") not in {"movie", "episode"}):
                continue
            if self.player and player.get("title") != self.player:
                continue
            key = item.get("sessionKey")
            if key is None:
                continue
            self.seen.setdefault(str(key), time.monotonic_ns())
            eligible.append((self.seen[str(key)], str(key), item))
        self.seen = {key: first for first, key, item in eligible}
        return max(eligible, key=lambda c: (c[0], c[1]))[2] if eligible else None

    def pick(self, index):
        if not self.section:
            return None
        day = datetime.now(self.timezone).date().isoformat()
        if self.daily != day:
            unique = {}
            for item in self.plex.movies(self.section):
                kind, title, year = media_title(item)
                if title:
                    unique.setdefault((title.casefold(), str(year)), item)
            pool = [unique[k] for k in sorted(unique)]
            self.picks = random.Random(f"plex-glance/{day}").sample(pool, min(3, len(pool)))
            self.daily = day
        return self.picks[index] if index < len(self.picks) else None

    def png(self, view, allowed):
        if not allowed or self.plex is None:
            return self.idle
        with self.lock:
            try:
                index = VIEWS[view]
                item = self.now() if index is None else self.pick(index)
                if item is None:
                    return self.idle
                name = artwork_name(item)
                if name:
                    path = self.art_dir / name
                    if path.is_file() and not path.is_symlink() and path.stat().st_size <= LIMIT:
                        try:
                            with Image.open(path) as img:
                                if img.format == "PNG" and img.size == SIZE:
                                    return image_bytes(img)
                        except (OSError, ValueError, Image.DecompressionBombError):
                            pass
                _, title, _ = media_title(item)
                art = None
                if self.show_art:
                    try:
                        art = self.plex.art(item.get("grandparentArt") if item.get("type") == "episode" else item.get("art"))
                    except (OSError, ValueError, http.client.HTTPException):
                        pass
                return render(title, "NOW PLAYING…" if index is None else f"MOVIE PICK {index + 1}", art)
            except (OSError, ValueError, TypeError, AttributeError, http.client.HTTPException):
                return self.idle


def permitted(peer, headers, networks):
    if any(h in headers for h in ("Forwarded", "X-Forwarded-For", "X-Real-IP", "X-Forwarded-Host", "Via")):
        return False
    ip = ipaddress.ip_address(peer)
    return any(ip.version == net.version and ip in net for net in networks)


def make_server(bind, port, feed, networks):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlsplit(self.path)
            view = parse_qs(url.query).get("view", [""])[0]
            if url.path not in {"/plex.png", "/ps5.png"} or view not in VIEWS:
                self.send_error(404)
                return
            data = feed.png(view, permitted(self.client_address[0], self.headers, networks))
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "private, no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            # No peer addresses or request metadata in normal logs.
            pass
    return ThreadingHTTPServer((bind, port), Handler)


def main():
    token, origin = os.environ.get("PLEX_TOKEN", ""), os.environ.get("PLEX_ORIGIN", "")
    if bool(token) != bool(origin):
        raise SystemExit("Set both PLEX_ORIGIN and PLEX_TOKEN, or neither for demo mode.")
    section = os.environ.get("PLEX_MOVIE_SECTION_ID", "")
    if section and not re.fullmatch(r"[0-9]+", section):
        raise SystemExit("PLEX_MOVIE_SECTION_ID must be numeric.")
    networks = [ipaddress.ip_network(s.strip()) for s in os.environ.get("DISPLAY_ALLOWED_CIDRS", "").split(",") if s.strip()]
    if any(n.prefixlen == 0 for n in networks):
        raise SystemExit("Do not allow all internet addresses; use the display's exact IP or only its local subnet.")
    feed = Feed(Plex(origin, token) if token else None, section or None,
                os.environ.get("PLEX_PLAYER_NAME", ""), os.environ.get("ARTWORK_DIR", "artwork"),
                os.environ.get("TZ", "UTC"), os.environ.get("PLEX_USE_SERVER_ART") == "1")
    server = make_server(os.environ.get("DISPLAY_BIND", "127.0.0.1"), int(os.environ.get("PORT", "8080")), feed, networks)
    print("Plex Glance is ready.", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
