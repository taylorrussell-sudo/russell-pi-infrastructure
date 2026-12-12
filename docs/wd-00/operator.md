# WD-00 operator runbook

The existing Docker daemon remains Core’s startup owner. WD-00 uses the canonical `homeassistant` container, project, service, Compose file and config bind. No HA launch unit is needed. It wraps only the existing consolidated backup service and uses its stable flock, four categories, online SQLite copy, timeout, timer and alerts. Every command that enrolls, modifies, starts, stops, backs up or deploys requires its own approved scope. The examples use synthetic paths.

## 1. Read-only installed-host qualification

Resolve the existing service, timer, flock, private config and repository environment locally. Keep one root-owned mode-0700 control root on the same filesystem as the canonical config. The preflight does not acquire either write lock, run a backup, write a plan or change Docker/systemd. Restic listing is optional. Selector lookups use the existing private Restic cache and skip only the repository lock, so they do not create lock objects. Encrypted restores use normal repository locking. Operate as the authorized account that can read Docker and the Core mount namespace. [Restic subtree selection](https://restic.readthedocs.io/en/stable/050_restore.html)

```bash
wd_checkout=/srv/example/wd00-checkout
wd_root=/srv/example/wd00-private
wd_unit=example-backup.service
wd_timer=example-backup.timer
wd_shared=/run/lock/example-backup.lock
wd_metadata=/srv/example/public-metadata
wd_source="$wd_checkout/tools/wd00/wd00.py"
"$wd_source" --root "$wd_root" qualify --backup-unit "$wd_unit" --timer "$wd_timer" \
  --shared-lock "$wd_shared" --metadata "$wd_metadata" --snapshots
```

The matrix returns 0 for all PASS, 1 for any FAIL and 2 for BLOCKED checks only. An optional `--token-file` points to an existing owner-only authorized credential for a read-only loopback readiness probe. Stage the public index, ARM64 manifest and image config under `$wd_metadata/oci/<version>/` as `index.json`, `manifest.json` and `config.json`. Verify both versions with `verify-oci` and use the [immutable pins](recovery.md#immutable-artifacts). A snapshot listing proves its archive path layout. Restoration is a separate authorized check.

### Rerun only the encrypted HA archive selector

From the updated workspace, use the same existing private Restic/Rclone environment as the failed check. Set `wd_ha_snapshot_id` locally to the full known HA snapshot ID.

```bash
python3 tools/wd00/wd00.py qualify-snapshot --snapshot "$wd_ha_snapshot_id" \
  --snapshot-op-timeout 180 --snapshot-budget 240
```

Omit `--snapshot` to qualify the newest snapshot tagged `home-assistant`. The command checks only the archive selector, requires no Docker connection, and reports progress and elapsed time. If setting `RESTIC_CACHE_DIR`, use an existing private directory owned by the invoking account. Keep it outside Git and the daily backup scope. A concurrently removed snapshot, failed query or tied newest snapshot fails the check.

The owner gate expects 1000:1000 for the Compose/config root by default. WD-00 preserves Compose mode 0664, ownership and xattrs when the deployment account and root are the only writers, including group membership and ancestor permissions. It rejects an unexpected owner, ACL, extra group writer, link or path. If inspection identifies a wider group, review removing group-write on that specific trusted file or fixing the specific controlling path, retain its original metadata and obtain approval first. Do not change broad permissions.

## 2. Native synthetic ARM64 qualification

Use the [existing Pi 5 procedure](native-arm64.md) with an approved, isolated alternate-boot window or equivalent containment. Use only synthetic accounts, devices, images and data in the rehearsal where applicable. Time exact archive load, directory exchange, scripted backup, restore, the candidate decision and rollback. Test host reboot between exchange, stopped Compose recreation, provisional startup and acceptance. Test one normal Docker restart after acceptance and one ordinary Compose recreation from the final file. The native exercise must establish the observed Docker/containerd ID behavior, a clean offline load, the actual arm64 platform bind and 16 KiB page support.

## 3. Installation and System recovery qualification

Use the verified Git revision and one approved small integration in the existing backup script. In its existing **System** staging step, copy the contents of `$wd_root/system-export/` into the System archive subtree selected for WD-00, preserving metadata. For example, run this in the System stage after its scratch path is allocated and before its existing Restic backup.

```bash
install -d -m 0700 "$existing_system_stage/wd00"
cp -a -- "$wd_root/system-export/." "$existing_system_stage/wd00/"
```

Review the actual archive path. The example uses `/raspberry-pi-system/wd00`. Preserve existing category commands, randomized staging, SQLite backup, alerts, timeout and timer. Pass the changed backup script/hook and related source-selection files as `--backup-input` after reviewing their exact bytes. Enroll before replacing the existing effective backup command so the tool can capture the original argv and systemd definitions. Installation only stages the wrapper, it does not run it or reload systemd.

```bash
install -d -m 0700 "$wd_root"
"$wd_source" --root "$wd_root" enroll --confirmed --source "$wd_checkout" \
  --revision "$wd_reviewed_sha" --metadata "$wd_metadata" --backup-unit "$wd_unit" \
  --timer "$wd_timer" --shared-lock "$wd_shared" \
  --backup-input "$wd_reviewed_backup_script" --system-archive /raspberry-pi-system/wd00
wd() { "$wd_root/program/wd00.py" --root "$wd_root" "$@"; }
install -D -m 0644 "$wd_root/backup.conf" "/etc/systemd/system/$wd_unit.d/wd00.conf"
systemctl daemon-reload
wd run-backup --confirmed
wd verify-system --confirmed
wd qualify --snapshots --token-file "$wd_token_file"
```

Use the existing authorized Restic/Rclone environment for the relevant category when verifying. If System and HA use different repositories, select the existing environment for each. `run-backup` starts the original root oneshot through systemd without holding either lock. The wrapper holds only the WD-00 lock and runs the original argv with its environment, output, failure status and cgroup. The job acquires its existing flock. Maintenance holds the WD-00 lock, then takes the existing flock nonblocking. An ambiguous phase fails without running the consolidated backup. The 03:00 timer and 30-minute timeout remain in the original unit. Other maintenance commands must honor the same site coordination, including the WD-00 journal fence. Direct Docker commands from a privileged operator can bypass it.

`verify-system` restores the small System subtree and verifies byte/metadata identity, installed revision and script hashes. The payload includes the installed modules, site and enrollment receipt, effective backup definitions and staged drop-in, explicit changed backup inputs, journal, exact Compose variants and retained checkpoint receipts. It excludes state trees, archives, caches, public wheelhouses and temporary restore directories. Keep any separately retrieved control payload encrypted. When recovering on a different filesystem, use the verified journal and receipts to select the exact image and state, then validate new paths and mount identities before re-enrollment. Old inode numbers are evidence from the original host.

## 4. Approved Core upgrade

Preload the candidate and rollback references. Docker may report the pinned index as its ID and a different known manifest/config ID on offline import. The archive check still requires the exact verified ARM64 config bytes and ordered layer digests. Review writable-layer paths privately using `wd inventory FULL_ID --storage "$wd_root"` and Docker diff. A non-clean layer needs `--layer reviewed-ephemeral` or `captured` with `--diff` from the reviewed fingerprint. A necessary captured layer needs its offline-qualified recovery reference and private qualified image receipts. Stopped-state fingerprint drift blocks capture. Use the measured window and reserve.

```bash
wd plan example-a-b --to B --candidate-ref "$wd_b_ref" --rollback-ref "$wd_a_ref" \
  --proxy "$wd_previous_proxy_file" --window "$wd_window" --reserve "$wd_reserve" --confirmed
wd prepare "$wd_root/example-a-b/plan.json" --confirmed
wd promote --confirmed
```

The plan resolves the running ID, local reference IDs, Compose model, validated ownership, TaskMate Store and dashboard paths. It generates pending, final and rollback Compose variants privately. Confirm prior proxy evidence and any extra dependencies locally. The candidate is created with restart disabled in the **definition**. WD-00 records acceptance before it publishes the final definition and enables the accepted Docker restart policy. The initial accepted container can retain the checked provisional service hash because its Docker policy is updated. An ordinary Compose recreation picks the pinned final definition for the same canonical data. Rehearse both paths on the Pi.

After the [blocking acceptance checks](acceptance.md), create a small owner-only JSON record with the reported `run`, `role`, `container`, and evidence references for `marketplace`, `recorder`, `dashboard`, `mcp` and `launch`. Use actual authenticated readiness, history and proxy evidence. Start the existing job and let WD-00 identify and restore the HA snapshot automatically.

```bash
wd run-backup --confirmed
wd accept --token-file "$wd_token_file" --migration-file "$wd_report" --confirmed
wd run-backup --confirmed
wd verify-system --confirmed
```

The accepted System proof must include the committed journal before the next release. The HA selector filters by the `home-assistant` tag and guarded job interval before checking archive entries `/home-assistant/config/configuration.yaml`, `/home-assistant/config/home-assistant_v2.db` and `/home-assistant/docker/compose.yaml`. Restic snapshot metadata `paths` can describe randomly named source staging. The restore uses the exact full snapshot ID and `SNAPSHOT:/home-assistant`, which puts `config/` and `docker/` directly under the new private target. Acceptance checks the actual archived Compose bytes, release state, recorder integrity and history progress. If multiple tagged snapshots are in the guarded interval, investigate the private job report and pass the exact full ID to `accept`. For System, use the `raspberry-pi-system` snapshot and `verify-system --snapshot FULL_ID` to resolve an ambiguity. Do not select by a temporary staging pathname or `latest`.

## 5. Approved rollback or interrupted operation

```bash
wd status
wd rollback --confirmed
wd run-backup --confirmed
wd verify-system --confirmed
```

Use `promote` again only for an eligible interrupted phase in the same boot inside the approved reserve. A reboot or failed first boot before acceptance requires rollback. The old instance is stopped and has restart disabled before exchange. A created or running unaccepted candidate has restart disabled, including after an interrupted create. During `committing`, rerun `accept` explicitly with the exact saved evidence. No ordinary job can write a backup receipt for an ambiguous state. For rollback, restore the reviewed prior isolated proxy configuration as necessary. The toolkit rechecks the previous tree and publishes its pinned Compose definition before recreating the previous Core. Validate old session, recorder and guarded backup after restoration.

For independent recovery, restore the exact dedicated state and image snapshots from their private receipt with `restic restore "$state_id:$original_run/checkpoint" --target "$state_restore" --verify` and `restic restore "$image_id:$original_run/image" --target "$image_restore" --verify`. Use `wd verify-bundle "$state_restore" "$role" "$seal"` and `wd import-image "$image_restore" "$role" "$recovery_image" "$archive_sha256" --confirmed` on the isolated empty store. Compare the loaded image and boot the paired state once in isolation. Preserve the verified previous System control package and current safety evidence. Full NVMe reconstruction is outside this gate.

## 6. Separate HA-MCP upgrade

After B is accepted and its System restore verified, repeat the sequence as `wd plan example-b-c --to C --mcp-tree "$wd_pinned_mcp95_tree" … --confirmed` with a pinned 9.5.0 package and qualified dependencies. Set the rollback reference to the accepted B runtime. Exercise the separately reviewed OAuth assets and isolated proxy routes with Funnel off. A failed C returns to B and preserves the independently managed services.

## Repository timing and rollback reserve

The supplied cloud diagnosis found 283 snapshots. The old metadata listing took 51.6 seconds. Full listings on recent snapshots took 56.8–74.4 seconds or hit the 120-second timeout, and the successful recent listings lacked the required HA paths. A single old metadata pass plus one full listing therefore took about 108–126 seconds when the listing completed, or about 172 seconds at the timeout. Multiple full listings could take substantially longer. Those observations do not measure the new targeted lookup or an encrypted restore.

The default budgets for discovery are 180 seconds per Restic call and 240 seconds total. `qualify-snapshot`, `accept` and `verify-system` accept `--snapshot-op-timeout` and `--snapshot-budget`. The latter two also accept `--restore-timeout`, defaulting to 1800 seconds. Acceptance is still capped by its earlier maintenance decision deadline. A limit is a ceiling and does not establish that any step fits.

Before authorizing a cutover, measure the corrected selector with the exact ID and the automatic category path using the real backend and the intended cache. Record cold and reused-cache results. Under the approved rehearsal scope, record sealed checkpoint transfer and restore verification, candidate startup and blocking checks, the **full four-category job**, then discovery, encrypted HA restore and recorder integrity checks. The backup and restore operations report elapsed time. Measure System restore separately after the decision. Include enough headroom for observed cloud variance and the independently rehearsed rollback. With a 30-minute window and a 10-minute rollback reserve, all blocking work must fit within 20 minutes. The existing job’s 30-minute service timeout alone is longer than that decision window. Successful selector qualification cannot establish cutover viability. If the measured work does not fit, keep the gates and review the window before authorizing maintenance.
