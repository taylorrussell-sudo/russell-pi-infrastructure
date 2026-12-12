# WD-00 removable software recovery runbook

This path archives a **complete qualified ARM64 Docker image** on a dedicated encrypted Restic USB repository. It uses the existing cloud repository for canonical HA configuration, SQLite and pre-migration state. Both paths must be verified before cutover can advance. Ordinary Docker startup, the consolidated four-category backup, the Mountain callout, timer, notifications, existing lock order and the small System export continue using their installed settings. The USB can be disconnected during normal operation and after qualification. The cloud full-image path remains available with the default plan.

Examples use private local variables. Never commit their values, raw inventory, the key, or image data. Run commands that modify local installation, media, Docker or maintenance state only within their separately approved scope.

## Install and verify the utility

Start with a settled transaction, the previously verified System snapshot, and the old source revision recorded in `system-proof.json`. Use the reviewed PR commit in `wd_revision`. Run the **reviewed checkout's** utility for the atomic program change. The command uses the existing journal and shared locks. It leaves the old program at `program-inactive`, keeps the original systemd drop-in and enrollment, and checks the staged program before and after exchange.

```bash
wd_source="$wd_checkout/tools/wd00/wd00.py"
wd_previous=a952483fc31c432de2295307ca239b6c21c491d6
"$wd_source" --root "$wd_root" install-update --source "$wd_checkout" \
  --expected-current "$wd_previous" --revision "$wd_revision" --confirmed
wd() { "$wd_root/program/wd00.py" --root "$wd_root" "$@"; }
wd status
wd run-backup --confirmed
wd verify-system --confirmed
```

Verify the actual System snapshot contains the new installed program and previous recovery receipts. This refresh is required before preparing a transaction. If installation is interrupted, verify the two source hashes and rerun the exact install command. Reverting is an explicit action while the Core transaction is settled:

```bash
"$wd_source" --root "$wd_root" rollback-update \
  --expected-current "$wd_revision" --revision "$wd_previous" --confirmed
wd run-backup --confirmed
wd verify-system --confirmed
```

Use the revised checkout for the atomic switch even when the installed program is old. The original program retains support for existing cloud receipts. Removable receipts deliberately use a separate field and require the revised reader. Restore the previous program's own System proof before using it for another transaction. If a prior prepared transaction is unresolved, resolve it using the currently installed utility before switching revisions. Keep the separately retained old program and System snapshot available.

## Qualify and enroll the dedicated USB

Identify the physical USB locally and independently compare its filesystem UUID and disk serial before approval. This utility only accepts a direct, writable ext4 or XFS filesystem on a USB block device with a unique UUID, an explicit disk serial, and a trusted mount root on a separate filesystem. It never partitions, formats or mounts a device. If the connected 64 GB drive fails qualification, stop and review its identity and existing filesystem with the owner. Use an already approved mount path and a nonempty owner-only password file stored **off** the same filesystem. Keep an independent way to retrieve the key.

```bash
wd media-probe "$wd_usb_mount"
wd media-enroll "$wd_usb_mount" --uuid "$wd_usb_uuid" --serial "$wd_usb_serial" \
  --media-key "$wd_usb_key_file" --confirmed
wd media-check --media-key "$wd_usb_key_file"
```

Enrollment creates only the private `wd00-restic` directory and its encrypted repository. It refuses existing content at that path. Following an interrupted enrollment, verify the existing repository ID with the local Restic client and approved key, then use `--existing-repository FULL_ID` at the same identity checks. A partial initialization with no valid repository ID needs operator review. The repository identity, UUID, serial, mount and filesystem type are recorded privately. Every removable operation validates them and opens the mounted repository before calling Restic. Its credential environment and local descriptor path are separate from Google Drive. Review the actual capacity and write/restore throughput before relying on flash media. Preparation checks free space first against Docker's reported bytes and again against the exact archive size plus reserve. Restore checks the local staging filesystem.

## Qualify and capture the installed software

Reuse the two existing private package inventories, in `pip inspect` JSON form or as name/version maps. The capture reads the exact live container by full ID without executing it. The draft maps every Docker writable-layer path to an explicit review. Review the contents, including files outside site-packages, and finalize the owner-only JSON. Move only reviewed transient entries to `exclude` with a specific reason. Only checked code, needed files and deletions go into the build context. Exclude credentials, private settings, config, recorder, cache, logs and other volatile or state data. Confirm the secret review with `reviewed_no_secrets` only after checking actual content, including any secrets embedded in otherwise ordinary files. Keep the context and audit receipt private.

```bash
wd runtime-diff "$wd_core_id" --output "$wd_review"
wd capture-runtime "$wd_core_id" 2026.10.2 --metadata "$wd_oci_a" \
  --review "$wd_review" --baseline-packages "$wd_official_packages" \
  --live-packages "$wd_live_packages" --destination "$wd_build_context" --confirmed
```

Compare reported counts with the accepted **1,627 → 1,649** inventory, including **22 additions and 25 replacements**. The complete live version inventory must match. Capture streams reviewed file bytes and metadata into the overlay and independently records package metadata. It excludes generated bytecode. Changes to hard links, unsupported special files, escaping links, or extra layers/paths fail for review. The byte and diff checks run again against the source, including while sealing the stopped checkpoint. Never commit the running production container or mount its config into a build.

