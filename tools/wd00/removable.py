"""An explicitly enrolled USB filesystem and isolated local Restic repository."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import stat

from artifacts import HEX, absolute_dir, atomic_json, disjoint, json_file, need, private_file

REPOSITORY = "wd00-restic"
MIN_RESERVE = 256 * 1024 * 1024


def inspect_medium(host, mount):
    mount = absolute_dir(mount)
    info = mount.stat()
    need(info.st_uid == os.geteuid() and not info.st_mode & 0o022
         and not any(key.startswith("system.posix_acl_") for key in os.listxattr(mount)),
         "Mount the dedicated filesystem at a trusted owner-controlled directory.")
    mounts = json.loads(host.run("findmnt", "--json", "--mountpoint", mount,
                                  "--output", "TARGET,SOURCE,MAJ:MIN,FSROOT,FSTYPE,VFS-OPTIONS", timeout=15))
    rows = mounts["filesystems"]
    need(len(rows) == 1, "Expected a single dedicated mount.")
    entry = rows[0]
    device = f"{os.major(info.st_dev)}:{os.minor(info.st_dev)}"
    need(entry["target"] == str(mount) and entry["maj:min"] == device and entry["fsroot"] == "/"
         and entry["fstype"] in ("ext4", "xfs") and "rw" in entry["vfs-options"].split(","),
         "Use a directly mounted writable ext4 or XFS USB filesystem.")
    devices = json.loads(host.run("lsblk", "--json", "--paths", "--tree", "--output",
                                  "PATH,TYPE,TRAN,SERIAL,UUID,FSTYPE,MAJ:MIN", timeout=15))["blockdevices"]
    matches, uuids = [], []

    def walk(nodes, disk=None):
        for node in nodes:
            parent = node if node["type"] == "disk" else disk
            uuids.append(node.get("uuid"))
            if node["maj:min"] == device:
                matches.append((node, parent))
            walk(node.get("children", []), parent)

    walk(devices)
    need(len(matches) == 1, "The mounted device cannot be identified unambiguously.")
    node, disk = matches[0]
    uuid = node.get("uuid")
    serial = disk.get("serial") if disk else None
    need(disk and disk.get("tran") == "usb" and isinstance(serial, str) and serial.strip()
         and isinstance(uuid, str) and bool(uuid) and uuids.count(uuid) == 1
         and node.get("fstype") == entry["fstype"]
         and Path(node["path"]).resolve() == Path(entry["source"]).resolve(),
         "Expected a unique filesystem UUID on the identified USB disk.")
    # Re-enumeration may change the block name and mount ID on a later insertion.
    return {"mount": str(mount), "uuid": uuid, "serial": serial.strip(),
            "fstype": entry["fstype"]}, info.st_dev


def free_bytes(path):
    info = os.statvfs(path)
    return info.f_bavail * info.f_frsize


def require_room(available, payload):
    reserve = max(MIN_RESERVE, (payload + 19) // 20)
    need(available >= payload + reserve,
         f"Insufficient storage: need {payload + reserve} bytes including reserve, have {available}.")


def check_tree(directory, device):
    with os.scandir(directory) as children:
        for child in children:
            mode = child.stat(follow_symlinks=False)
            need(mode.st_dev == device and mode.st_uid == os.geteuid()
                 and not mode.st_mode & 0o022
                 and (stat.S_ISDIR(mode.st_mode) or stat.S_ISREG(mode.st_mode) and mode.st_nlink == 1),
                 "Removable repository contains an unsafe link, path, owner, or nested mount.")
            if stat.S_ISDIR(mode.st_mode):
                check_tree(child.path, device)


class Repository:
    def __init__(self, host, mount_fd, repository_fd, key_fd):
        self.host, self.mount_fd = host, mount_fd
        self.repository_fd, self.key_fd = repository_fd, key_fd

    def run(self, *args, timeout=1800):
        # Explicit descriptor paths keep operations on the opened filesystem after unplug.
        env = {key: value for key, value in self.host.environment.items()
               if not key.startswith(("RESTIC_", "RCLONE_"))}
        return self.host.run("restic", "--no-cache", "--repo", f"/proc/self/fd/{self.repository_fd}",
                             "--password-file", f"/proc/self/fd/{self.key_fd}", *args,
                             timeout=timeout, environment=env, pass_fds=(self.repository_fd, self.key_fd))

    def identity(self):
        identifier = json.loads(self.run("cat", "config", timeout=60))["id"]
        need(re.fullmatch(HEX, identifier), "Invalid removable Restic repository identity.")
        return identifier

    def backup(self, source, tag, size, *, timeout=3600):
        require_room(free_bytes(f"/proc/self/fd/{self.mount_fd}"), size)
        rows = self.run("backup", "--json", "--tag", tag, source, timeout=timeout)
        result, = [row for row in map(json.loads, rows.splitlines()) if row["message_type"] == "summary"]
        identifier = result["snapshot_id"]
        need(re.fullmatch(HEX, identifier), "Restic did not return a full snapshot ID.")
        return identifier

    def restore(self, snapshot, source, destination, *, timeout=1800):
        need(re.fullmatch(HEX, snapshot), "Use a full removable Restic snapshot ID.")
        self.run("restore", f"{snapshot}:{source}", "--target", destination, "--verify", timeout=timeout)
        return destination


def read_enrollment(root):
    record = json_file(private_file(root / "removable.json"))
    need(record["format"] == 1 and re.fullmatch(HEX, record["repository"]), "Invalid removable enrollment.")
    return record


@contextmanager
def repository(root, host, record, key, *, initialize=False):
    mount = Path(record["mount"])
    actual, device = inspect_medium(host, mount)
    need(actual == {k: record[k] for k in actual} and disjoint(mount, root)
         and root.stat().st_dev != device,
         "Connected USB identity differs from enrollment or shares WD-00 storage.")
    with ExitStack() as resources:
        def opened(path, flags, *, dir_fd=None):
            fd = os.open(path, flags | os.O_NOFOLLOW, dir_fd=dir_fd)
            resources.callback(os.close, fd)
            return fd

        mount_fd = opened(mount, os.O_RDONLY | os.O_DIRECTORY)
        need(os.fstat(mount_fd).st_dev == device, "USB mount changed while opening.")
        key = private_file(key)
        key_stat = key.stat()
        key_fd = opened(key, os.O_RDONLY)
        actual_key = os.fstat(key_fd)
        need((actual_key.st_dev, actual_key.st_ino) == (key_stat.st_dev, key_stat.st_ino)
             and actual_key.st_dev != device and actual_key.st_size > 0,
             "Keep the private nonempty key file off the removable filesystem.")
        if initialize:
            os.mkdir(REPOSITORY, mode=0o700, dir_fd=mount_fd)
            os.fsync(mount_fd)
        disk = opened(REPOSITORY, os.O_RDONLY | os.O_DIRECTORY, dir_fd=mount_fd)
        mode = os.fstat(disk)
        need(mode.st_dev == device and mode.st_uid == os.geteuid() and stat.S_IMODE(mode.st_mode) == 0o700,
             "Expected the private repository directory on the enrolled filesystem.")
        check_tree(f"/proc/self/fd/{disk}", device)
        repo = Repository(host, mount_fd, disk, key_fd)
        if initialize:
            repo.run("init", "--repository-version", "2")
        identifier = repo.identity()
        need(initialize or identifier == record["repository"], "Removable Restic repository identity mismatch.")
        yield repo, identifier
        need(inspect_medium(host, mount) == (actual, device), "USB identity changed during the operation.")
        need(repo.identity() == identifier, "Removable Restic repository changed during the operation.")


def enroll_medium(root, host, mount, uuid, serial, key, existing=None):
    target = root / "removable.json"
    need(not target.exists(), "An enrolled removable repository already exists.")
    medium, _ = inspect_medium(host, mount)
    need(medium["serial"] == serial and medium["uuid"] == uuid,
         "The confirmed USB serial or filesystem UUID differs from the mounted device.")
    if existing is not None:
        need(re.fullmatch(HEX, existing), "Use the full existing Restic repository ID.")
    with repository(root, host, {**medium, "repository": existing}, key, initialize=existing is None) as (_, identifier):
        result = {"format": 1, **medium, "repository": identifier}
    atomic_json(target, result)
    return result


def disconnect(root, host, key):
    record = read_enrollment(root)
    with repository(root, host, record, key) as (repo, _):
        host.run("sync", "-f", f"/proc/self/fd/{repo.mount_fd}", pass_fds=(repo.mount_fd,), timeout=120)
    mount = Path(record["mount"])
    actual, _ = inspect_medium(host, mount)
    need(actual == {k: record[k] for k in actual}, "USB identity changed before unmount.")
    host.run("umount", "--", mount, timeout=60)


def restore_image(root, host, receipt, key, destination, *, timeout=1800):
    from artifacts import hash_file, private_dir
    from images import verify_archive

    destination = private_dir(destination)
    need(not any(destination.iterdir()), "Use a new empty private image restore directory.")
    record = read_enrollment(root)
    need(receipt["repository"] == record["repository"] and receipt["uuid"] == record["uuid"]
         and receipt["serial"] == record["serial"], "Image receipt belongs to another removable device.")
    size = receipt["image"]["bytes"]
    need(type(size) is int and size > 0, "Invalid recovery archive size.")
    need(disjoint(destination, Path(record["mount"])), "Restore images away from the USB repository.")
    require_room(free_bytes(destination), size)
    with repository(root, host, record, key) as (repo, _):
        repo.restore(receipt["snapshot"], receipt["source"], destination, timeout=timeout)
        archive = private_file(destination / "image.tar")
        info = receipt["image"]
        need(json_file(private_file(destination / "image.json")) == info
             and archive.stat().st_size == size and hash_file(archive) == info["sha256"],
             "Encrypted removable restore does not match the exact image receipt.")
        verify_archive(archive, info["pin"])
    return archive
