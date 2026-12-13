"""Observe the installed contract and generate private inputs from verified values."""
import os
from pathlib import Path
import platform
import re
import shutil
import time

from artifacts import (HEX, ROLES, absolute_dir, atomic_bytes, atomic_json, hash_file, json_file,
                       need, private_file, Refuse)
from deployment import Deployment, shared_lock_info, trust_file, unit_argv
from images import pin, verify_local
from snapshots import discover
from transaction import Transaction, config_identity, model_hash, verify_config

CORE = "homeassistant"
RECORDER = "home-assistant_v2.db"


def observe(host, owner):
    info = host.named_container(CORE)
    labels = info["Config"]["Labels"]
    files = labels["com.docker.compose.project.config_files"].split(",")
    need(len(files) == 1 and labels["com.docker.compose.project"] == labels["com.docker.compose.service"] == CORE
         and info["HostConfig"]["NetworkMode"] == "host"
         and info["HostConfig"]["RestartPolicy"]["Name"] == "unless-stopped"
         and info["State"]["Running"], "Expected the running Docker-managed canonical Core project.")
    compose = Path(files[0])
    trust_file(compose, *owner)
    mounts = [m for m in info["Mounts"] if m["RW"]]
    mount, = mounts
    need(mount["Destination"] == "/config" and mount["Type"] == "bind",
         "Expected exactly one writable /config bind.")
    config = absolute_dir(mount["Source"])
    inode = config_identity(config, {"uid": owner[0], "gid": owner[1]})
    need(host.mounted_inode(info) == inode, "The running Core is not using the canonical config inode.")
    compose_args = ("compose", "--project-directory", compose.parent, "-p", CORE)
    need(labels["com.docker.compose.config-hash"] == host.compose_hash(compose_args, compose, CORE),
         "Running Core service hash differs from the effective Compose definition.")
    return info, compose, config


def config_requirements(config):
    store, = [p for p in (config / ".storage").iterdir()
              if p.is_file() and not p.is_symlink() and p.name.lower().startswith("taskmate")]
    dashboards = [str(p.relative_to(config)) for p in (config / ".storage").glob("lovelace*") if p.is_file()]
    need(dashboards and (config / RECORDER).is_file(), "Expected dashboard and SQLite files are missing.")
    return [str(store.relative_to(config)), *sorted(dashboards)]


def release(config, image, selected):
    version = selected["Config"]["Labels"]["io.hass.version"]
    mcp = json_file(config / "custom_components/ha_mcp_tools/manifest.json")["version"]
    matches = [role for role, versions in ROLES.items() if versions == (version, mcp)]
    need(len(matches) == 1 and selected["Os"] == "linux" and selected["Architecture"] == "arm64",
         "Core and HA-MCP versions or image platform are outside the reviewed release pairs.")
    return {"role": matches[0], "image": image}


def site_from(host, args, observed):
    _, compose, _ = observed
    unit = args.backup_unit
    command = unit_argv(host.unit_property(unit, "ExecStart"))
    paths = {Path(command[0]), *args.backup_input}
    return {"compose": str(compose), "compose_owner": args.owner, "project": CORE, "service": CORE,
            "backup_unit": unit, "backup_timer": args.timer, "backup_argv": command,
            "backup_inputs": {str(p): hash_file(p) for p in sorted(paths)},
            "recovery_inputs": sorted(str(p) for p in set(args.backup_input)),
            "shared_lock": str(args.shared_lock), "system_archive": args.system_archive,
            "dropin": f"/etc/systemd/system/{unit}.d/wd00.conf",
            "readiness": "http://127.0.0.1:8123/api/config"}


