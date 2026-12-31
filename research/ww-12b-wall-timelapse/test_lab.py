"""Local fixture guardrails and optional read-only cross-repository contract check."""
from http.client import HTTPConnection
from io import BytesIO
import os
import re
import subprocess
from threading import Thread
import unittest
from unittest.mock import patch

from PIL import Image

import lab


class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lab.still, lab.loop = lab.build()
        cls.server = lab.ThreadingHTTPServer(("127.0.0.1", 0), lab.Handler)
        thread = Thread(target=cls.server.serve_forever, args=(.05,))
        thread.start()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.server.shutdown)

    def get(self, path, host="localhost"):
        port = self.server.server_port
        client = HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            client.request("GET", path, headers={"Host": f"{host}:{port}"})
            r = client.getresponse()
            return r.status, r.read(), r.headers
        finally:
            client.close()

    def test_animation(self):
        with Image.open(BytesIO(lab.loop)) as image:
            self.assertEqual((image.format, image.size, image.n_frames), ("GIF", (960, 540), 36))
            self.assertEqual(image.info["loop"], 0)
            first = image.convert("RGB").tobytes()
            for i in range(image.n_frames):
                image.seek(i)
                self.assertEqual(image.info["duration"], 160)
            self.assertNotEqual(first, image.convert("RGB").tobytes())

    def test_host_and_path(self):
        for path in lab.GIFS:
            self.assertEqual(self.get(path)[0], 200)
            self.assertEqual(self.get(path, "127.0.0.1")[0], 404)
            self.assertEqual(self.get(path, "other.example")[0], 403)
            self.assertEqual(self.get(path+"?x")[0], 404)
        for path in ("/view/road", "/view/lodge?x", "/view/../suite", "/card.js", "/.git/config"):
            self.assertEqual(self.get(path)[0], 404)

    def test_household_fixture(self):
        status, body, headers = self.get("/card.js", "127.0.0.1")
        self.assertEqual(status, 200)
        self.assertNotIn(b"https://webcams.", body)
        self.assertEqual(body.count(b"http://localhost:"), 5)
        self.assertIn(lab.PEER_HASH, headers["Content-Security-Policy"])
        with patch.object(lab.Path, "read_text", return_value="changed"):
            self.assertEqual(self.get("/card.js", "127.0.0.1")[0], 409)

    @unittest.skipUnless(os.getenv("MOUNTAIN"), "set MOUNTAIN to the read-only Git object store")
    def test_frozen_contract(self):
        rev = "756b747485c983d31bb8a3849478f7b6c98cc1e5"
        index = subprocess.check_output(["git", "-C", os.environ["MOUNTAIN"], "show",
                                         rev+":index.html"], text=True)
        source = index.split("const resortCameras = [")[1].split("].map")[0]
        self.assertEqual(tuple(re.findall(r"key: '([a-z]+)'", source)), lab.KEYS)
        origin = "https://webcams.skiwhitewater.com/webcams"
        self.assertIn("const resortImageHost = '"+origin+"';", index)
        self.assertIn("${resortImageHost}/time-lapse/${resortCameras[index].key}.gif", index)
        for expr in ("cam", "galleryCam", "dialogCam"):
            self.assertIn("timeLapse("+expr+")", index)
        card = (lab.ROOT.parents[1]/"wall/whitewater-access/frontend/russell-wall-whitewater.js").read_text()
        for key in lab.KEYS:
            self.assertIn(origin+"/time-lapse/"+key+".gif", card)


if __name__ == "__main__":
    unittest.main()
