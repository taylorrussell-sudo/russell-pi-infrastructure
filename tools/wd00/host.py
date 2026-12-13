"""Constrained adapters for existing host utilities."""
from contextlib import contextmanager
import hashlib
import json
import os
import signal
from pathlib import Path
import stat
import subprocess
import time
from threading import Timer
from urllib import request, error
from urllib.parse import urlsplit

from artifacts import disjoint, need, Refuse


class Host:
    def __init__(self, endpoint=None):
        if endpoint is not None:
            path = Path(endpoint)
            need(path.is_absolute() and stat.S_ISSOCK(path.stat().st_mode),
                 "Docker endpoint must be an existing local Unix socket.")
            self.socket = str(path)
            self.endpoint = f"--host=unix://{path}"
        self.deadline = None
        self.environment = os.environ.copy()
        for name in ("DOCKER_HOST", "DOCKER_CONTEXT", "DOCKER_TLS", "DOCKER_TLS_VERIFY", "DOCKER_CERT_PATH"):
            self.environment.pop(name, None)
        self.environment["LC_ALL"] = "C"

    def run(self, executable, *args, timeout=600, environment=None, pass_fds=()):
        command = [executable, *map(str, args)]
        if executable == "docker":
            command.insert(1, self.endpoint)
        if self.deadline is not None:
            timeout = min(timeout, self.deadline - time.monotonic())
            need(timeout > 0, "Candidate decision deadline passed. Select rollback.")
        try:
            return subprocess.run(command, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  env=self.environment if environment is None else environment,
                                  pass_fds=pass_fds, timeout=timeout).stdout
        except subprocess.TimeoutExpired:
            raise Refuse(f"{executable} timed out at its {timeout:.1f}s limit.") from None
        except (OSError, subprocess.SubprocessError):
            raise Refuse(f"{executable} command failed. Inspect private operator evidence.") from None

    def container(self, container_id):
        rows = json.loads(self.run("docker", "container", "inspect", container_id, timeout=15))
        need(len(rows) == 1 and rows[0]["Id"] == container_id, "Container ID mismatch.")
        return rows[0]

    def named_container(self, name):
        info, = json.loads(self.run("docker", "container", "inspect", name, timeout=15))
        need(info["Name"] == "/" + name, "Expected the canonical Docker container name.")
        return info

    def versions(self):
        engine = self.run("docker", "version", "--format", "{{.Server.Version}}", timeout=15).decode().strip()
        compose = self.run("docker", "compose", "version", "--short", timeout=15).decode().strip().lstrip("v")
        return engine, compose

    def image_details(self, reference):
        common = ("image", "inspect")
        plain, = json.loads(self.run("docker", *common, reference, timeout=15))
        selected, = json.loads(self.run("docker", *common, "--platform", "linux/arm64",
                                        reference, timeout=15))
        return plain["Id"], selected

    def no_writers(self, dirs, *, allowed=()):
        running = self.run("docker", "container", "ls", "--quiet", "--no-trunc", timeout=15)
        for container_id in running.decode().splitlines():
            if container_id in allowed:
                continue
            container = self.container(container_id)
            for mount in container["Mounts"]:
                source = mount.get("Source")
                if mount["RW"] and source:
                    need(all(disjoint(Path(source).resolve(), path) for path in dirs),
                         "A running container has a conflicting writable mount.")

    def mounted_inode(self, container):
        pid = container["State"]["Pid"]
        need(type(pid) is int and pid > 0, "Core has no active mount namespace.")
        info = Path(f"/proc/{pid}/root/config").stat()
        return [info.st_dev, info.st_ino]

    def unit_property(self, unit, prop):
        return self.run("systemctl", "show", "--property", prop, "--value", unit, timeout=10).decode()

    def compose_run(self, args, path, *command):
        return self.run("docker", *args, "-f", path, *command, timeout=90)

    def compose_model(self, args, path):
        return json.loads(self.compose_run(args, path, "config", "--format", "json"))

    def compose_hash(self, args, path, service):
        data = self.compose_run(args, path, "config", "--hash", service).decode().split()
        need(len(data) == 2 and data[0] == service, "Cannot verify the effective Core service hash.")
        return data[1]

    def compose_id(self, args, path, service):
        ids = self.compose_run(args, path, "ps", "--all", "--quiet", "--no-trunc", service).decode().splitlines()
        need(len(ids) <= 1, "Expected one canonical Compose service container.")
        return ids[0] if ids else None

    def compose_create(self, args, path, service, *, recreate):
        options = ["--no-start", "--force-recreate" if recreate else "--no-recreate"]
        self.compose_run(args, path, "up", "--no-deps", "--no-build", "--pull", "never", *options, service)

    def backup(self, argv):
        # The existing oneshot retains its environment, logs, cgroup and timeout.
        # Only the pending candidate has an additional rollback decision deadline.
        timeout = None if self.deadline is None else self.deadline - time.monotonic()
        need(timeout is None or timeout > 0, "Candidate decision deadline passed. Select rollback.")
        try:
            with subprocess.Popen(argv, start_new_session=True) as child:
                try:
                    status = child.wait(timeout=timeout)
                except (subprocess.TimeoutExpired, KeyboardInterrupt):
                    os.killpg(child.pid, signal.SIGKILL)
                    raise Refuse("Guarded backup interrupted. Check the service before rollback.") from None
        except OSError:
            raise Refuse("The existing guarded backup command could not run.") from None
        need(status == 0, "The existing guarded backup command failed. Check the service log.")

    def restic_backup(self, source, tag):
        rows = self.run("restic", "backup", "--json", "--tag", tag, source, timeout=1800)
        result, = [row for row in map(json.loads, rows.splitlines()) if row["message_type"] == "summary"]
        return result["snapshot_id"]

    def source_model(self, args, path):
        return json.loads(self.compose_run(args, path, "config", "--no-interpolate",
                          "--no-env-resolution", "--no-path-resolution", "--format", "json"))

    def snapshots(self, category, *, latest, timeout):
        args = ("--latest", "2", "--group-by", "") if latest else ()
        return json.loads(self.run("restic", "--no-lock", "snapshots", "--json", "--tag",
                                   category, *args, timeout=timeout))

    def archive_paths(self, identifier, required, *, timeout):
        data = self.run("restic", "--no-lock", "ls", "--json", identifier, *sorted(required),
                        timeout=timeout)
        records = iter(map(json.loads, data.splitlines()))
        need(next(records, {}).get("id") == identifier, "Restic listed a different snapshot identity.")
        return {item["path"] for item in records if item.get("type") == "file"
                and item["path"] in required}

    def snapshot(self, identifier, *, timeout):
        return json.loads(self.run("restic", "--no-lock", "cat", "snapshot", identifier, timeout=timeout))

    def readiness(self, url, token_file, version):
        parsed = urlsplit(url)
        need(parsed.scheme in ("http", "https") and parsed.hostname in ("127.0.0.1", "::1")
             and parsed.username is None and parsed.path == "/api/config"
             and not parsed.query and not parsed.fragment, "Readiness requires the local Core API config URL.")
        token = token_file.read_text().strip()
        need(bool(token) and not any(c.isspace() for c in token), "Invalid readiness token file.")
        timeout = min(5, self.deadline - time.monotonic()) if self.deadline is not None else 5
        need(timeout > 0, "Candidate decision deadline passed. Select rollback.")

        class NoRedirect(request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
        query = request.Request(url, headers={"Authorization": "Bearer " + token})
        try:
            with opener.open(query, timeout=timeout) as response:
                info = json.loads(response.read(1024 * 1024))
        except (OSError, ValueError, error.URLError):
            raise Refuse("Authenticated Core readiness request failed.") from None
        need(info.get("version") == version and info.get("state") == "RUNNING"
             and info.get("safe_mode") is False and info.get("recovery_mode") is False,
             "Core API did not report the expected release in normal RUNNING state.")

    @contextmanager
    def export_container(self, identifier):
        timeout = 900 if self.deadline is None else min(900, self.deadline - time.monotonic())
        need(timeout > 0, "Candidate decision deadline passed. Select rollback.")
        command = ["docker", self.endpoint, "container", "export", identifier]
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=self.environment) as child:
            timer = Timer(timeout, child.kill)
            timer.start()
            try:
                yield child.stdout
                while child.stdout.read(1024 * 1024):
                    pass
                need(child.wait(timeout=5) == 0, "Read-only software inventory failed or timed out.")
            finally:
                timer.cancel()
                if child.poll() is None:
                    child.kill()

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

    def restore(self, snapshot, source, destination, *, timeout=1800):
        # Restore the complete dedicated subtree without unrelated ancestor metadata.
        self.run("restic", "restore", f"{snapshot}:{source}", "--target", destination, "--verify", timeout=timeout)
        return destination