def qualify(host, root, args, installed, *, discovery=None):
    report = {}

    def check(name, fn, *, blocked=False):
        try:
            fn()
        except (Refuse, OSError, ValueError, TypeError, KeyError, RuntimeError):
            report[name] = "BLOCKED" if blocked else "FAIL"
        else:
            report[name] = "PASS"

    def inventory():
        site = installed or {}
        owner = site.get("compose_owner", args.owner)
        # Accepted provisional Compose hash is checked against its journal by the guard.
        state = Transaction(root, host) if installed and (root / "transaction.json").exists() else None
        if state is not None:
            need(state.state["phase"] in ("prepared", "accepted", "rolled_back"),
                 "An unfinished maintenance transaction requires operator review.")
            state.check_selected(state.state["selection"], need_running=True, require_policy="unless-stopped")
            return (host.named_container(CORE), state.deployment.path, state.from_dir)
        return observe(host, owner)

    def pinned():
        info, _, config = inventory()
        image, selected = host.image_details(info["Image"])
        endpoint = release(config, image, selected)
        profile = args.metadata if args.metadata else root
        verify_local(host, image, pin(profile, endpoint), identity=info["Image"])
        verify_config(config, endpoint["role"], config_requirements(config))

    def backup_contract():
        observed = inventory()
        site = installed or site_from(host, args, observed)
        deployment = Deployment(root, host, {"from": {"config": str(observed[2])}, "deployment": site})
        deployment.check_units(enrolled=bool(installed))
        shared_lock_info(Path(site["shared_lock"]))

    check("required local utilities", lambda: need(
        all(shutil.which(tool) for tool in ("docker", "restic", "rclone", "rsync", "systemctl", "git")),
        "Missing utility."))
    check("ARM64 16 KiB runtime", lambda: need(platform.machine() == "aarch64" and
                                            os.sysconf("SC_PAGE_SIZE") == 16384, "Different runtime."), blocked=True)
    check("Docker and Compose version", lambda: need(host.versions() == ("29.9.3", "5.7.1"),
                                                    "Different runtime version."))
    check("canonical Docker deployment", inventory)
    check("candidate staging filesystem", lambda: need(
        inventory()[2].stat().st_dev == root.stat().st_dev, "A different filesystem needs a different staging root."),
        blocked=not root.exists())
    check("release pins and critical configuration", pinned)
    if args.token_file:
        def readiness():
            info, _, config = inventory()
            image, selected = host.image_details(info["Image"])
            endpoint = release(config, image, selected)
            host.readiness((installed or {"readiness": "http://127.0.0.1:8123/api/config"})["readiness"],
                           private_file(args.token_file), ROLES[endpoint["role"]][0])

        check("authenticated Core readiness", readiness)
    else:
        report["authenticated Core readiness"] = "BLOCKED"
    backup_row = "backup job, timer, lock and source fingerprints"
    if installed or all((args.backup_unit, args.timer, args.shared_lock)):
        check(backup_row, backup_contract)
    else:
        report[backup_row] = "BLOCKED"
    if args.snapshots:
        options = discovery or {}
        started = time.monotonic()
        try:
            discover(host, **options)
        except Refuse as exc:
            if options.get("progress"):
                options["progress"](f"Archive selector failed after {time.monotonic() - started:.1f}s. {exc}")
            report["encrypted HA archive selector"] = "FAIL"
        else:
            report["encrypted HA archive selector"] = "PASS"
    else:
        report["encrypted HA archive selector"] = "BLOCKED"
    if installed and (root / "system-proof.json").is_file():
        from system_recovery import verify_program

        check("System recovery receipt", lambda: need(
            json_file(private_file(root / "system-proof.json"))["revision"]
            == verify_program(root / "program")["revision"], "System proof differs from installed revision."))
    else:
        report["System recovery receipt"] = "BLOCKED"
    return report


