# WD-00 operator runbook

Run synthetic tests or read the [native ARM64 procedure](native-arm64.md) for qualification. Every production command below requires a separate approved window. Commands assume local console, Bash, Python 3.11+, Docker, rsync, coreutils and Restic from the existing Rclone-backed backup installation. Run as the account authorized to preserve all numeric owners, groups and xattrs, normally root. Keep the work area and receipts on private encrypted storage. Take the existing backup/service locks and coordinate with other operators. The toolkit lock serializes its own processes. It cannot fence another root process, service manager or a separate toolkit root.

## Inventory and preparation

In an approved read-only session, set the working variables using the actual local mount, storage and full container ID. Inventory reports counts, image ID, capacity and a hash of the writable-layer diff. Docker output with configuration, paths or environment stays local in owner-only files. Review launch health, all mounts, other writers, recorder URL and required path list. Repeat for Music Assistant to establish the existing exact image. Keep its deployment as it is.

```bash
set -euo pipefail
umask 077
wd_tool="$PWD/tools/wd00/wd00.py"
wd_root=/srv/example/private-wd00
wd_id=example-a-b
wd_run="$wd_root/$wd_id"
wd_old='<full-id>'
wd_socket=/var/run/docker.sock
install -d -m 0700 "$wd_root" "$wd_run" "$wd_run/support" "$wd_run/candidate"
wd() { python3 "$wd_tool" --root "$wd_root" --socket "$wd_socket" "$@"; }
docker_local() { env -u DOCKER_HOST -u DOCKER_CONTEXT -u DOCKER_TLS -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH docker --host "unix://$wd_socket" "$@"; }
wd inventory "$wd_old" --storage "$wd_root"
docker_local container inspect "$wd_old" >"$wd_run/support/launch"
docker_local container diff "$wd_old" >"$wd_run/writable-layer.txt"
```

Acquire public raw metadata on a clean acquisition host with the toolkit checked out. Repeat for both versions, retaining the original byte streams. The anonymous public pull token stays in shell memory and goes to curl on stdin.

```bash
wd_version=2026.12.2
wd_metadata="$PWD/oci-$wd_version"
install -d -m 0700 "$wd_metadata"
read -r wd_index wd_manifest wd_config < <(
  PYTHONPATH="$(dirname "$wd_tool")" python3 -c \
    'import sys; from artifacts import OCI; print(*OCI[sys.argv[1]])' "$wd_version"
)
wd_token=$(curl --fail --silent --show-error --max-time 20 \
  'https://ghcr.io/token?service=ghcr.io&scope=repository:home-assistant/home-assistant:pull' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
wd_fetch() {
  printf 'Authorization: Bearer %s\n' "$wd_token" |
    curl --fail --silent --show-error --location --max-time 30 --header @- \
      --header 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json' \
      --output "$wd_metadata/$2.json" "https://ghcr.io/v2/home-assistant/home-assistant/$1"
}
wd_fetch "manifests/sha256:$wd_index" index
wd_fetch "manifests/sha256:$wd_manifest" manifest
wd_fetch "blobs/sha256:$wd_config" config
unset wd_token
python3 "$wd_tool" verify-oci "$wd_version" "$wd_metadata"
```

Pre-stage by the verified platform digest, using the approved acquisition path. Check the Docker image ID against the `verify-oci` output.

```bash
wd verify-oci 2026.10.2 "$wd_oci_a"
wd verify-oci 2026.12.2 "$wd_oci_b"
wd_candidate_ref='ghcr.io/home-assistant/home-assistant@sha256:4003b64579a9a0a585f141ae49a4213d92fa808af47813c8ea7f40bffeba824f'
docker_local image pull --platform linux/arm64 "$wd_candidate_ref"
docker_local image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$wd_candidate_ref"
```

