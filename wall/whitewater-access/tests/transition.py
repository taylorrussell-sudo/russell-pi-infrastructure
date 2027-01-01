"""Five clean-process boots of the fixture pair. No live paths or household state."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from served import OVERVIEW, entities

ACCESS = Path(__file__).resolve().parents[1]
RELEASE = json.loads((ACCESS / "release/0.3.2/manifest.json").read_text())


def rehearse(root, recovery, boot, overview):
    tmp = root.parent
    old, new = tmp / "prior", tmp / "accepted"
    changed = []
    for name, row in RELEASE["installed"].items():
        path = name.replace("www/", "frontend/")
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(subprocess.check_output(
            ["git", "--no-replace-objects", "show", f"{RELEASE['base']}:wall/whitewater-access/{path}"],
            cwd=ACCESS,
        ))
        target.chmod(0o644)
        if row["sha256"] != row["previous_sha256"]:
            changed.append(name)
    assert len(changed) == 2
    if recovery:
        recovery.verify(root, old)
    else:
        new = root  # In-place disposable package switch, no snapshots.
    boot("before", root)
    for name in changed:
        shutil.copyfile(ACCESS / name, root / name)
    subprocess.run([sys.executable, "-m", "homeassistant", "--script", "check_config",
                    "-c", root], check=True)
    if recovery:
        recovery.verify(root, new)
    boot("compatible", new)
    boot("overview", new, overview)
    boot("reverted", new)
    for name in changed:
        if recovery:
            shutil.copy2(old / name, new / name)
        else:
            (new / name).write_bytes(subprocess.check_output(
                ["git", "--no-replace-objects", "show",
                 f"{RELEASE['base']}:wall/whitewater-access/{name}"], cwd=ACCESS,
            ))
    subprocess.run([sys.executable, "-m", "homeassistant", "--script", "check_config",
                    "-c", new], check=True)
    boot("after", new)


async def verify(stage, root, sock, api, hass, repo):
    try:
        old = stage in ("before", "after")
        version = "0.8.0" if stage == "overview" else "0.7.2"
        for name, row in RELEASE["installed"].items():
            info = await hass.async_add_executor_job((root / name).stat)
            assert (info.st_uid, info.st_gid, info.st_mode & 0o7777) == (os.getuid(), os.getgid(), 0o644)
            body = await hass.async_add_executor_job((root / name).read_bytes)
            assert hashlib.sha256(body).hexdigest() == row["previous_sha256" if old else "sha256"]
        ident = 0

        async def view():
            nonlocal ident
            ident += 1
            await sock.send_json({"id": ident, "type": "russell_wall_whitewater/request",
                                  "operation": "view"})
            return await sock.receive_json()

        for row in RELEASE["renderers"]:
            if row["mountain"] == version:
                api.whitewater_webcams = row["webcams"]
                answer = await view()
                assert answer["success"]
                assert hashlib.sha256(answer["result"].encode()).hexdigest() == row["template_sha256"]
        if old:
            pairs = await hass.async_add_executor_job(entities, repo, OVERVIEW)
            for html, js in pairs.values():
                api.overrides = {"/": (200, html, "text/html"),
                                 "/dashboard.js": (200, js, "text/javascript")}
                assert (await view())["error"]["code"] == "unavailable"
            api.overrides = {}
            assert (await view())["success"]
        print("PASS", stage, "HA", "0.3.1" if old else "0.3.2", "Mountain", version,
              "both templates", "and 0.8.0 denied" if old else "", flush=True)
    finally:
        await sock.close()
