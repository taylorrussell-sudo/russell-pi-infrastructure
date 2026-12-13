# WD-00 removable software recovery runbook

This path archives a **complete qualified ARM64 Docker image** on a dedicated encrypted Restic USB repository. It uses the existing cloud repository for canonical HA configuration, SQLite and pre-migration state. Both paths must be verified before cutover can advance. Ordinary Docker startup, the consolidated four-category backup, the Mountain callout, timer, notifications, existing lock order and the small System export continue using their installed settings. The USB can be disconnected during normal operation and after qualification. The cloud full-image path remains available with the default plan.

Examples use private local variables. Never commit their values, raw inventory, the key, or image data. Run commands that modify local installation, media, Docker or maintenance state only within their separately approved scope.

## Install and verify the utility

Start with a settled transaction, the previously verified System snapshot, and the old source revision recorded in `system-proof.json`. Use the reviewed PR commit in `wd_revision`. Run the **reviewed checkout's** utility for the atomic program change. The command uses the existing journal and shared locks. It keeps the original systemd drop-in and enrollment, checks the staged program before and after exchange, and retains the previous program at `program-inactive`. Later updates move older hash-verified copies into `program-history/<full-revision>`. To roll back from C to B or A, pass the exact active and target revisions. Only the active program enters the bounded System export. The Git revisions and exact earlier System snapshots remain the independent sources for historical copies.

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

Reuse the accepted Lexar hardware qualification. The drive is connected and unmounted. Arrange an approved local mount of the existing ext4 filesystem and independently compare its UUID and hardware serial before enrollment. The probe does not need another write, readback or filesystem check. This utility only accepts a direct, writable ext4 or XFS filesystem on a USB block device with a unique UUID, an explicit disk serial, and a trusted mount root on a separate filesystem. It never partitions, formats or mounts a device. If the connected 64 GB drive fails qualification, stop and review its identity and existing filesystem with the owner. Use an already approved mount path and a nonempty owner-only password file stored **off** the same filesystem. Keep an independent way to retrieve the key.

```bash
wd media-probe "$wd_usb_mount"
wd media-enroll "$wd_usb_mount" --uuid "$wd_usb_uuid" --serial "$wd_usb_serial" \
  --media-key "$wd_usb_key_file" --confirmed
wd media-check --media-key "$wd_usb_key_file"
```

Enrollment creates only the private `wd00-restic` directory and its encrypted repository. It refuses existing content at that path. Following an interrupted enrollment, verify the existing repository ID with the local Restic client and approved key, then use `--existing-repository FULL_ID` at the same identity checks. A partial initialization with no valid repository ID needs operator review. The repository identity, UUID, serial, mount and filesystem type are recorded privately. Every removable operation validates them and opens the mounted repository before calling Restic. Its credential environment and local descriptor path are separate from Google Drive. Review the actual capacity and write/restore throughput before relying on flash media. Preparation checks free space first against Docker's reported bytes and again against the exact archive size plus reserve. Restore checks the local staging filesystem.

## Run preparation while Core remains online

Use a daytime supervised preparation window. Submit the individual stages with `prep-job`. Each job is a transient systemd service that survives terminal disconnects and has a hard runtime limit. The private status and sanitized progress files remain after exit and reboot. Jobs never start automatically on reboot. The job wrapper refuses 02:30–04:00 local time or a limit that would run into 02:30, including 60 seconds for cleanup. Schedule lengthy direct maintenance commands and supervised lab builds outside that same window. Budget enough time to finish or stop them before 02:30 and resume after 04:00. The existing 03:00 consolidated backup, 30-minute timeout, alerts and shared flock remain in place. Wait for a preparation job to finish before requesting a manual consolidated backup. Stop or investigate failed work before retrying under a fresh job name. Use `prep-status` and the returned private progress file or `journalctl -u wd00-prep-<job>.service`.

The values below are absolute local paths. The utility selects the canonical running Core and checks its exact ID. It accepts the private name-to-version-list inventory from the installed preparation, plus the earlier supported formats. Save the audit outside canonical configuration and within an owner-only directory.