Review the diff for packages, native libraries, private files and manual changes. Use an existing verified artifact if it matches the effective runtime. For required changes, create and qualify an immutable offline derivative from verified pinned wheels/files, or privately preserve the stopped effective image in a separately approved capture window. In that window, after the approved graceful stop and read-only re-inventory, `docker_local commit --pause=false "$wd_old"` creates a distinct rescue image ID. Inspect that ID, include it in `recovery_image`, and prove it boots the matching state in isolation. Mounted files still require the checkpoint. Keep rescue images and archives private on encrypted storage. Classify the plan’s `writable_layer` as `clean`, `reviewed-ephemeral` or `captured`. The `captured` plan requires a separately qualified recovery image ID. An unknown or unpreserved dependency blocks progression. Record the stopped diff hash after a rehearsal/review of the actual image, and require equality at seal. Exact hash equality can fail if runtime paths change. Investigate and start a new reviewed transaction instead of editing the journal.

Prepare a private, dedicated single-service Compose definition or explicit Docker create command from the reviewed installed launch parameters. Preserve environment, capabilities, labels as relevant, additional read-only mounts, host limits and host networking. Keep the old service/container definition available. Use the verified local image ID or qualified derivative, mount only the distinct `$wd_run/candidate` read-write at `/config`, and set restart to `no`. Use a new name or project. Capture the previous isolated proxy configuration and current asset routing in `$wd_run/support/proxy`. Place any other in-scope private launch or recovery files in `support/`. Review the Compose output privately. Preserve the original systemd/Compose/scheduler behavior and interlock concurrent start/recreate workflows for the window. A later ordinary service start must select the accepted container, so reconcile the approved service definition after acceptance and verify it in a separately approved reboot window.

```bash
docker_local compose -p "$wd_id" -f "$wd_run/candidate.compose.yaml" up \
  --no-start --no-deps --no-build --pull never homeassistant
wd_new=$(docker_local compose -p "$wd_id" -f "$wd_run/candidate.compose.yaml" ps -a -q --no-trunc homeassistant)
install -m 0600 tools/wd00/plan.example.json "$wd_run/plan.json"
```

Edit `plan.json` privately with both exact IDs, correct role, source bind path and numeric ownership. Set `required` to the installed TaskMate Store, Lovelace/dashboard and other critical asset paths. Set `recorder` to the resolved SQLite path within the bind. Resolve extra writers, external mounts, remote DBs and unrepresentable layouts before using this procedure. The toolkit supports a single writable bind per Core container and distinct canonical directories with no nested mounts. It compares Docker host settings and all additional read-only mounts. Review image entrypoint, command and environmental differences independently. Include `qualified_image` on each endpoint that uses a reviewed non-official image. For B → C, place the pinned, hashed 9.5.0 component tree at `$wd_run/mcp95`, record `wd tree-hash "$wd_run/mcp95"` as `mcp_sha256`, and pre-stage compatible Python dependencies. A → B retains 9.2.0.

## Archive, cutover and acceptance

Load the existing authorized Restic/Rclone environment from its private credential mechanism. Use the same encrypted HA repository and existing backup scheduling/retention policy. Avoid the 03:00 backup and honor the approved window. Before starting a window, verify the independent archive in an isolated image store and record the result. Archive, off-host transfer and receipt verification below can run ahead of the freeze with the approved resource controls. See [storage and coverage](backup-impact.md) and [native recovery](native-arm64.md).

```bash
snapshot_id() {
  restic snapshots --json --tag "$1" |
    python3 -c 'import json, sys; row, = json.load(sys.stdin); print(row["id"])'
}
wd begin "$wd_run/plan.json"
wd archive
restic backup --tag "wd00-$wd_id-image" "$wd_run/image"
wd verify-image "$(snapshot_id "wd00-$wd_id-image")"
wd status
```

Confirm scheduled jobs, off-host capacity and quiescence. In the future production window, explicitly review what startup automations may do and whether the approved scope permits startup with them enabled. `freeze` stops the old Core and inhibits its restart. Monitor the UTC decision deadline from `status`; verify the monotonic reserve and wrap manual commands in `timeout` with the remaining seconds. If baseline and candidate stay stopped after a timeout or failure, proceed immediately to rollback. Record stop time, seal time, end-to-end transfer and restore time in the private log.

```bash
wd freeze --confirmed
wd seal --confirmed
timeout --kill-after=10s "${wd_backup_seconds:?remaining approved seconds}" \
  restic backup --tag "wd00-$wd_id-state" "$wd_run/checkpoint"
wd verify-state "$(snapshot_id "wd00-$wd_id-state")"
wd stage
wd start --confirmed
wd status
```

