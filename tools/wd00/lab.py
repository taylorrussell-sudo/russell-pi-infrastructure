"""A supervised Docker and containerd pair with private state and no network."""
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import time
import tomllib

from artifacts import absolute_dir, atomic_json, disjoint, json_file, need, private_dir, private_file
from host import Host

STANDARD = {"/run/docker.sock", "/run/docker", "/run/containerd", "/run/containerd.sock",
            "/var/lib/docker", "/var/lib/containerd", "/run/dockerd.pid", "/etc/docker", "/etc/containerd"}
UNIT = "wd00-image-lab.service"


def options(pid, name):
    process = Path("/proc") / str(pid)
    args = (process / "cmdline").read_bytes().decode().rstrip("\0").split("\0")
    need((process / "comm").read_text().strip() == name, "Unexpected container service process.")
    result = {}
    for index, arg in enumerate(args):
        if arg.startswith("--"):
            key, eq, value = arg.partition("=")
            result[key] = value if eq else args[index + 1] if index + 1 < len(args) else ""
    return process, result


def listening_paths(process):
    listeners = {}
    for line in (process / "net/unix").read_text().splitlines()[1:]:
        parts = line.split(maxsplit=7)
        if len(parts) == 8 and parts[3] == "00010000" and parts[-1].startswith("/"):
            listeners[f"socket:[{parts[6]}]"] = parts[-1]
    paths = set()
    for entry in (process / "fd").iterdir():
        try:
            target = os.readlink(entry)
            if target in listeners:
                paths.add(listeners[target])
        except FileNotFoundError:
            pass
    return paths


def owns_socket(process, path):
    return str(path) in listening_paths(process)


def collapsed_paths(paths):
    def valid(path):
        return isinstance(path, str) and re.fullmatch(r"/[a-zA-Z0-9._/-]+", path) and Path(path) != Path("/")

    need(all(map(valid, paths)), "Production and lab paths must be resolvable before creating the lab.")
    canonical = {Path(path).resolve() for path in paths}
    need(all(valid(str(path)) for path in canonical), "A canonical production path cannot be masked.")
    return sorted(str(path) for path in canonical if not any(parent in canonical for parent in path.parents))


def production_paths(primary):
    """Resolve running host containerd config plus the actual primary Docker store."""
    docker_root = primary.run("docker", "info", "--format", "{{.DockerRootDir}}", timeout=20).decode().strip()
    paths = {*STANDARD, str(Path(primary.socket).resolve()), docker_root}
    found = False
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            if not (proc / "ns/net").samefile("/proc/self/ns/net"):
                continue
            name = (proc / "comm").read_text().strip()
            if name not in ("dockerd", "containerd"):
                continue
            _, args = options(int(proc.name), name)
            listeners = listening_paths(proc)
        except FileNotFoundError:
            continue
        paths.update(listeners)
        if name == "dockerd":
            found |= any(Path(path).resolve() == Path(primary.socket).resolve() for path in listeners)
            config_path = Path(args.get("--config-file", "/etc/docker/daemon.json"))
            paths.add(str(config_path))
            cfg = json.loads(config_path.read_text()) if config_path.exists() else {}
            for key in ("data-root", "exec-root", "containerd", "pidfile"):
                value = args.get("--" + key, cfg.get(key))
                if value:
                    paths.add(value)
        else:
            config_path = Path(args.get("--config", "/etc/containerd/config.toml"))
            paths.add(str(config_path))
            cfg = tomllib.loads(config_path.read_text()) if config_path.exists() else {}
            need(not cfg.get("imports"), "Resolve imported production containerd configuration before using this lab.")
            for key, fallback in (("root", "/var/lib/containerd"), ("state", "/run/containerd"),
                                  ("address", "/run/containerd/containerd.sock")):
                value = cfg.get("grpc", {}).get(key, fallback) if key == "address" else cfg.get(key, fallback)
                paths.add(args.get("--" + key, value))
    need(found, "The production Docker listener could not be attributed to its running daemon.")
    return collapsed_paths(paths)


def ensure_masked(process, paths):
    for path in map(Path, paths):
        try:
            visible = process / "root" / path.relative_to("/")
            exposed = visible.samefile(path)
        except (FileNotFoundError, PermissionError, NotADirectoryError):
            exposed = False
        need(not exposed, "The lab can access a production Docker or containerd resource.")


