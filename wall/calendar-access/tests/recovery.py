"""Two encrypted throwaway checkpoints. The repository and keys stay in the temp lab."""

import hashlib
import json
import os
import secrets
import subprocess


class RecoveryLab:
    def __init__(self, tmp):
        key = tmp / "lab-key"
        key.touch(mode=0o600)
        key.write_text(secrets.token_urlsafe(48))
        self.command = [
            os.environ.get("RESTIC", "restic"),
            "--no-cache",
            "--repo",
            str(tmp / "lab-repo"),
            "--password-file",
            str(key),
        ]
        subprocess.run([*self.command, "init"], check=True, stdout=subprocess.DEVNULL)

    def verify(self, root, destination):
        def fingerprint(folder):
            return {
                f.relative_to(folder): (
                    f.stat().st_mode & 0o777,
                    hashlib.sha256(f.read_bytes()).digest(),
                )
                for f in folder.rglob("*")
                if f.is_file()
            }

        before = fingerprint(root)
        run = subprocess.run(
            [*self.command, "backup", "--json", "."],
            cwd=root,
            capture_output=True,
            check=True,
        )
        summary = next(
            json.loads(line)
            for line in reversed(run.stdout.splitlines())
            if json.loads(line)["message_type"] == "summary"
        )
        subprocess.run(
            [
                *self.command,
                "restore",
                summary["snapshot_id"],
                "--target",
                str(destination),
                "--verify",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        assert before == fingerprint(destination) and before
