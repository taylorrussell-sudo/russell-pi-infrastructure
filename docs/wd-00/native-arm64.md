# Native ARM64 qualification on the existing Pi 5

This procedure is pending a separately authorized local window. The toolkit review does not authorize production access. A spare Pi is optional. Use the existing 4 GB Pi 5, console and an isolated test environment. Keep the production NVMe installed if useful and leave it unmounted during alternate boot. Use synthetic credentials and providers throughout. Never connect the test system to a live device network or activate Funnel.

## Short network-none capability check

A separately authorized, low-load window can check the native runtime while normal services are up. Use only a newly created synthetic directory, a pre-staged digest-verified image, a named transient container and `--network none`. Never mount recovered state, attach host devices, use host networking or publish ports during a co-resident check. Check 512 MiB available host reserve after warmup, ensure no backup or other heavy job is running, watch swap growth and PSI and stop the test on memory pressure, OOM or sustained I/O contention. Skip to the offline window if headroom is inadequate. No package download from the test container.

```bash
uname -m
getconf PAGESIZE
docker version --format '{{.Server.Version}}'
docker compose version
stat -fc %T /sys/fs/cgroup
awk '/MemAvailable|SwapFree|SwapTotal/ { print }' /proc/meminfo
cat /proc/pressure/memory /proc/pressure/io
wd_image=sha256:ed6d4eeea3c146fba1bbd7fc9659b0ff9f03ac63f2ecc934aac9d231fc20a5e7
docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$wd_image"
timeout --kill-after=5s 60s docker run --rm --name wd00-native-smoke \
  --pull never --platform linux/arm64 --network none \
  --memory 1536m --memory-swap 2048m --cpus 2 --pids-limit 512 \
  --cap-drop ALL --security-opt no-new-privileges --entrypoint python3 "$wd_image" \
  -c 'import os,platform,sqlite3; assert platform.machine()=="aarch64"; assert os.sysconf("SC_PAGE_SIZE")==16384; print(sqlite3.sqlite_version)'
```

If timeout leaves a running `wd00-native-smoke`, stop that named lab container from the console. Record import results and elapsed time. This check exercises the native base image only. An ARM64 4 KiB host or emulation cannot qualify native wheel behavior on the target.

## Offline maintenance window