def layout(root):
    return {key: root / name for key, name in (
        ("socket", "docker.sock"), ("containerd", "containerd.sock"), ("images", "images"),
        ("exec", "exec"), ("ctr_data", "containerd-data"), ("ctr_state", "containerd-state"),
        ("docker_cfg", "docker.json"), ("ctr_cfg", "containerd.toml"), ("pidfile", "docker.pid"))}


def launch_lab(primary, root, program, control_root, config):
    from system_recovery import verify_program

    root = private_dir(root)
    paths = collapsed_paths([*production_paths(primary), str(control_root), str(config)])
    need(not any(root.iterdir())
         and all(disjoint(root, Path(path)) for path in paths)
         and all(disjoint(root, Path(path)) for path in ("/tmp", "/var/tmp", "/home", "/root", "/run/user"))
         and len(os.fsencode(layout(root)["containerd"])) < 104
         and not any(c.isspace() or c in "%\"\\" for c in str(root)),
         "Use a short, empty private lab path away from production and the control root.")
    atomic_json(root / "mask.json", paths)
    program_copy = root / "program"
    received = verify_program(program.parent)
    shutil.copytree(program.parent, program_copy)
    need(verify_program(program_copy) == received, "The lab executable differs from the enrolled source revision.")
    host = Host()
    host.run("systemd-run", "--quiet", "--expand-environment=no", "--unit=" + UNIT, "--service-type=exec",
             "--property=PrivateNetwork=yes", "--property=PrivateMounts=yes",
             "--property=ProtectSystem=strict", "--property=ProtectHome=yes",
             "--property=PrivateTmp=yes", "--property=Delegate=yes",
             "--property=KillMode=control-group", "--property=Restart=no",
             "--property=RuntimeMaxSec=7200s", "--property=TimeoutStopSec=30s",
             f"--property=ReadWritePaths={root}",
             "--property=InaccessiblePaths=" + " ".join("-" + path for path in paths),
             "--", "unshare", "--pid", "--fork", "--mount-proc", "--kill-child",
             program_copy / "wd00.py", "lab-worker", root, "--confirmed", timeout=20)
    return {"unit": UNIT}


def lab_worker(root):
    root = private_dir(root)
    files = layout(root)
    need(os.getpid() == 1 and any(line.endswith("/" + UNIT)
                                 for line in Path("/proc/self/cgroup").read_text().splitlines()),
         "Start the lab worker in the isolated systemd unit.")
    for key in ("images", "exec", "ctr_data", "ctr_state"):
        files[key].mkdir(mode=0o700)
    files["ctr_cfg"].write_text(
        "version = 2\n"
        f"root = {json.dumps(str(files['ctr_data']))}\n"
        f"state = {json.dumps(str(files['ctr_state']))}\n"
        'disabled_plugins = ["io.containerd.grpc.v1.cri"]\n'
        f"[grpc]\naddress = {json.dumps(str(files['containerd']))}\n")
    atomic_json(files["docker_cfg"], {})
    with subprocess.Popen(["containerd", "--config", files["ctr_cfg"]], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL) as containerd:
        try:
            deadline = time.monotonic() + 35
            while not files["containerd"].is_socket():
                need(containerd.poll() is None and time.monotonic() < deadline, "Private containerd failed to start.")
                time.sleep(0.5)
            args = ["dockerd", "--config-file", files["docker_cfg"], "--host", "unix://" + str(files["socket"]),
                    "--containerd", files["containerd"], "--containerd-namespace", "wd00",
                    "--containerd-plugins-namespace", "wd00-plugins", "--data-root", files["images"],
                    "--exec-root", files["exec"], "--pidfile", files["pidfile"], "--bridge", "none",
                    "--iptables=false", "--ip6tables=false", "--ip-forward=false", "--ip-masq=false"]
            with subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as docker:
                need(docker.wait() == 0, "Private Docker daemon exited.")
        finally:
            if containerd.poll() is None:
                containerd.send_signal(signal.SIGTERM)
                try:
                    containerd.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    containerd.kill()