def generate(root, host, site, args):
    deployed = Transaction(root, host)
    if deployed.state:
        deployed.phase("accepted", "rolled_back")
        observed = deployed.check_selected(deployed.state["selection"], need_running=True,
                                           require_policy="unless-stopped")
        compose, config = deployed.deployment.path, deployed.from_dir
    else:
        observed, compose, config = observe(host, site["compose_owner"])
    old_id, installed = host.image_details(observed["Image"])
    old = release(config, old_id, installed)
    need((old["role"], args.to) in (("A", "B"), ("B", "C")), "Expected A to B or separate B to C.")
    new_id, _ = host.image_details(args.candidate_ref)
    recovery_id, _ = host.image_details(args.rollback_ref)
    new = {"role": args.to, "image": new_id, "ref": args.candidate_ref}
    recovery = {"role": old["role"], "image": recovery_id}
    if args.image_receipts:
        qualification = json_file(private_file(args.image_receipts))
        for key, item in (("from", old), ("to", new), ("recovery", recovery)):
            if key in qualification:
                item["qualified"] = qualification[key]
    for endpoint in (old, new, recovery):
        verify_local(host, endpoint["image"], pin(root, endpoint), identity=endpoint["image"])
    count, fingerprint = host.diff(observed["Id"])
    capture_path = None
    if getattr(args, "image_store", "cloud") == "removable" and args.layer == "captured":
        from runtime_capture import changed, comparable

        capture_path = private_file(args.runtime_capture)
        capture = json_file(capture_path)
        need(re.fullmatch(HEX, capture.get("audit", "")) and capture["source"] == observed["Id"]
             and capture["version"] == ROLES[old["role"]][0]
             and capture["diff"] == comparable(changed(host, observed["Id"])),
             "Runtime capture belongs to another source or its review is stale.")
    need((count == 0 and args.layer == "clean" or args.layer != "clean"
          and (capture_path is not None or args.diff == fingerprint))
         and (args.layer == "captured") == (recovery_id != old_id),
         "Review the stopped writable layer and provide its exact approved disposition.")
    need(args.run and all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in args.run)
         and args.run[0].isalnum() and len(args.run) <= 40, "Invalid run name.")
    run = root / args.run
    need(not run.exists() and config.stat().st_dev == root.stat().st_dev, "Use a fresh same-filesystem run.")
    verify_config(config, old["role"], config_requirements(config))
    ownership = config.stat()
    old.update(id=observed["Id"], config=str(config), uid=ownership.st_uid, gid=ownership.st_gid)
    required = config_requirements(config)
    plan = {"run": args.run, "from": old, "to": new, "recovery_image": recovery_id, "rollback_ref": args.rollback_ref,
            "deployment": site, "required": required, "recorder": RECORDER, "uids": sorted({0, old["uid"], *args.uid}),
            "writable_layer": args.layer, "reviewed_diff": fingerprint, "stop_grace": 30,
            "window_seconds": args.window, "reserve_seconds": args.reserve}
    if "qualified" in recovery:
        plan["recovery_qualified"] = recovery["qualified"]
    if getattr(args, "image_store", "cloud") == "removable":
        from removable import read_enrollment

        read_enrollment(root)
        plan["image_store"] = "removable"
        need(args.layer != "reviewed-ephemeral", "Use a clean or captured software plan for removable recovery.")
        if capture_path is not None:
            plan["runtime_capture"] = hash_file(capture_path)
    baseline = Deployment(root, host, plan)
    rendered = host.source_model(baseline.compose, compose)
    run.mkdir(mode=0o700)
    support = run / "support"
    support.mkdir(mode=0o700)
    candidate = run / "candidate"
    candidate.mkdir(mode=0o700)
    os.chown(candidate, old["uid"], old["gid"])
    shutil.copytree(root / "oci", support / "oci")
    atomic_json(support / "launch", observed)
    atomic_bytes(support / "proxy", private_file(args.proxy).read_bytes())
    if "runtime_capture" in plan:
        atomic_bytes(support / "runtime.json", capture_path.read_bytes())
    for side, ref, restart in (("candidate", new["ref"], "no"), ("final", new["ref"], "unless-stopped"),
                               ("rollback", args.rollback_ref, "unless-stopped")):
        rendered["services"][CORE].update(image=ref, restart=restart, platform="linux/arm64", pull_policy="never")
        atomic_json(support / (side + ".compose.yaml"), rendered)
    if args.to == "C":
        from artifacts import tree_hash

        source = absolute_dir(args.mcp_tree)
        plan["mcp_sha256"] = tree_hash(source)
        (run / "mcp95").mkdir(mode=0o700)
        host.copy(source, run / "mcp95")
        need(tree_hash(run / "mcp95") == plan["mcp_sha256"], "MCP handoff archive metadata changed.")
    atomic_json(run / "plan.json", plan)
    return {"run": args.run, "role": args.to, "plan": str(run / "plan.json")}


