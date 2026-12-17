import io
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
import ipaddress

from PIL import Image
from app import Feed, Plex, SIZE, artwork_name, make_server, permitted


def movie(title, key, local=True):
    return {"type":"movie","title":title,"year":2026,"sessionKey":key,
            "Player":{"state":"playing","local":local}}


class FixedPlex:
    def sessions(self):
        return [movie("Local Fixture", "1"), movie("Not Local", "2", False),
                {**movie("Relay Fixture", "3"), "Player":{"state":"playing","local":True,"relayed":True}}]

    def movies(self, section):
        assert section == "1"
        return [movie(title, key) for key, title in enumerate(["Fixture A","Fixture B","Fixture C","Fixture A"])]


class AppTests(unittest.TestCase):
    def test_local_only_and_stable_distinct_picks(self):
        f = Feed(FixedPlex(), "1")
        self.assertEqual("Local Fixture", f.now()["title"])
        picks = [f.pick(i)["title"] for i in range(3)]
        self.assertEqual(len(set(picks)), 3)
        self.assertEqual(picks, [f.pick(i)["title"] for i in range(3)])
        self.assertEqual(f.idle, f.png("plex-now", False))
        self.assertNotEqual(f.idle, f.png("plex-now", True))

    def test_artwork_name_and_metadata_removed(self):
        item = {"type":"episode","grandparentTitle":"Café Example","grandparentYear":2026}
        self.assertEqual(artwork_name(item), "show-cafe-example-2026.png")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "movie-local-fixture-2026.png"
            from PIL.PngImagePlugin import PngInfo
            info = PngInfo()
            info.add_text("fixture", "do not copy")
            Image.new("RGB", SIZE, "red").save(path, pnginfo=info)
            f = Feed(FixedPlex(), art_dir=directory)
            img = Image.open(io.BytesIO(f.png("plex-now", True)))
            self.assertEqual(img.getpixel((0,0)), (255,0,0))
            self.assertEqual(img.info, {})

    def test_art_rejects_external_or_ambiguous_paths(self):
        p = Plex("http://localhost:32400", "fixture-token")
        for path in ("https://example.test/image", "//example.test/image",
                     "/library/metadata/12/art/1?path=other", "/:/prefs",
                     "/library/metadata/12/../../status/sessions"):
            self.assertIsNone(p.art(path))

    def test_http_dimensions_and_generic_for_forwarded_request(self):
        f = Feed(FixedPlex(), "1")
        nets = [ipaddress.ip_network("127.0.0.1/32")]
        self.assertTrue(permitted("127.0.0.1", {}, nets))
        self.assertFalse(permitted("203.0.113.1", {}, nets))
        server = make_server("127.0.0.1", 0, f, nets)
        runner = threading.Thread(target=server.serve_forever, daemon=True)
        runner.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/plex.png?view=plex-now"
            with urlopen(url, timeout=4) as response:
                data = response.read()
                self.assertEqual("image/png", response.headers["Content-Type"])
                self.assertEqual("private, no-store", response.headers["Cache-Control"])
                img = Image.open(io.BytesIO(data))
                self.assertEqual(SIZE, img.size)
                self.assertEqual("RGB", img.mode)
                self.assertNotEqual(f.idle, data)
            with urlopen(Request(url, headers={"X-Forwarded-For":"203.0.113.1"}), timeout=4) as response:
                self.assertEqual(f.idle, response.read())
        finally:
            server.shutdown()
            server.server_close()
            runner.join()
