"""Canonical Compose publication and the production entrypoint interlock."""
import ctypes
import os
from pathlib import Path
import re
import shlex
import stat

from artifacts import absolute_dir, atomic_bytes, hash_file, mount_paths, need, sync_dir


TOOL = Path(__file__).with_name("wd00.py").resolve()


def exchange(left, right):
    """Both directories always have a name. The caller journals intent first."""
    for path in (left, right):
        absolute_dir(path)
    need(not {left, right}.intersection(mount_paths()), "Configuration directories must not be mountpoints.")
    need(left.stat().st_dev == right.stat().st_dev, "Configuration exchange requires one filesystem.")
    libc = ctypes.CDLL(None, use_errno=True)
    rename = getattr(libc, "renameat2", None)
    need(rename is not None, "This host lacks atomic directory exchange.")
    if rename(-100, os.fsencode(left), -100, os.fsencode(right), 2) != 0:
        raise OSError(ctypes.get_errno(), "Atomic directory exchange failed.")
    sync_dir(left.parent)
    sync_dir(right.parent)


class Deployment:
    def __init__(self, root, host, plan):
        self.host = host
        self.root = root
        self.site = plan["deployment"]
        self.path = Path(self.site["compose"])
        self.config = absolute_dir(plan["from"]["config"])
        for value in (self.site["project"], self.site["service"]):
            need(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value), "Invalid Compose project or service name.")
        mode = self.path.lstat()
        need(self.path.is_absolute() and self.path.resolve() == self.path and stat.S_ISREG(mode.st_mode)
             and mode.st_nlink == 1 and mode.st_uid == os.geteuid() and not mode.st_mode & 0o022,
             "Use an owner-controlled regular canonical Compose file.")
        for key, suffix in (("launch_unit", "service"), ("backup_unit", "service"), ("backup_timer", "timer")):
            need(re.fullmatch(r"[a-zA-Z0-9_@.-]+\." + suffix, self.site[key]), "Invalid systemd unit name.")
        need(self.site["launch_unit"] != self.site["backup_unit"], "Launch and backup need distinct units.")
        argv = self.site["backup_argv"]
        need(isinstance(argv, list) and argv and all(isinstance(v, str) and v for v in argv)
             and Path(argv[0]).is_absolute(), "Record the existing backup command as an absolute argv list.")
        self.compose = ("compose", "--project-directory", self.path.parent, "-p", self.site["project"])
        self.service = self.site["service"]
        backup_inputs = self.site["backup_inputs"]
        need(isinstance(backup_inputs, dict) and backup_inputs and all(
            Path(path).is_absolute() and Path(path).is_file() and hash_file(Path(path)) == digest
            for path, digest in backup_inputs.items()
        ), "The reviewed backup entrypoint or input files changed.")

    def guard_argv(self, kind):
        return [str(TOOL), "--root", str(self.root), "--socket", self.host.socket, "guard", kind]

    def check_units(self):
        for unit, prop, kind in ((self.site["launch_unit"], "ExecStart", "launch"),
                                 (self.site["launch_unit"], "ExecStop", "stop"),
                                 (self.site["backup_unit"], "ExecStart", "backup")):
            raw = self.host.unit_property(unit, prop).strip()
            if kind == "stop" and not raw:
                continue
            commands = re.findall(r"argv\[\]=(.*?) ;", raw)
            need(len(commands) == 1 and "ignore_errors=no" in raw
                 and shlex.split(commands[0]) == self.guard_argv(kind),
                 "Effective systemd command is missing the exact WD-00 guard.")
            need(self.host.unit_property(unit, "NeedDaemonReload").strip() == "no",
                 "Systemd must reload the reviewed unit definitions.")
        need(self.host.unit_property(self.site["backup_unit"], "KillMode").strip() == "control-group",
             "The backup service must stop all job processes together.")
        timer = self.site["backup_timer"]
        need(self.host.unit_property(timer, "Unit").strip() == self.site["backup_unit"]
             and self.host.unit_property(timer, "ActiveState").strip() == "active",
             "The active backup timer does not select the guarded backup unit.")

    def model(self, path):
        model = self.host.compose_model(self.compose, path)
        need(model["name"] == self.site["project"], "Compose project identity differs.")
        service = model["services"][self.service]
        mounts = [mount for mount in service["volumes"] if mount["target"] == "/config"]
        need(len(mounts) == 1 and mounts[0]["type"] == "bind" and not mounts[0].get("read_only")
             and Path(mounts[0]["source"]) == self.config,
             "Effective Compose model does not bind the canonical configuration.")
        need(service.get("restart") == "unless-stopped" and "build" not in service,
             "The Core service must have the existing restart policy and use a preloaded image.")
        return model

    def normalized(self, model):
        # Ignore only the sanctioned Core image selection fields.
        service = model["services"][self.service]
        for key in ("image", "platform", "pull_policy"):
            service.pop(key, None)
        return model

    def versioned(self, path, endpoint):
        model = self.model(path)
        service = model["services"][self.service]
        need(service["image"] == endpoint["ref"] and service.get("platform") == "linux/arm64"
             and service.get("pull_policy") == "never",
             "Compose must resolve the approved local image with ARM64 and pull policy never.")
        return model

    def current_hash(self):
        return self.host.compose_hash(self.compose, self.path, self.service)

    def current_id(self):
        return self.host.compose_id(self.compose, self.path, self.service)

    def publish(self, source, known_digests, wanted):
        need(hash_file(source) == wanted and hash_file(self.path) in known_digests,
             "A Compose definition changed outside WD-00.")
        if hash_file(self.path) != wanted:
            info = self.path.stat()
            attrs = {name: os.getxattr(self.path, name) for name in os.listxattr(self.path)}
            atomic_bytes(self.path, source.read_bytes(), mode=stat.S_IMODE(info.st_mode),
                         owner=(info.st_uid, info.st_gid), xattrs=attrs)
        need(hash_file(self.path) == wanted, "Canonical Compose publication failed.")

    def select(self, *, recreate=False):
        self.host.compose_create(self.compose, self.path, self.service, recreate=recreate)
        identifier = self.current_id()
        need(identifier is not None, "The canonical Compose service did not resolve one container.")
        return identifier