1. Pre-stage public artifacts, wheelhouse, code and synthetic data on approved encrypted media. Record and follow the existing independent services’ interruption/restore requirements. Under separate authorization, boot the same Pi from a temporary USB lab OS with the matching native kernel, Docker and Compose. Use a fresh Docker image store. Leave the production NVMe unmounted and ensure the lab does not activate its swap or services. If alternate boot is unavailable, use an approved full maintenance isolation plan with production services stopped, a separately scoped lab container/storage area and independent verification of network and filesystem isolation before running. Defer if neither isolation option can be proven.
2. Start at a local console, disable Wi-Fi/Bluetooth and disconnect production uplinks. If needed, attach only a disconnected switch for the synthetic peers and test browser. No overlay, internet routes (including IPv6), forwarded DNS, production USB radios, Docker socket inside containers or browser sync. Verify interface, route, socket and firewall state with the commands below. Test deny cases with reserved synthetic addresses and listeners, covering IPv4/IPv6, DNS, routing, multicast and Docker gateway/host peer access. Verify deny counters and approved lab positive peers. Repeat after reboot and before host-network parity. Browser containment is required independently of server containment.
3. Verify the archive and import exact A on the fresh image store using the [recovery commands](operator.md#5-approved-rollback-or-interrupted-operation). If Restic/Rclone transfer requires connectivity, acquire encrypted artifacts or perform the verified restore on a separate authorized host and transfer the sealed results on encrypted media. Keep the Pi offline before attaching any restored state. For the synthetic transaction’s Restic step, an ephemeral encrypted fixture repository on the lab volume is sufficient. A representative separately authorized read-only restore from the existing Rclone-backed repo is still needed to prove real repository/key availability.
4. Create a sacrificial synthetic A using the verified image. For the native transaction, seed the ordinary Home Assistant UI onboarding and recorder with synthetic input, then add pinned HACS metadata/code and HA-MCP 9.2.0, TaskMate and representative dashboard resources under containment. For custom integrations pre-stage the reviewed Python wheelhouse and constraints. Exercise imports including native wheel paths. HA's runtime pip acquisition must be offline (preinstall from pinned hashes in a separately qualified derivative if needed). Record DB size, expected state/IDs, resources and synthetic history before upgrading. The tiny unittest fixture checks toolkit mechanics and has no runnable HA configuration.
5. Run A and B sequentially using matching Docker limits and the [operator sequence](operator.md). Use network-none for initial checks, then run the canonical transaction on the physically disconnected Pi with matching lab-only host networking, a loopback API and synthetic peers. Keep only allowed local listeners, reviewed no-privilege settings and local console recovery. Stand up lab-only peers on the disconnected segment for UI and Music Assistant 2.10.7 protocol checks. Check HA log categories, readiness and actual recorded events, history, schemas and both post-migration and interrupted first boot. Rehearse recovery from the pinned archive and fast rollback with all writers stopped. Complete the six dashboard views, kiosk and External Viewer r05 acceptance, retaining the existing remote Calendar limitation.
6. After accepted B, exercise the independent B → C transaction with synthetic OAuth, minimum Core compatibility, 9.5.0 asset/route traces through the isolated proxy, security controls and reverse switch to B. Keep real providers disconnected. Time the agreed cold reboot in the lab, confirm containment and start order, and record separate results for synthetic, native and later production. Return the Pi to its original boot medium and services only under the authorized window and the existing operating procedure.

```bash
ip -brief address
ip -4 route show
ip -6 route show
ss -lntup
sudo nft list ruleset
cat /proc/pressure/memory /proc/pressure/io
df -hT
df -i
```

## Canonical continuity rehearsal

Use one synthetic Compose file and project on the lab filesystem. Define the Core service with an immutable preloaded image, the same canonical config directory for A and B, `restart: unless-stopped`, and the same lab limits (`mem_limit: 1536m`, `memswap_limit: 2048m`, `cpus: 2`, `pids_limit: 512`). Confirm enforcement with Docker and cgroup metrics. Use the approved offline profile for this host-network trial. Use Docker-managed restart and a lab-only copy of the consolidated systemd backup job and timer under the [operator contract](operator.md#3-installation-and-system-recovery-qualification). Use synthetic randomized staging and all four category names. Use the disposable lab Restic fixture repository. The scheduling and startup design must pass through the actual systemd/Compose path on this host.

1. On Docker 29.9.3/Compose 5.7.1, record unfiltered and ARM64-filtered inspect outputs, including local ID, optional running manifest descriptor and ordered diff IDs. Exercise both a known index ID and the config-ID representation if the available stores expose them. Prove platform-filtered save/load and identify the actual restored ID in the empty offline store. Inspect the tar config digest and archive tag handling. Keep separate records for any store representation that cannot be exercised natively.
2. Time the guarded pre-window archive, stopped delta, canonical exchange, Compose recreation, real auth probe and guarded backup restore. Verify bind inode and model hash, test ordinary Docker restart, Compose recreation and cold reboot on the disconnected Pi, then confirm the timer backs up the selected release. Compare the restore to the expected recorder watermark and migrated role.
3. Interrupt after the directory exchange, after Compose publication and after acceptance intent while restart policy is switching. Verify the scheduled wrapper fails closed in ambiguous phases and an unaccepted candidate stays stopped across daemon/host restart. Prove the shared flock is acquired once by the backup job, and exercise exact HA and bounded System subtree restores from randomized staging. Re-read status and select resume or rollback. Confirm the previous canonical tree, pinned Compose definition, normal unit start and backup restore after rollback.
4. Repeat the separate B → C rollback and proxy/asset trial as scoped. Record effective UID/context, alias/tag behavior, timing reserves, clock evidence and checked dependencies. A representative separately authorized read-only restore from the existing Rclone-backed repository remains necessary before production.

Require one end-to-end offline A restore and a direct B plus rollback trial before considering any product change. Reuse verified evidence for unchanged scopes. Full NVMe reconstruction remains separate.