def lab_processes(primary):
    group = primary.unit_property(UNIT, "ControlGroup").strip()
    need(group.startswith("/") and group.endswith("/" + UNIT), "Start the dedicated lab unit first.")
    daemons = {"dockerd": [], "containerd": []}
    for process in Path("/proc").glob("[0-9]*"):
        try:
            if not any(line.endswith(":" + group) for line in (process / "cgroup").read_text().splitlines()):
                continue
            name = (process / "comm").read_text().strip()
        except FileNotFoundError:
            continue
        if name in daemons:
            daemons[name].append(int(process.name))
    need(all(len(pids) == 1 for pids in daemons.values()), "The lab Docker and containerd pair is not ready.")
    return daemons["dockerd"][0], daemons["containerd"][0]


def check_lab(primary, socket, *, empty):
    root = private_dir(Path(socket).parent)
    files = layout(root)
    need(Path(socket) == files["socket"] and not files["socket"].samefile(primary.socket),
         "Use the dedicated lab Docker socket.")
    pid, containerd_pid = lab_processes(primary)
    docker, args = options(pid, "dockerd")
    ctr, ctr_args = options(containerd_pid, "containerd")
    expected = {"--host": "unix://" + str(files["socket"]), "--config-file": str(files["docker_cfg"]),
                "--containerd": str(files["containerd"]), "--data-root": str(files["images"]),
                "--exec-root": str(files["exec"]), "--pidfile": str(files["pidfile"]),
                "--containerd-namespace": "wd00", "--containerd-plugins-namespace": "wd00-plugins",
                "--bridge": "none", "--iptables": "false", "--ip6tables": "false",
                "--ip-forward": "false", "--ip-masq": "false"}
    need(args == expected
         and ctr_args == {"--config": str(files["ctr_cfg"])}
         and json_file(private_file(files["docker_cfg"])) == {},
         "Docker or containerd is not using the dedicated execution configuration.")
    cfg = tomllib.loads(private_file(files["ctr_cfg"]).read_text())
    need(cfg == {"version": 2, "root": str(files["ctr_data"]), "state": str(files["ctr_state"]),
                 "grpc": {"address": str(files["containerd"])},
                 "disabled_plugins": ["io.containerd.grpc.v1.cri"]},
         "The lab containerd storage, runtime or socket differs from the private layout.")
    for key in ("images", "exec", "ctr_data", "ctr_state"):
        info = absolute_dir(files[key]).stat()
        need(info.st_uid == os.geteuid() and not stat.S_IMODE(info.st_mode) & 0o022,
             "The private engine directory has unexpected ownership or write permissions.")
    need(all((docker / "ns" / ns).samefile(ctr / "ns" / ns)
                 and not (docker / "ns" / ns).samefile("/proc/self/ns/" + ns) for ns in ("net", "mnt", "pid"))
         and (docker / "root/proc/1/ns/pid").samefile(docker / "ns/pid")
         and (docker / "cgroup").read_bytes() == (ctr / "cgroup").read_bytes()
         and any(line.endswith("/wd00-image-lab.service") for line in (docker / "cgroup").read_text().splitlines())
         and owns_socket(docker, files["socket"]) and owns_socket(ctr, files["containerd"]),
         "The Docker and containerd pair must own private sockets in the isolated lab unit.")
    paths = collapsed_paths([*production_paths(primary), *json_file(private_file(root / "mask.json"))])
    need(all(disjoint(root, Path(path)) for path in paths), "The lab overlaps a production container resource.")
    ensure_masked(docker, paths)
    ensure_masked(ctr, paths)
    links = json.loads(primary.run("nsenter", "--target", pid, "--net", "ip", "-j", "link", "show", timeout=20))
    need(len(links) == 1 and links[0]["ifname"] == "lo", "The lab network must have only loopback.")
    offline = Host(files["socket"])
    value = offline.run("docker", "info", "--format", "{{.DockerRootDir}}", timeout=20).decode().strip()
    need(Path(value).resolve() == files["images"], "The lab Docker engine is using another store.")
    if empty:
        need(not offline.image_ids() and not offline.run("docker", "container", "ls", "--all", "--quiet", timeout=20),
             "The offline engine must use a separate empty image and container store.")
        endpoint = ("ctr", "--address", files["containerd"])
        namespaces = primary.run(*endpoint, "namespaces", "ls", "--quiet", timeout=20).decode().split()
        for namespace in namespaces:
            need(namespace in ("wd00", "wd00-plugins", "default") and
                 not primary.run(*endpoint, "--namespace", namespace, "content", "ls", "--quiet", timeout=20).strip(),
                 "The independent restore requires an unused containerd content store.")
    return offline
