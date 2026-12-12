"""Canonical Compose publication and the production entrypoint interlock."""
import ctypes
from contextlib import contextmanager
import fcntl
import grp
import os
from pathlib import Path
import re
import pwd
import shlex
import stat

from artifacts import absolute_dir, atomic_bytes, hash_file, mount_paths, need, sync_dir, Refuse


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


def unit_argv(raw):
    commands = re.findall(r"argv\[\]=(.*?) ;", raw)
    need(len(commands) == 1 and "ignore_errors=no" in raw,
         "Require one ordinary, failure-reporting systemd command.")
    return shlex.split(commands[0])


def trust_file(path, uid, gid):
    """Only root and the explicitly trusted deployment account may change Compose."""
    info = path.lstat()
    need(path.is_absolute() and path.resolve() == path and stat.S_ISREG(info.st_mode)
         and info.st_nlink == 1 and (info.st_uid, info.st_gid) == (uid, gid),
         "Compose file owner/group or path differs from the reviewed installation.")
    owners = {0, uid}

    def check(item, mode, *, sticky_parent=False):
        need(mode.st_uid in owners and (not mode.st_mode & 0o002 or sticky_parent),
             "Compose file or an ancestor is writable by an untrusted account.")
        need(not set(os.listxattr(item)).intersection({"system.posix_acl_access", "system.posix_acl_default"}),
             "Review the Compose path ACL before enrollment.")
        if mode.st_mode & 0o020 and not sticky_parent:
            group = grp.getgrgid(mode.st_gid)
            members = {pwd.getpwnam(name).pw_uid for name in group.gr_mem}
            members.update(entry.pw_uid for entry in pwd.getpwall() if entry.pw_gid == mode.st_gid)
            need(members <= owners, "Compose group write grants access outside its trusted owner group.")

    check(path, info)
    for parent in path.parents:
        mode = parent.stat()
        check(parent, mode, sticky_parent=mode.st_uid == 0 and bool(mode.st_mode & stat.S_ISVTX))
    return info


def shared_lock_info(path, *, owner=0):
    info = path.lstat()
    need(path.is_absolute() and path.resolve() == path and stat.S_ISREG(info.st_mode)
         and info.st_nlink == 1 and info.st_uid == owner and not info.st_mode & 0o022,
         "The shared backup lock must be an existing protected root-owned regular file.")
    return info


@contextmanager
def shared_lock(path, *, owner=0):
    expected = shared_lock_info(path, owner=owner)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        opened = os.fstat(fd)
        need((opened.st_dev, opened.st_ino) == (expected.st_dev, expected.st_ino),
             "The shared backup lock inode changed.")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Refuse("The existing shared backup or maintenance lock is busy.") from None
        yield
    finally:
        os.close(fd)


class Deployment:
    def __init__(self, root, host, plan):
        self.host = host
        self.root = root
        self.site = plan["deployment"]
        self.path = Path(self.site["compose"])
        self.config = absolute_dir(plan["from"]["config"])
        for value in (self.site["project"], self.site["service"]):
            need(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value), "Invalid Compose project or service name.")
        self.owner = self.site["compose_owner"]
        trust_file(self.path, *self.owner)
        for key, suffix in (("backup_unit", "service"), ("backup_timer", "timer")):
            need(re.fullmatch(r"[a-zA-Z0-9_@.-]+\." + suffix, self.site[key]), "Invalid systemd unit name.")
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

    def guard_argv(self):
        return [str(TOOL), "--root", str(self.root), "--socket", self.host.socket, "guard", "backup"]

    def check_units(self, *, enrolled=True):
        unit = self.site["backup_unit"]
        command = unit_argv(self.host.unit_property(unit, "ExecStart"))
        need(command == (self.guard_argv() if enrolled else self.site["backup_argv"]),
             "The effective backup command differs from the reviewed deployment.")
        need(self.host.unit_property(unit, "NeedDaemonReload").strip() == "no",
             "Systemd must reload the reviewed unit definitions.")
        need(self.host.unit_property(unit, "KillMode").strip() == "control-group"
             and self.host.unit_property(unit, "Type").strip() == "oneshot"
             and self.host.unit_property(unit, "User").strip() in ("", "root")
             and self.host.unit_property(unit, "TimeoutStartUSec").strip() in ("30min", "30min 0s"),
             "Expected the root backup oneshot with cgroup cleanup and its 30-minute timeout.")
        timer = self.site["backup_timer"]
        need(self.host.unit_property(timer, "Unit").strip() == unit
             and self.host.unit_property(timer, "ActiveState").strip() == "active"
             and "03:00:00" in self.host.unit_property(timer, "TimersCalendar"),
             "The active backup timer does not select the reviewed unit.")

    def model(self, path):
        model = self.host.compose_model(self.compose, path)
        need(model["name"] == self.site["project"], "Compose project identity differs.")
        service, = model["services"].values()
        need(self.service in model["services"] and service.get("container_name") == self.service,
             "Expected the single canonical Core service.")
        mounts = [mount for mount in service["volumes"] if mount["target"] == "/config"]
        need(len(mounts) == 1 and mounts[0]["type"] == "bind" and not mounts[0].get("read_only")
             and Path(mounts[0]["source"]) == self.config,
             "Effective Compose model does not bind the canonical configuration.")
        need(service.get("restart") in ("no", "unless-stopped") and "build" not in service,
             "The Core service must have the existing restart policy and use a preloaded image.")
        return model

    def normalized(self, model):
        # Ignore only the sanctioned Core image selection fields.
        service = model["services"][self.service]
        for key in ("image", "platform", "pull_policy", "restart"):
            service.pop(key, None)
        return model

    def versioned(self, path, endpoint, *, restart="unless-stopped"):
        model = self.model(path)
        service = model["services"][self.service]
        need(service["image"] == endpoint["ref"] and service.get("platform") == "linux/arm64"
             and service.get("pull_policy") == "never" and service.get("restart") == restart,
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
            info = trust_file(self.path, *self.owner)
            attrs = {name: os.getxattr(self.path, name) for name in os.listxattr(self.path)}
            atomic_bytes(self.path, source.read_bytes(), mode=stat.S_IMODE(info.st_mode),
                         owner=(info.st_uid, info.st_gid), xattrs=attrs)
        need(hash_file(self.path) == wanted, "Canonical Compose publication failed.")

    def select(self, *, recreate=False):
        self.host.compose_create(self.compose, self.path, self.service, recreate=recreate)
        identifier = self.current_id()
        need(identifier is not None, "The canonical Compose service did not resolve one container.")
        return identifier