Build from the exact verified official ARM64 image on an isolated Docker engine on the existing Pi, using the generated context with a disposable preloaded base alias. The Docker engine itself needs no network routes. Verify that the alias points to the official config and ordered layer identities before building. With one task at a time, use an approved rehearsal window, console supervision and current headroom checks. The supplied engine has no enforceable memory controls. Avoid concurrent heavy activity and stop the rehearsal on sustained memory/swap or I/O pressure. No host resource configuration is needed.

```bash
docker --host "unix://$wd_builder_socket" build --pull=false --network=none \
  --build-arg "WD00_BASE=$wd_verified_base_alias" --tag "$wd_recovery_ref" "$wd_build_context"
wd_built_id=$(docker --host "unix://$wd_builder_socket" image inspect --format '{{.Id}}' "$wd_recovery_ref")
docker --host "unix://$wd_builder_socket" image save --platform linux/arm64 \
  -o "$wd_built_archive" "$wd_built_id"
```

In the approved preparation window, preload only the qualified archive into the installed Docker engine and assign the intended private immutable-by-verification recovery reference. This only stages an image. Use the actual post-load identity. The tool checks the original layer prefix, exact layer diff IDs, image launch config, approved additions and deletions, owners/modes, file bytes and absence of extra payload before admitting the recovery archive. A changed, opaque or unsupported layer stops the procedure.

```bash
wd runtime-pin "$wd_recovery_ref" --archive "$wd_built_archive" \
  --runtime-capture "$wd_build_context/runtime.json" --output "$wd_image_receipts" --confirmed
wd plan example-a-b --to B --candidate-ref "$wd_candidate_ref" --rollback-ref "$wd_recovery_ref" \
  --image-store removable --layer captured --runtime-capture "$wd_build_context/runtime.json" \
  --image-receipts "$wd_image_receipts" --proxy "$wd_previous_proxy_file" \
  --window "$wd_window" --reserve "$wd_reserve" --confirmed
wd prepare "$wd_root/example-a-b/plan.json" --media-key "$wd_usb_key_file" --confirmed
```

The resized storage requirement applies only to software. Recheck the cloud quota still covers the normal state checkpoint and scheduled four-category job. Removable preparation records the exact snapshot and image metadata but cannot unlock freeze until clean native restore and startup pass.

## Verify independent offline recovery and disconnect

Use a separate empty Docker image and container store on the existing Pi. Use a different data-root, exec-root, local socket and PID file, with a private daemon network namespace containing only loopback. Avoid production sockets, containerd endpoints, Docker data and state. A temporary namespace and daemon can be used from the existing OS for the rehearsal if supervised and authorized. Here is a foreground example for the disposable engine, run in its own console under the approved lab scope. Supply a fresh existing private directory and an empty daemon configuration in it.

```bash
unshare --net -- bash -c '
  ip link set lo up
  exec dockerd --config-file "$1/empty.json" --host "unix://$1/docker.sock" \
    --data-root "$1/images" --exec-root "$1/exec" --pidfile "$1/dockerd.pid" \
    --bridge none --iptables=false --ip6tables=false --ip-forward=false --ip-masq=false
' bash "$wd_empty_engine"
```

A previously used builder store cannot serve as the empty proof. On the Pi, verify with the disposable socket and its actual PID. The command checks the PID owns the selected socket in an isolated network namespace, verifies separate empty storage, decrypts the USB archive into fresh staging, verifies size, bytes, platform and ordered layer identity, and imports with the existing clean-image verifier. It boots Core with synthetic empty config and no network or device mounts, verifies its loopback frontend, and compares captured package metadata. It does not restore private data into the lab. Demonstrate matched-state recovery using the existing independent encrypted cloud proof.

```bash
wd media-verify --offline-socket "$wd_empty_engine/docker.sock" \
  --offline-pid "$(cat "$wd_empty_engine/dockerd.pid")" --media-key "$wd_usb_key_file" --confirmed
wd media-disconnect --media-key "$wd_usb_key_file" --confirmed
wd run-backup --confirmed
wd verify-system --confirmed
```

Only unplug after `media-disconnect` succeeds. It verifies the enrolled repository, syncs, and uses ordinary unmount without force or lazy flags. A busy or unqualified drive remains connected. System recovery captures the removable enrollment, exact repository and media identifiers, run receipt and image hashes. Freeze requires the verified System proof to match the prepared run and its exact offline image receipt. It never reads the actual USB in a scheduled backup. Store independently accessible steps for retrieving the key and using the exact tool revision.

After acceptance of the existing cloud state checks, use the normal `promote`, guarded backup, `accept` and rollback commands. A normal rollback uses the preloaded image and verified pre-migration state. An independent software restore can use an enrolled receipt from System in a private empty directory:

```bash
wd media-restore "$wd_receipt_a" "$wd_restore_dir" --media-key "$wd_usb_key_file" --confirmed
"$wd_source" --socket "$wd_recovery_socket" import-image "$wd_restore_dir" A \
  "$wd_receipted_image" "$wd_archive_sha256" --confirmed
```

Retrieve and verify the corresponding A data snapshot through the existing encrypted cloud path before booting recovered state. B is a separate rollback pair for the later HA-MCP milestone. This verifies removable **software** recovery without the registry or NVMe. Recovery of HA config and recorder still depends on the existing encrypted state repository.