```bash
wd prep-job --confirmed --limit 1200 audit-a -- runtime-audit --output "$wd_review"
wd prep-status audit-a
jq '.exceptions' "$wd_review"
```

The audit matches changed files against installed Python RECORD hashes, checks distribution metadata, scans for common secret markers, excludes known state and volatile paths, and fingerprints every remaining file. A matching RECORD gives attribution. It cannot establish that arbitrary content is free of secrets. Review the private exception report and any flagged files locally, with the audit and approved image bytes kept off GitHub. Use one entry per exception in an owner-only approvals file. Leave `--approvals` out if there are none. Example:

```json
{
  "etc/example-policy": {
    "fingerprint": "<exact fingerprint from the audit>",
    "action": "include",
    "reason": "Reviewed as required application software and free of private state"
  }
}
```

The PEM exception covers only `certifi/cacert.pem` in the installed Certifi 2026.11.20 package. The audit requires a matching, co-located installed `METADATA` and `RECORD` claim plus exact bytes from the public wheel. The PyPI wheel SHA-256 is `7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f`. Its 223,646-byte bundle contains 113 public CA certificates and has SHA-256 `bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1`. Capture checks the pin before writing the file. A mismatch stops capture even with a manual approval. Any future release needs a reviewed public artifact pin. [PyPI release metadata](https://pypi.org/pypi/certifi/2026.11.20/json)

Choose `exclude` only for an exception confirmed to be unrelated to the software needed for recovery. Do not approve credentials or private content. An unsupported or protected package path blocks capture. Resolve it locally before proceeding. Record the SHA-256 only after reviewing the audit. The capture checks that exact report, fingerprints, distribution versions, and each approved file chunk before writing it into a fresh private build context. A later stopped replay compares all selected bytes, manually excluded bytes, file metadata, full package metadata and the exact diff. A changed source needs a fresh audit and approval.

```bash
wd_audit_sha=$(sha256sum "$wd_review")
wd prep-job --confirmed --limit 1200 capture-a -- capture-runtime 2026.10.2 \
  --metadata "$wd_oci_a" --review "$wd_review" --audit-sha256 "${wd_audit_sha%% *}" \
  --approvals "$wd_approvals" --baseline-packages "$wd_official_packages" \
  --live-packages "$wd_live_packages" --destination "$wd_build_context"
wd prep-status capture-a
```

Check the reported **1,627 → 1,649** distributions, **22 additions**, **25 replacements** and **zero removals** against the accepted private inventories. Copy neither the raw container filesystem nor the mounted HA configuration. Only reviewed software goes into the full image. Never commit or install packages in the running container.

## Build and pin in a supervised native lab

Use a fresh short mode-0700 NVMe path for the builder, such as `/var/lib/wd00-lab-build`. Use a path outside the WD-00 control root, home and temporary directories. Start `wd00-image-lab.service` during the approved qualification window. It runs an explicit Docker and containerd pair with separate sockets, data and execution directories, PID and namespaces, with production paths masked. `lab-check` verifies the actual processes own those sockets, use the dedicated configuration, share the private PID, mount and loopback-only network namespaces, and cannot see the production Docker or containerd resources, canonical config, or WD-00 control directory. The unit gets only a hash-verified program copy. Its private `/proc` prevents reaching host daemon paths through a host process mount namespace. An unsupported service layout or failed proof blocks use on the installed OS. Use alternate boot only if equivalent isolation cannot be established. For that fallback keep the production system and Docker storage offline, and demonstrate the same empty-store and network checks with the exact image and receipt.

```bash
wd lab-start "$wd_builder" --confirmed
wd lab-check "$wd_builder"
wd_builder_socket="$wd_builder/docker.sock"
"$wd_source" --socket "$wd_builder_socket" import-image "$wd_official_archive_dir" A \
  "$wd_official_image" "$wd_official_archive_sha256" --confirmed
docker --host "unix://$wd_builder_socket" image tag "$wd_verified_base_id" "$wd_verified_base_alias"
docker --host "unix://$wd_builder_socket" build --pull=false --network=none \
  --build-arg "WD00_BASE=$wd_verified_base_alias" --tag "$wd_recovery_ref" "$wd_build_context"
wd_built_id=$(docker --host "unix://$wd_builder_socket" image inspect --format '{{.Id}}' "$wd_recovery_ref")
docker --host "unix://$wd_builder_socket" image save --platform linux/arm64 \
  -o "$wd_built_archive" "$wd_built_id"
"$wd_root/program/wd00.py" --root "$wd_root" --socket "$wd_builder_socket" runtime-pin \
  "$wd_recovery_ref" --archive "$wd_built_archive" --runtime-capture "$wd_build_context/runtime.json" \
  --output "$wd_builder_receipt" --confirmed
systemctl stop wd00-image-lab.service
```

Use the exact recognized image identity returned by the verified official import as `wd_verified_base_id`. The private archive was acquired and pinned separately. Work through one heavy task at a time, with local console supervision and current headroom checks. The supplied Docker environment does not enforce memory limits. Watch RAM, swap and I/O, and stop the isolated work if production responsiveness degrades. An opaque or unsupported build layer, unexpected files or intact production sockets are stop conditions.

In the separately approved preparation window, preload the verified archive into the installed engine, assign its private recovery reference and pin its actual imported identity. This stages software without starting a container. Measure capacity and elapsed time. The accepted Lexar test measured approximately **4.3 MiB/s** sustained write and **110 MiB/s** late readback. As a planning reference, 4 GiB at the observed write rate takes about 16 minutes and 8 GiB about 32 minutes. Restic compression, encryption, exact hashing, archive save and readback change the actual time. Size and time the complete preparation outside the outage. The USB transfer has its own configurable `--media-timeout` and the job has a separate total limit.

```bash
wd runtime-pin "$wd_recovery_ref" --archive "$wd_built_archive" \
  --runtime-capture "$wd_build_context/runtime.json" --output "$wd_image_receipts" --confirmed
wd plan example-a-b --to B --candidate-ref "$wd_candidate_ref" --rollback-ref "$wd_recovery_ref" \
  --image-store removable --layer captured --runtime-capture "$wd_build_context/runtime.json" \
  --image-receipts "$wd_image_receipts" --proxy "$wd_previous_proxy_file" \
  --window "$wd_window" --reserve "$wd_reserve" --confirmed
wd prep-job --confirmed --limit 5400 archive-a -- prepare "$wd_root/example-a-b/plan.json" \
  --media-key "$wd_usb_key_file" --media-timeout 3600
wd prep-status archive-a
```

Record the exact online replay time and the stopped verification limit in the private progress log. Stop plus replay must fit before the rollback reserve. Replay remains a complete byte and metadata check of the stopped source and is capped at twice the measured replay plus 15 seconds, with a 30-second floor and the existing 15-minute export ceiling. A longer measured replay blocks freeze. A timeout or mismatch during the stopped replay keeps the transaction frozen for rollback and never authorizes candidate startup. Budget the rest of the outage for coherent state sealing, encrypted cloud backup and restore, startup and the rollback reserve. Use the previously measured 50-second HA restore and 112-second consolidated backup as planning evidence and check current observed timing. Keep the cloud quota for the existing state checkpoint and four-category job.

## Verify from the USB in a fresh lab and disconnect

Stop the builder first. Start the supervised lab against a new empty mode-0700 NVMe directory. A previously used image or containerd content store cannot serve as evidence. The qualification decrypts the exact USB archive, checks the full image, imports it into the empty ARM64 Docker and containerd stores and boots Core with synthetic empty config, zero external networking and no production mounts. It checks the local frontend, representative HA-MCP, Hyundai/Kia, Lennox and auth imports, synthetic JWT and MCP serialization, and the complete captured package metadata fingerprint. Provider connectivity and production authentication remain independent acceptance checks.

```bash
wd lab-start "$wd_empty_engine" --confirmed
wd lab-check "$wd_empty_engine"
wd prep-job --confirmed --limit 3600 restore-a -- media-verify --offline-lab "$wd_empty_engine" \
  --media-key "$wd_usb_key_file" --media-timeout 1800
wd prep-status restore-a
```

After the restore job passes:

```bash
systemctl stop wd00-image-lab.service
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
