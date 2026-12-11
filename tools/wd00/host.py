"""Constrained adapters for existing host utilities."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import time

from artifacts import disjoint, need, Refuse


class Host:
    def __init__(self, endpoint):
        path = Path(endpoint)
        need(path.is_absolute() and stat.S_ISSOCK(path.stat().st_mode),
             "Docker endpoint must be an existing local Unix socket.")
        self.endpoint = f"--host=unix://{path}"
        self.deadline = None
        self.environment = os.environ.copy()
        for name in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
            self.environment.pop(name, None)
        self.environment["LC_ALL"] = "C"

    def run(self, executable, *args, timeout=600):
        command = [executable, *map(str, args)]
        if executable == "docker":
            command.insert(1, self.endpoint)
        if self.deadline is not None:
            timeout = min(timeout, self.deadline - time.monotonic())
            need(timeout > 0, "Candidate decision deadline passed. Select rollback.")
        try:
            return subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  env=self.environment, timeout=timeout).stdout
        except (OSError, subprocess.SubprocessError):
            raise Refuse(f"{executable} command failed or timed out. Inspect private operator evidence.") from None

    def container(self, container_id):
        rows = json.loads(self.run("docker", "container", "inspect", container_id, timeout=15))
        need(len(rows) == 1 and rows[0]["Id"] == container_id, "Container ID mismatch.")
        return rows[0]

    def image(self, image_id, version):
        rows = json.loads(self.run("docker", "image", "inspect", image_id, timeout=15))
        need(len(rows) == 1, "Expected one local image.")
        info = rows[0]
        need(info["Id"] == image_id and info["Os"] == "linux" and info["Architecture"] == "arm64"
             and info["Config"]["Labels"]["io.hass.version"] == version and info["RootFS"]["Layers"],
             "Local image identity, version or platform mismatch.")
        return info["RootFS"]["Layers"]

    def no_writers(self, dirs, stopped=()):
        running = self.run("docker", "container", "ls", "--quiet", "--no-trunc", timeout=15)
        for container_id in running.decode().splitlines():
            need(container_id not in stopped, "A checkpoint container is running.")
            container = self.container(container_id)
            for mount in container["Mounts"]:
                source = mount.get("Source")
                if mount["RW"] and source:
                    need(all(disjoint(Path(source).resolve(), path) for path in dirs),
                         "A running container has a conflicting writable mount.")

    def diff(self, container_id):
        rows = self.run("docker", "container", "diff", container_id, timeout=30).splitlines()
        return len(rows), hashlib.sha256(b"\n".join(sorted(rows))).hexdigest()

    def policy(self, container_id, policy):
        self.run("docker", "update", f"--restart={policy}", container_id, timeout=20)

    def stop(self, container_id, grace):
        self.run("docker", "stop", "--timeout", grace, container_id, timeout=grace + 15)

    def start(self, container_id):
        self.run("docker", "start", container_id, timeout=30)

    def copy(self, source, target):
        self.run("rsync", "-aHAXS", "--numeric-ids", "--one-file-system", "--",
                 f"{source}/", f"{target}/")
        self.run("sync", "-f", target, timeout=120)

    def save(self, image, archive):
        self.run("docker", "image", "save", "--platform=linux/arm64", "-o", archive, image, timeout=1800)
        self.run("sync", "-f", archive, timeout=120)

    def image_ids(self):
        return set(self.run("docker", "image", "ls", "--all", "--quiet", "--no-trunc", timeout=15).decode().splitlines())

    def load(self, archive):
        self.run("docker", "image", "load", "--platform=linux/arm64", "-i", archive, timeout=1800)

    def restore(self, snapshot, source, destination):
        # Restore the complete dedicated subtree without unrelated ancestor metadata.
        self.run("restic", "restore", f"{snapshot}:{source}", "--target", destination, "--verify", timeout=1800)
        return destination
