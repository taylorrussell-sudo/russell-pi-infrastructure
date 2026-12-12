# WD-00 operator runbook

Production enrollment and execution require separate approval. Start with the [native Pi rehearsal](native-arm64.md). The toolkit uses the existing Core Compose project, service, canonical configuration directory, encrypted Restic/Rclone repository and backup schedule. It currently supports one effective, regular Compose file and one writable Core bind with SQLite inside it. It requires a local Docker Unix socket, systemd entrypoints, and a private work area on the same filesystem as the canonical config. If the installed layout differs, stop and review the adapter before enrollment.

## One-time enrollment and per-release plan

Use the existing private engineering checkout at a stable path for the units. Run from the local console with the ownership needed to preserve numeric owners and xattrs. Use one fixed private root for the service and backup. Take any site-wide coordinator lock and account for host-level writers and every timer, cron job or operator action that can start Core or back it up.

```bash
set -euo pipefail
umask 077
wd_tool="$PWD/tools/wd00/wd00.py"
wd_root=/srv/example/private-wd00
wd_socket=/var/run/docker.sock
wd_id=example-a-b
wd_run="$wd_root/$wd_id"
wd_from='<full-current-Core-container-ID>'
wd() { "$wd_tool" --root "$wd_root" --socket "$wd_socket" "$@"; }
docker_local() { env -u DOCKER_HOST -u DOCKER_CONTEXT -u DOCKER_TLS -u DOCKER_TLS_VERIFY -u DOCKER_CERT_PATH docker --host "unix://$wd_socket" "$@"; }
install -d -m 0700 "$wd_root" "$wd_run" "$wd_run/support" "$wd_run/candidate"
install -m 0600 tools/wd00/plan.example.json "$wd_run/plan.json"
wd inventory "$wd_from" --storage "$wd_root"
docker_local container inspect "$wd_from" >"$wd_run/support/launch"
docker_local container diff "$wd_from" >"$wd_run/writable-layer.txt"
```

- Fill the [private plan example](../../tools/wd00/plan.example.json) with observed paths, numeric owners, Compose project/service, required TaskMate/dashboard files, backup argv and systemd unit names. Own the empty candidate directory with the baseline config UID/GID. Set the two maintenance durations from measured practice. Inventory Music Assistant’s current identity with the same read-only command. Leave its deployment alone.
- Copy the effective original Compose file twice into `support/candidate.compose.yaml` and `support/rollback.compose.yaml` (owner-only). Change only the Core service image, platform to `linux/arm64`, and pull policy to `never`. Both variants use the original canonical `/config` bind source and existing `unless-stopped` restart specification. Use the measured image ID as the runtime check and an exact preloaded digest reference or a verified local tag as the Compose reference. Qualify any local alias and its actual ID. The tool validates both rendered models against the original and the selected Core container’s Compose hash and live mount inode.
- Put previous proxy configuration in `support/proxy` and include the private effective launch/backup unit definitions and necessary recovery dependencies in `support/`. Use the same backup command, environment, consistency path and repository already owned by the service. The plan’s `backup_inputs` hashes the executable script(s), wrapper files and source-selection inputs. Existing configuration and secrets remain outside Git. `snapshot_config` gives the exact subtree used by a scheduled HA snapshot. If the existing consistent DB is stored within that subtree at another relative path, specify `snapshot_recorder`. A different snapshot layout needs an adapter review.
- Audit all possible entrypoints. For the supported installation, wrap the existing launch service’s `ExecStart` and `ExecStop` (if present), and the scheduled HA backup service’s `ExecStart` with WD-00. Keep the original unit definitions for recovery. The backup command must wait for its workers and retain the default systemd control-group cleanup so a timed-out job cannot leave an unguarded worker. Keep unchanged activation, service environment, user, working directory, timer and timeout settings. For example, use `systemctl edit "$wd_launch_unit"` to install a drop-in with `[Service]`, a blank `ExecStart=`, then `ExecStart=/absolute/checkout/tools/wd00/wd00.py --root /srv/example/private-wd00 --socket /var/run/docker.sock guard launch`. Use paths without whitespace in the guard invocation. For an existing stop command use the equivalent `ExecStop=` pair with `guard stop`. Use the analogous backup drop-in with `guard backup`. Run `systemctl daemon-reload` and review `systemctl show -p ExecStart -p ExecStop -p NeedDaemonReload "$wd_launch_unit" "$wd_backup_unit"`. Verify the active timer targets that backup unit and no unguarded scheduled path remains. A guard without a journal fails with a nonzero status, so enroll just before successful `begin` or `prepare` in the approved enrollment window. If validation fails, restore the original definitions before leaving that window.
- The guard holds the same file lock as maintenance, checks journal phase, and verifies the canonical deployed selection. Backup additionally requires the running Core to hold the canonical inode. A guarded job during an incompatible transition fails visibly. An already running backup keeps the lock and blocks the change. All service and backup writers must honor this entrypoint. Direct Docker operations bypass the guard and must be interlocked separately.

