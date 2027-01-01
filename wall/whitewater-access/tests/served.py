"""Collect response entities from isolated, immutable Mountain archives (no collector)."""

import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from http.client import HTTPConnection
from pathlib import Path

OVERVIEW = "e8d299a2ed29626ade4af596fc4df22264276cdb"
OVERVIEW_REVIEW = "62295abdc3cab21fb049ab9fa273645c360cfdaa"
BASE = "d114cfc567e660edf4edf35c2a7982280dad5a2c"
FROZEN = "9d991908c9292e72c94ab619a7cc8f55209aff40"
PATCH = "55bc4b5ce914e42fd554a6e4f5c9a230eef8bb65"
EXPERT = "756b747485c983d31bb8a3849478f7b6c98cc1e5"
EXPERT_REVIEW = "81cbf8dbda8b839ecd36ad63ddbe61939b3ef601"
EXPERT_MERGE = "961ecd077f0c2fd019d4ad7b3021d1e0c0982c54"
PATCH_REVIEW = "31a3dda01c126f87ec9a3945a70ea29c1fc7df9c"
MERGED = "f7430574225d2b85c38c44638415ca8de1294c35"
SUPERSEDED = "4b34f101f9145e280086e2529d0859b07ddcc6f1"
REVIEW = "5113ce54930aba204bb80311661f3b57e60f85f5"


def entities(repo, revision):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        archive = root / "runtime.tar"
        subprocess.run(
            [
                "git",
                "-C",
                repo,
                "archive",
                "-o",
                archive,
                revision,
                "index.html",
                "mountain_service",
                "poc",
            ],
            check=True,
        )
        with tarfile.open(archive) as runtime:
            runtime.extractall(root, filter="data")
        # A clean interpreter per release keeps module imports and paths independent.
        subprocess.run(
            [sys.executable, "-IB", Path(__file__).resolve()], cwd=root, check=True
        )
        return {
            flag: (
                (root / (flag + ".html")).read_bytes(),
                (root / (flag + ".js")).read_bytes(),
            )
            for flag in ("off", "on")
        }


if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    from mountain_service.api import LocalAPI

    for flag in ("off", "on"):
        with LocalAPI(
            0,
            Path("unused"),
            set(),
            threading.Event(),
            time.time,
            whitewater_webcams=flag == "on",
        ) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.05,))
            thread.start()
            try:
                for path, suffix, mime in (
                    ("/", ".html", "text/html"),
                    ("/dashboard.js", ".js", "text/javascript"),
                ):
                    client = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
                    client.request("GET", path, headers={"Accept-Encoding": "identity"})
                    response = client.getresponse()
                    assert (
                        response.status == 200
                        and response.headers.get_content_type() == mime
                    )
                    assert (
                        response.getheader("Content-Encoding", "identity") == "identity"
                    )
                    assert response.getheader("Cache-Control") == "no-store"
                    data = response.read()
                    assert len(data) == int(response.getheader("Content-Length"))
                    Path(flag + suffix).write_bytes(data)
                    client.close()
            finally:
                server.shutdown()
                thread.join()