Check health, authenticated HA access, critical dashboards and actual recorder path/history/writes. Review Marketplace adoption, migration repairs and resource aliases. For B, check HA-MCP 9.2.0 and Music Assistant 2.10.7. For C, use the separate authorized window and apply the reviewed minimal isolated Nginx route list for the verified OAuth asset requests as needed. Validate with the deployment's `nginx -t` and approved reload command. Keep prior routes and session state ready to restore. Do the same scoped proxy check in A → B if the Core frontend hash affects the current proxy. Verify both warm and fresh browser profiles. Use the [acceptance matrix](acceptance.md) and record the observer and checks before `accept`.

```bash
docker_local container inspect --format '{{.Id}} {{.Image}} {{.State.Status}}' "$wd_new"
wd accept --confirmed
wd status
```

`accept` restores the existing unless-stopped policy for the accepted Core. The previous container remains stopped. Later reboot only under the approved reboot scope. Complete the matrix, update existing encrypted HA/host backups and verify a targeted restore and the next scheduled run. Preserve the accepted B checkpoint before authorizing C.

## Interrupted operation or failed migration

Check `wd status` and private Docker state. `freezing` can resume within the same boot and deadline after rechecking writers. `frozen`, `sealed` and `verified` can continue in order if scope and remaining time still hold. `staging` may retry an empty or complete untouched input only. Treat a partial staging copy, `starting`, failed startup, missed deadline, reboot, or uncertain acceptance as a rollback decision. `committing` records prior manual acceptance; resume it only with passing gates inside the same window. No command automatically resumes production work after a process or host restart.

Restore any changed isolated proxy routes from the saved checkpoint and validate its configuration. Run the named rollback only after confirming the relevant prior proxy route and auth treatment. `rolling_back` or `previous_starting` permits resuming rollback. The operator must check restart interlocks and the actual container state before retry. If a check fails, keep both stopped and use the recovery path below.

```bash
wd status
wd rollback --confirmed
wd status
```

Verify baseline sessions, recorder history and fresh writes, device availability by passive reads, mounted files and independent services. Report the freeze cutoff as the estimated start of candidate-era data loss. Keep failed data private for review. Never merge upgraded data files into the previous state. A rollback from A → B selects A. A rollback from B → C selects B. Recovering A after a subsequent accepted C change requires a separately reviewed recovery operation with the recorded A snapshot and seal.

## Independent recovery and post-check

Use a new private restore destination and the exact full snapshot IDs, role and seal from the separately retained receipt. Restore from the existing encrypted repository before disconnecting the isolated target if necessary. A lost local journal can be replaced operationally with that receipt. Select the exact recorded absolute subtree within each dedicated snapshot. Restic restores its contents directly below the requested target. For the image, compare the archive receipt, then import on an isolated host with an image store where that ID is absent. Do not publish a Docker socket or allow registry access during the proof.

```bash
install -d -m 0700 "$wd_image_restore" "$wd_state_restore" "$wd_fresh_config"
restic restore "$wd_image_snapshot:$wd_original_run/image" --target "$wd_image_restore" --verify
restic restore "$wd_state_snapshot:$wd_original_run/checkpoint" --target "$wd_state_restore" --verify
wd verify-bundle "$wd_state_restore" "$wd_role" "$wd_seal"
wd import-image "$wd_image_restore" "$wd_role" \
  "$wd_recovery_image" "$wd_archive_sha256" --confirmed
```

Copy verified config with `rsync -aHAXS --numeric-ids -- "$wd_state_restore/config/" "$wd_fresh_config/"`. Recreate the prior launch from the reviewed support evidence with the expected recovered image ID and the fresh config path. Boot once in isolation, verify old HA-MCP version, login, recorder history and required reads. For any later production recovery, independently approve the new launch/proxy switch and smoke tests. After an accepted cutover use the existing scheduled or authorized on-demand backup per category, record exact new IDs, restore the selected component/auth/TaskMate/frontend paths and the consistent recorder copy into a private scratch destination, and run `wd verify-recorder "$wd_restored_config" "$wd_relative_recorder" --full` before opening the recovered data with matching Core in isolation.