def owner(value):
    uid, gid = value.split(":")
    return [int(uid), int(gid)]


def enroll(root, host, args):
    from deployment import shared_lock_info
    from snapshots import system_path
    from system_recovery import install_program

    need(not any((root / name).exists() for name in ("site.json", "enrollment.json", "program", "oci")),
         "Use a new private root or verify the existing enrollment.")
    observed = observe(host, args.owner)
    info, compose, config = observed
    image, selected = host.image_details(info["Image"])
    endpoint = release(config, image, selected)
    need(args.metadata is not None, "Provide the verified public OCI metadata directory.")
    expected = pin(args.metadata, endpoint)
    verify_local(host, image, expected, identity=info["Image"])
    verify_config(config, endpoint["role"], config_requirements(config))
    site = site_from(host, args, observed)
    system_path(site["system_archive"])
    shared_lock_info(Path(site["shared_lock"]))
    deployment = Deployment(root, host, {"from": {"config": str(config)}, "deployment": site})
    deployment.check_units(enrolled=False)
    model = deployment.model(compose)
    for version in set(v[0] for v in ROLES.values()):
        from artifacts import verify_oci

        raw = args.metadata / "oci" / version
        verify_oci(raw, version)
    install_program(host, args.source, args.revision, root / "program")
    for version in set(v[0] for v in ROLES.values()):
        target = root / "oci" / version
        target.mkdir(parents=True, mode=0o700)
        for name in ("index.json", "manifest.json", "config.json"):
            atomic_bytes(target / name, (args.metadata / "oci" / version / name).read_bytes())
    tool = root / "program/wd00.py"
    no_whitespace = (str(tool), str(root), host.socket)
    need(not any(any(c.isspace() or c in '%"\\' for c in value) for value in no_whitespace),
         "Use plain absolute paths for the systemd wrapper.")
    dropin = f"[Service]\nExecStart=\nExecStart={tool} --root {root} --socket {host.socket} guard backup\n"
    atomic_bytes(root / "backup.conf", dropin.encode())
    atomic_json(root / "enrollment.json", {"config": str(config), "role": endpoint["role"],
                "inode": Transaction.inode(config), "file": hash_file(compose), "model": model_hash(model),
                "identity": image, "pin": expected, "ref": model["services"][CORE]["image"]})
    for name, unit in (("backup-unit.txt", site["backup_unit"]), ("backup-timer.txt", site["backup_timer"])):
        atomic_bytes(root / name, host.run("systemctl", "cat", unit, timeout=15))
    atomic_json(root / "site.json", site)
    return {"revision": args.revision, "staged_dropin": str(root / "backup.conf")}


def guard_baseline(root, host, site):
    """Keep the existing job running between reviewed enrollment and the first transaction."""
    import time

    from system_recovery import export_system

    enrolled = json_file(private_file(root / "enrollment.json"))
    info, compose, config = observe(host, site["compose_owner"])
    base = Deployment(root, host, {"from": {"config": str(config)}, "deployment": site})
    base.check_units()
    need(str(config) == enrolled["config"] and Transaction.inode(config) == enrolled["inode"]
         and compose == base.path and hash_file(compose) == enrolled["file"]
         and model_hash(base.model(compose)) == enrolled["model"], "Enrolled baseline selection changed.")
    verify_local(host, enrolled["ref"], enrolled["pin"], identity=info["Image"])
    system = export_system(root, host, site)
    started = time.time()
    host.backup(site["backup_argv"])
    after, _, _ = observe(host, site["compose_owner"])
    need(after["Id"] == info["Id"] and after["State"].get("StartedAt") == info["State"].get("StartedAt"),
         "Enrolled Core changed during the backup.")
    atomic_json(root / "backup-receipt.json", {"id": info["Id"], "inode": enrolled["inode"],
                "started": started, "ended": time.time(), "system": system})