## Images and dependencies

Retain raw GHCR `index.json`, `manifest.json`, `config.json` for each release under `$wd_run/support/oci/<version>/`. A clean acquisition host can [retrieve the immutable objects](#retrieve-public-oci-evidence). Preload by the qualified platform manifest and record the observed ID with both image inspect modes. An OCI index, selected ARM64 manifest and configuration digest are distinct pins. Docker may report the index as the local ID. A classic-store or offline import can report the config digest. WD-00 validates the selected ARM64 layers and requires the exact pinned config blob inside a tag-free archive.

```bash
wd verify-oci 2026.10.2 "$wd_run/support/oci/2026.10.2"
wd verify-oci 2026.12.2 "$wd_run/support/oci/2026.12.2"
docker_local image inspect --format '{{.Id}}' "$wd_ref"
docker_local image inspect --platform linux/arm64 --format '{{.Os}}/{{.Architecture}} {{json .RootFS.Layers}}' "$wd_ref"
```

Review every stopped writable-layer diff. Record `clean`, `reviewed-ephemeral` or `captured` and the stopped diff fingerprint. Required unpreserved changes block progression. In a separately approved capture window an exact stopped `docker_local commit --pause=false "$wd_from"` can preserve the writable layer. Prefer a reproducible offline derivative from verified pinned dependencies when it reproduces that runtime. A non-official endpoint needs `qualified` with independently recorded `id`, `config`, `layers` and optional `manifest`. For a distinct captured recovery image record the equivalent `recovery_qualified`. Verify a clean offline image import and boot before the production window. Reserve capacity for both transfer directions and every temporary copy. [Backup impact](backup-impact.md)

For B → C, add the pinned HA-MCP 9.5.0 component tree at `$wd_run/mcp95` and record `wd tree-hash "$wd_run/mcp95"` as `mcp_sha256`. Keep its dependencies preloaded, pin the effective Core image, and stage the approved isolated proxy routes separately. A → B keeps HA-MCP 9.2.0. Keep the prior routes available for rollback.

## Execute in the approved window

Load the existing Restic/Rclone credentials from their authorized local mechanism. Confirm the protected rollback reserve, unattended jobs, actual memory/disk/inodes, startup automation scope and expected dependencies. The first command can run before the freeze. Each command shows its observed phase. The second command fences ordinary service/backup calls before stopping Core, backs up and restores the sealed checkpoint, exchanges the two config directories under the same canonical name, publishes the pinned Compose file, and starts only the candidate. The original tree ends up in private staging. A similar process reverses it. At any interruption use `status` before issuing the next command.

```bash
wd prepare "$wd_run/plan.json" --confirmed
wd promote --confirmed
wd status
```

After candidate startup, conduct the authenticated, recorder, Marketplace, device and browser checks from the [acceptance matrix](acceptance.md). Review OAuth assets and Nginx locally if an approved scoped change is required. The real HA API request in `accept` requires an existing authorized token in a private owner-only file. Record the manual migration evidence in an owner-only JSON file with `run`, `role`, `container` from `promote`, and nonempty evidence references for `marketplace`, `recorder`, `dashboard`, `mcp`, and `launch`. The launch entry should record the effective unit and durable Compose review. These references supplement the automated checks.

Run the existing guarded backup service once on demand to produce candidate coverage evidence. Resolve the exact full HA snapshot ID from its private job report or `restic snapshots --json`. Allow enough time for this run and restore, and stop at the decision deadline. `accept` checks the guard receipt against the active candidate, restores the scoped encrypted backup and verifies critical files, Marketplace/HA-MCP state and a consistent recorder with retained history and fresh writes. It verifies the launch configuration and actual process bind again before recording acceptance intent and enabling the Docker restart policy. A container being up cannot satisfy this gate.

```bash
systemctl start "$wd_backup_unit"
wd accept "$wd_live_snapshot" --token-file "$wd_token_file" --migration-file "$wd_report" --confirmed
wd status
```

Use the separately approved reboot scope for the final integrated check. Test the existing ordinary service restart and scheduled backup, including a representative encrypted restore, and preserve current schedule and retention. Capture the next separately reversible B checkpoint before C.

## Interrupted operation and rollback

- In `freezing` through `reconciling`, `wd promote --confirmed` can resume inside the same boot and deadline when preconditions still hold. An incomplete staging copy, directory or Compose drift, `starting`, failed startup, reboot before decision, or missed deadline calls for rollback. The guard denies ordinary launch/stop and denies backup until a verified running candidate or the selected release is available.
- In `committing`, the exact snapshot and evidence hash were recorded before changing the restart policy. Confirm the same evidence and rerun `accept`. It can recheck or start that same approved candidate after interruption, then obtains fresh authenticated readiness. Do not enter a new decision if the prior evidence differs.
- Restore any affected isolated proxy routes from the previous checkpoint and validate them. Run `wd rollback --confirmed`. The toolkit disables and stops the candidate, puts the verified previous directory back at the canonical path and restores the pinned previous Compose model before creating and starting Core. An interrupted rollback can resume with the same command. No incompatible directory is mounted by older Core. Confirm login, history, guarded backup and ordinary startup after rollback. Record elapsed time and candidate-era data loss cutoff. In an unresolved state use the isolated recovery path.

```bash
wd status
wd rollback --confirmed
wd status
```

## Independent recovery and post-check

Use exact full IDs, role, original absolute subtree and seal from the separate private receipt. Restore into freshly created private directories. Acquire encrypted materials before disconnecting the restore target if necessary. Use a fresh offline Docker store for the load proof.

```bash
install -d -m 0700 "$wd_image_restore" "$wd_state_restore" "$wd_fresh_config"
restic restore "$wd_image_snapshot:$wd_original_run/image" --target "$wd_image_restore" --verify
restic restore "$wd_state_snapshot:$wd_original_run/checkpoint" --target "$wd_state_restore" --verify
wd verify-bundle "$wd_state_restore" "$wd_role" "$wd_seal"
wd import-image "$wd_image_restore" "$wd_role" "$wd_recovery_image" "$wd_archive_sha256" --confirmed
rsync -aHAXS --numeric-ids -- "$wd_state_restore/config/" "$wd_fresh_config/"
```

Use the approved recovery launch and match the returned, verified local ID to the ARM64 config. The empty-store proof permits a known config/manifest/index representation change. An unrecognized ID stops for review. Restore the previous guarded unit configuration and canonical Compose selection at any later approved production recovery. Verify role, session continuity, recorder and retained history in isolation. A spot check of the accepted backup is `wd verify-recorder "$wd_restored_config" "$wd_relative_recorder" --full`. The canonical transaction journal and guarded unit definitions are part of deployment recovery and should be included in the existing host recovery scope or reconstructed from separately recoverable, verified private receipts.

## Retrieve public OCI evidence

On the clean acquisition host, set `wd_version` and `wd_metadata` for each download and define `wd_tool` as above. The anonymous registry token remains in shell memory.

```bash
install -d -m 0700 "$wd_metadata"
read -r wd_index wd_manifest wd_config < <(
  PYTHONPATH="$(dirname "$wd_tool")" python3 -c \
    'import sys; from artifacts import OCI; print(*OCI[sys.argv[1]])' "$wd_version"
)
wd_public_token=$(curl -fsS --max-time 20 \
  'https://ghcr.io/token?service=ghcr.io&scope=repository:home-assistant/home-assistant:pull' |
  python3 -c 'import json,sys; print(json.load(sys.stdin)["token"])')
wd_fetch() {
  printf 'Authorization: Bearer %s\n' "$wd_public_token" |
    curl -fsSL --max-time 30 --header @- \
      --header 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json' \
      --output "$wd_metadata/$2.json" "https://ghcr.io/v2/home-assistant/home-assistant/$1"
}
wd_fetch "manifests/sha256:$wd_index" index
wd_fetch "manifests/sha256:$wd_manifest" manifest
wd_fetch "blobs/sha256:$wd_config" config
unset wd_public_token
python3 "$wd_tool" verify-oci "$wd_version" "$wd_metadata"
```
