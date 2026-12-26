# WD-07 operator runbook

This procedure requires separate owner approval for local qualification, publication on the host, the guarded backup, targeted restores and any rollback execution. Perform it locally using the approved infrastructure checkout. Keep the complete case, provider identifiers, inventory, logs, diffs, hashes of private inputs, credentials, and snapshot receipts off GitHub. Use an owner-only workspace outside every backup source, synchronized folder and Git checkout. The runbook uses synthetic examples.

The first release covers only derived thumbnails. All Spotify files remain in scope, including newly created audio-cache files. The Soloist integrations supply distinct data and cache roots, and Spotify documents what the roots are for. These sources provide no versioned filename or object-format contract that distinguishes individual playback objects from unknown files. Music Assistant also refreshes the Soloist binary independently of the server image. Any future audio change requires a documented file-level discriminator tied to the actual backend build and verified against the installed layout, with drift and unclassified files remaining covered. [Spotify Soloist storage options](https://developer.spotify.com/personal/documentation/soloist/reference/command-line#storage-options) · [Music Assistant 2.10.7 Soloist integration and refresh](https://github.com/music-assistant/server/blob/2.10.7/music_assistant/providers/spotify_connect/soloist/README.md)

## 1. Establish the baseline

1. Record the approved WD-07 Git revision and installed WD-00 revision. Use the WD-00 [operator runbook](../wd-00/operator.md#3-installation-and-system-recovery-qualification) to resolve the active root backup oneshot, 03:00 timer, WD-00 wrapper, original argv, stable shared lock and encrypted Restic/Rclone environments. Check that the job is idle and reserve a window outside the scheduled run. Coordinate with every operator, including anyone who can bypass the locks. Defer while a WD-00 transaction is active or planned. This procedure supports enrollment before any journal, or a journal in `accepted` or `rolled_back`. Save other pending plans for later regeneration under the new site record.
2. Identify the actual Bash script that executes the four categories. Read it privately and trace its Music Assistant staging, database consistency behavior, cleanup and failure routing. Require a completed, private scratch tree for Music Assistant, with no bind aliases to live data, nested mounts, external writers or later modifications between selection and Restic's scan. Confirm the source and archived layout match the existing job. The source may be its canonical absolute path (or a canonical absolute ancestor in the same private stage). The supported relative form is the single `music-assistant` category operand from the canonical private staging working directory. The canonical category directory must be the exact selector stage or its direct parent when the selector stage is its `data` child. Verify both directories are within the same private scratch root, that neither path is an alias, and that the Restic operand resolves to the verified category directory. Keep the existing working directory and source operand. Refuse other relative forms or a source that resolves elsewhere. Require that the script is a WD-00 recovery input. Stop for a different layout, unenrolled script, incompatible installer, or uncertainty about source selection. Use the existing WD-00 installation process separately for any prerequisite enrollment.
3. Use the existing encrypted snapshots and private receipts to establish last-known-good targeted Music Assistant and System recovery. Use the procedure in §5 with the pre-change snapshot IDs and the current WD-00 proof. If a current proof is missing, qualify System using the existing guarded process in an authorized window. Preserve the previous verified encrypted System and Music Assistant snapshot IDs and exact recovery receipts before refreshing any mutable WD-00 proof or backup receipt. Keep a protected copy independently reachable off-host, separate from the recovery destination.

## 2. Qualify on the host with read-only checks

Use the owner-approved local endpoint and existing baseline restore from §1. Keep the installed job idle under the existing maintenance coordination. Limit live checks to image, version and stage mapping. Perform path inspection and selection against the isolated restore. This qualification starts no service, triggers no playback, performs no runtime capture and uses no live cache writes or repository backups.

1. Obtain the running container's immutable `.Image` using the known local Docker socket and container. Confirm it is running and the image is the qualified Music Assistant Server 2.10.7 build using local image metadata and the verified release identity. Trace the actual bind and effective cache directory using the existing local install configuration. Require the archive mapping `.cache/thumbnails` under the Music Assistant stage root and stop on version or layout mismatch.
2. Confirm the installed renderer writes direct children of `.cache/thumbnails` named `<64 lowercase hex>_<decimal size>_v2[_flat].jpg` or `.png`. Check filenames against the versioned writer and verify format signatures on representative restored generated files. The helper selects only regular single-link files with that pattern and signature. Keep source-image cache entries, old or unknown formats, nested entries, and links. [Music Assistant 2.10.7 thumbnail writer](https://github.com/music-assistant/server/blob/2.10.7/music_assistant/helpers/images.py)
3. Inventory recovery-critical paths in the restored archive. Include settings, library and cache databases, queue persistence, applicable database sidecars, all Spotify credentials and pairing state, and all Soloist login data including `dbrts`. Spotify backends can store persistent state under a cache root. Check that all Spotify paths remain outside the selected paths. An already missing recovery-critical file blocks deployment. [Spotify librespot credentials](https://github.com/music-assistant/server/blob/2.10.7/music_assistant/providers/spotify/backends/librespot.py) · [Spotify Connect go-librespot config and pairing](https://github.com/music-assistant/server/blob/2.10.7/music_assistant/providers/spotify_connect/go_librespot/backend.py)

Create a root-owned mode-0600 policy outside Git. Use the verified installed image ID and the exact durable files expected to exist in every normal stage. Include variable state in the recovery inventory even if it is unsuitable as a required file. This policy example uses synthetic paths. An earlier policy containing `soloist_audio` must be replaced and the candidate reviewed again before approval. The corrected helper refuses the earlier schema.

```json
{
  "image": "sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "required_files": ["settings.json", "library.db", ".cache/cache.db",
                     "queues.json", "spotify/example/soloist-data/dbrts"]
}
```

Run the selector from the approved checkout with the existing baseline restore placed inside a private mode-0700 scratch directory. Use the same relative stage layout as the job. Run this only in a private terminal, since it outputs exact selected paths. A nonzero exit blocks qualification.

```bash
wd07_image=$(timeout 10s docker --host "unix://$wd07_socket" container inspect \
  --format '{{if .State.Running}}{{.Image}}{{end}}' -- "$wd07_music_container") &&
  test -n "$wd07_image" &&
  /usr/bin/python3 tools/wd07/cache_excludes.py --policy "$wd07_policy" --image "$wd07_image" \
    --stage "$wd07_music_restore" --scratch "$wd07_restore_scratch" --live "$wd07_music_live"
```

Check that every selected path is a confirmed generated thumbnail and keep the list and counts private. Separately exercise the installed Restic version in a synthetic local encrypted repository with the same source arguments, working directory and archive layout, using the actual selector output. Verify that newly created thumbnails are omitted and newly created Spotify audio, unclassified files and recovery-critical files restore. Time selection and backup scanning with representative file counts. Require the complete four-category job to fit its existing timeout. Budget recovery verification and rollback separately. Run the final fingerprint-bound `wd07 check` in §4 before seeking approval to publish.

## 3. Prepare and fingerprint the private candidate

Copy the approved helper to its final root-owned path and protect it and the reviewed policy with mode 0600. Keep both available at those paths for System recovery. Use a root-owned mode-0700 rollback case outside the WD-00 root with `before.sh`, `after.sh` and `review.json` as root-owned mode-0600 regular files. Take `before.sh` byte-for-byte from the already enrolled script and make the smallest edit in `after.sh`. Review a private exact diff against the enrolled baseline before recording the fingerprints.

In the existing Music Assistant stage only, after successful staging and before its existing Restic invocation, generate a fresh owner-only pattern file **outside the selected source**, in the existing private scratch area and cleanup scope. Obtain the active Music Assistant image ID from the correct local container via the existing local Docker endpoint and a bounded command. Call the helper as follows using the actual privately resolved variables.

```bash
/usr/bin/python3 "$wd07_helper" --policy "$wd07_policy" --image "$wd07_image" \
  --stage "$wd07_music_stage" --scratch "$wd07_music_scratch" --live "$wd07_music_live" \
  >"$wd07_private_pattern_file"
```

Check the command status explicitly before calling Restic. Route inspection, creation, selection or Restic failure through the installed job's existing cleanup, error status and alert path. Use `--exclude-file "$wd07_private_pattern_file"` on the existing Music Assistant backup invocation only. Before running the selector for a relative source, verify that the backup working directory and operand resolve to the canonical category directory and that the selector stage is that exact directory or its direct canonical `data` child. Keep the pattern file outside the entire backed-up category. A successful empty file omits zero entries. Keep path generation out of process substitution and pipelines that lose failure status. Do not log private paths or patterns. The helper requires canonical, glob-free stage paths, an existing private scratch ancestor and disjoint live data. Preserve archive paths and the original data preparation and database consistency steps. Preserve the existing Home Assistant, Russell Calendar and System commands, temporary staging, System export, service, schedule, stable lock, timeout and alerts. If the candidate cannot meet these conditions, stop.

Create the local `review.json` from the independently reviewed inputs. The following can be run from the approved checkout inside the private maintenance window. Populate the variables locally using the inspected installation. `wd07_case` contains the two script copies, `wd07_root` is the WD-00 control root, and the remaining values are the canonical script, helper, policy and local Docker socket. Have the owner check all fingerprints and placeholders before approving `apply`.

```bash
umask 077
python3 - "$wd07_root" "$wd07_case" "$wd07_script" "$wd07_helper" "$wd07_policy" "$wd07_socket" <<'PY'
import json
from pathlib import Path
import sys
sys.path.insert(0, "tools/wd07")
from integrate import Host, digest, hash_file, journal_fingerprint, json_file, script_metadata, verify_program

root, case, script, helper, policy = map(Path, sys.argv[1:6])
socket = sys.argv[6]
host = Host(socket)
site_file = root / "site.json"
site = json_file(site_file)
journal = root / "transaction.json"
flock = Path(site["shared_lock"]).stat()
record = {
    "script": str(script), "helper": str(helper), "policy": str(policy), "docker_socket": socket,
    "before_sha256": hash_file(case / "before.sh"), "after_sha256": hash_file(case / "after.sh"),
    "script_metadata_sha256": script_metadata(script)[3],
    "helper_sha256": hash_file(helper), "policy_sha256": hash_file(policy),
    "site_sha256": hash_file(site_file),
    "journal_sha256": journal_fingerprint(json_file(journal)) if journal.exists() else None,
    "wd00_revision": verify_program(root / "program")["revision"],
    "unit_sha256": digest(host.run("systemctl", "cat", site["backup_unit"], timeout=15)),
    "timer_sha256": digest(host.run("systemctl", "cat", site["backup_timer"], timeout=15)),
    "shared_lock_identity": [flock.st_dev, flock.st_ino],
}
with (case / "review.json").open("x") as stream:
    json.dump(record, stream, sort_keys=True)
PY
```

Check that the updated bounded System export, including the larger script, helper and policy, still fits WD-00's 2 MiB source limit. Use the previous verified export's allowlisted byte count and the candidate size delta. Leave working files, the case and volume data outside the export. Keep the original snapshot and receipts separately, as in §1.

## 4. Publish under the existing guard

Use an approved root shell in the reviewed checkout. Recheck the window, confirm the effective service is idle, and run the private check. It verifies the enrolled WD-00 program revision, exact input and existing site fingerprints, any journal, active systemd guard and timer, original System proof, and Bash syntax of the candidate. Retain the two original lock files and their inodes.

```bash
wd07() { python3 tools/wd07/integrate.py "$1" --root "$wd07_root" --case "$wd07_case" "${@:2}"; }
wd07 check
```

After separate owner approval, run `wd07 apply --confirmed`. It repeats the check under WD-00's nonblocking lock order and atomically replaces individual files with fsynced writes. The only WD-00 record changes are the existing script hash, the two added input hashes and recovery-input paths in `site.json` and the matching deployment record in a terminal journal, when present. The journal fingerprint covers everything except its rolling backup receipt, whose current contents are copied through. This distinction preserves fresh backup evidence. WD-00 still validates all input bytes, compares site and journal records, checks the canonical deployment, and exports the enrolled recovery inputs. The original unit definitions, enrollment, release selections, historical receipts and installed WD-00 program stay in place. There is no daemon reload or new timer. Handle a nonzero result as described in §6.

## 5. Verify encrypted targeted recovery

1. When authorized, run `wd run-backup --confirmed` from the enrolled WD-00 tool, using the [existing entry point](../wd-00/operator.md#3-installation-and-system-recovery-qualification). It starts the existing service after WD-07 releases the locks. Check the service result, timing, all four category successes and alerts. Preserve the job receipt and record its actual interval. Verify the next normal 03:00 scheduled run too. Stop for any timeout, skipped category, missing receipt, stage failure, integrity mismatch or authentication regression.
2. Resolve the exact full Music Assistant and System snapshot IDs from the guarded job interval and their category tags in the corresponding existing encrypted repositories. Correlate by job evidence when ambiguous. Resolve the real subtree from archive entries, since source paths may use random stage names. Use the current authorized Restic/Rclone environment for each category. Keep restored data and all evidence in clean private destinations outside live paths and backup scope.
3. Restore the Music Assistant subtree using normal repository locking and the full ID. Check restored settings, library, queue state, cache DB, all credentials, pairing state, both Soloist data trees and `dbrts` where applicable. Validate database integrity and relevant rows on copies in isolated scratch, with the coherent sidecars from the same snapshot. Compare expected protected files with the preflight inventory and ensure the only omissions are confirmed derived thumbnails. With separate authorization, boot the restored state with the matching installed software in isolation under the repository's recovery rules. Validate library, settings, queues and recovery-relevant provider state with synthetic peers. Any test requiring real Spotify contact or pairing must have its own approved scope. Check ordinary Music Assistant and Spotify Connect session continuity through the approved production validation without clearing caches or re-pairing.
4. Run the WD-00 targeted System proof with the exact System ID. It restores and seals the bounded subtree, including the current script, helper, policy, site, journal and existing receipts. Check success and keep a private copy of the fresh proof and the earlier recovery pair. A fresh proof against the updated site is required before a subsequent WD-00 transaction.

```bash
restic restore "$wd07_music_id:$wd07_music_archive" --target "$wd07_music_restore" --verify
wd verify-system --snapshot "$wd07_system_id" --confirmed
```

Compare Music Assistant logical restore size, packed bytes actually added where the existing private job reports them, and run durations. Reduced logical snapshot size does not predict a corresponding Drive quota change because existing snapshots continue to reference stored data. Evaluate growth only from subsequent runs. Repeat private qualification before changing the policy, installed image or cache layout.

## 6. Roll back or recover an interrupted publication

On failure, fence further maintenance and keep the private case. The installer attempts to restore the originals if it detects a publication failure. If a process or host interruption leaves a mixed state, WD-00 refuses a script/hash or site/journal mismatch. For a verified original, new, or mixed state from this exact change, run the approved `wd07 rollback --confirmed` in the same coordinated maintenance window. It checks both locks and the private review. It restores the original script bytes, file metadata, and both integrity records without rewinding rolling backup receipts or release state. The extra helper and policy files can remain inert outside ordinary backup sources. A different script, WD-00 transaction or later enrollment is grounds to stop and use the verified previous encrypted System control package with the WD-00 operator procedure. Never regenerate hashes from an unexplained current state or bypass the guard to resume scheduling.

After rollback, run the existing guarded backup and repeat both targeted restores, including fresh System proof for the original site fingerprint. The rolled-back job resumes copying all cache content previously covered. Cache bytes omitted from optimized snapshots remain absent from those snapshots. Pre-change snapshots remain available for independent recovery.
