# WD-08C · Update and rollback for installed Home v7

**Proposed for independent review on 2027-01-02. No execution authorized here.**
[Technical evidence and open visual checks](WD-08C-2027-01-02.md)

Use only after approval of the release, merge, and separate production authorization.
The implementation pin is `466722fdf0fcd6529347f2d263f8927f52ab4e42`.
The companion documentation commit changes Markdown only. Confirm the merged
tree still matches that pin for `wall/home-v7/frontend`, `SHA256SUMS`, the
Python helpers under `wall/home-v7` and `tools/wd00`. Stop if it differs.
This is one two-file v7 update with one separately approved resource URL edit.
Skip all v6 discovery, qualification, migration and acceptance commands.

| Installed module in www | Required WD-08B SHA256 | WD-08C SHA256 |
|---|---|---|
| production-v7.js | `db4fa6685c492cc4ca0dd823e254e58a3ff16641c0cc4e3eb793851c6c511563` | `3d14527f95bb94ef558027bda56de66fd123a8e440e177c5c54a8363a49bf319` |
| russell-wall-v7.js | `d27d487d867d8d765448007adf5cc90d5544bfa2d57a47e9d85f35eeb893b833` | `1ddb3544e502eca11aece2c3182d67f0d7a32334e993ea9e0e31c5aff57eb5bb` |

## Before the window

- Use the enrolled WD-00 operator's private root Bash environment with Git,
  Python 3.11+, existing local Docker socket and existing Restic/Rclone access
  to the approved encrypted repository. Use the installed guard drop-in or
  existing `WD00_ROOT`. No new secrets, interpreter dependencies or services.
  Keep HOME private, outside the HA configuration, WD-00 tree, public directories
  and synchronized paths. Keep previous WD-08B recovery records available.
- Verify the last guarded backup succeeded with current v7 files and configuration.
  Use a quiet maintenance window with enough time before 03:00 for verification,
  the resource edit and readback. No other maintenance, restarts, competing edits
  or backup during this sequence. Keep an authenticated admin tab for reversal.
  Pre-authorize the resource handoff separately so the two writes can stay close
  together. No client refresh between files and registration. A version query
  changes cache keys but does not make old file paths immutable.
- Confirm continued rights and the same trusted, direct, non-redirecting
  anonymous HTTPS image policy with the owner. Review the provider limitation
  in the handoff. If approval is absent, the source is unsafe or incompatible,
  or deployment with the image-free fallback is unresolved, stop for the
  specific owner decision. No credentialed fallback or policy override.
- Review the private WD-08B installed records for paths, bindings, trusted
  reference, loaders and resource identity. The helper checks the v7 contract
  and the current encrypted copy. It cannot authenticate a private value that
  already changed identically in both copies. Do not export or publish either.

## One Pi procedure

The last line starts the authorized update, including a real targeted restore
into a new private directory and publication once checks pass. Paste the full
block once. Keep the same shell. After reconnecting, paste only the function
definition and invoke the indicated action separately. Invoke it directly in
Bash, outside any conditional or pipeline. Acquisition uses the public Git
object before reading any protected state. Subsequent calls reuse it locally.

```bash
wd08c_release() (
  set -euo pipefail
  umask 077
  test "$(id -u)" = 0
  rev=466722fdf0fcd6529347f2d263f8927f52ab4e42
  work="$HOME/.wd08c-$rev"
  export GIT_TERMINAL_PROMPT=0 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
  unset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES
  test ! -L "$work"
  if test ! -e "$work"; then mkdir -m 700 "$work"; fi
  test -d "$work"
  test "$(stat -c '%u:%a' "$work")" = 0:700
  test "$(realpath "$work")" = "$work"
  test ! -L "$work/repo"
  if test ! -e "$work/repo"; then git init -q --template= "$work/repo"; fi
  cd "$work/repo"
  test -d .git
  test ! -L .git
  test "$(git rev-parse --show-toplevel)" = "$work/repo"
  if ! git cat-file -e "$rev^{commit}" 2>/dev/null; then
    git -c credential.helper= fetch -q --no-tags --depth=1 https://github.com/taylorrussell-sudo/russell-pi-infrastructure.git "$rev"
    test "$(git rev-parse FETCH_HEAD)" = "$rev"
  fi
  git fsck --strict --no-dangling >/dev/null
  if ! git rev-parse --verify -q HEAD >/dev/null; then
    git checkout -q --detach "$rev"
  fi
  test "$(git rev-parse HEAD)" = "$rev"
  status=$(git status --porcelain --ignored --untracked-files=all)
  test -z "$status"
  cd wall/home-v7
  sha256sum -c --quiet SHA256SUMS
  WD00_ROOT="${WD00_ROOT:-${wd_root:-}}" python3 -ESB correction.py "$rev" "${1:?update or rollback}"
)
wd08c_release update
```

A nonzero status, `BLOCKED`, unexpected output or conflicting readback is a
stop. Keep the protected case intact. Never delete markers, force a checkout,
assume an interrupted pair is complete or bypass a lock. Resolve the cause
privately. Repeating the same authorized command resumes verified work. If
an interruption prevents completion, use the approved rollback below.

### What the command checks and changes

1. [correction.py](correction.py) verifies the clean release, manifest and
   dependent import. It takes the WD-00 journal lock then the shared maintenance
   lock for each call. It verifies installed tooling, active guard, Compose,
   running Core 2026.10.2 ARM64 image, canonical configuration identity and
   successful job receipt. A completed transaction uses its current selection.
   Without a journal the original enrolled selection applies. In-progress
   transactions block. Each call requires the enabled, active 03:00 timer,
   next run and successful inactive oneshot. Nothing starts or disables a job.
2. Require both baseline hashes and mode 0644, six existing ordered panel
   contracts, v2 bindings, original image policy, recognized kiosk fragment,
   59 retained registrations and exactly one versioned v7 module. Unexpected
   counts, edits, links, missing proof, runtime drift or unrelated changes
   block. No route paths, provider addresses or production IDs in this release.
3. [recovery.py](recovery.py) uses the existing [WD-00 selector](../../tools/wd00/snapshots.py)
   for one matching home-assistant snapshot during the successful guarded
   interval. Require exact archive members. Use `restic restore --verify`
   under `/home-assistant/config` into a fresh private destination and compare
   bytes, owner, group, mode and extended attributes of these four files.

   - `.storage/lovelace.wall_integration_test`
   - `.storage/lovelace_resources`
   - `www/production-v7.js`
   - `www/russell-wall-v7.js`

   The protected `case/before.json` records snapshot ID, receipt digest, member
   digests, runtime identity and restored directory. Those restored originals
   and metadata are the rollback inputs. Keep them independently reachable.
   With ambiguous discovery, resolve the exact full ID privately using WD-00
   evidence. An existing `WD08_SNAPSHOT` selection must be valid for that
   interval only. Clear it for the later job. Receipt overrides are refused.
4. Publish only changed public modules, dependency first, using same-directory
   atomic replacement and original metadata. Recheck the pair, dashboard and
   registrations around each write. No writes to HA storage, application code,
   settings, backup programs or timer. Locks end when each command returns.
   Keep the editing window exclusive between invocations.

## One HA-MCP edit, separately authorized

At `FILES VERIFIED` ChatGPT can perform this action directly after explicit
approval. Use `ha_config_list_dashboard_resources` with pagination, excluding
content. Privately verify storage mode, the same single module and exact old
URL. No edit on ambiguity. Use `ha_config_set_dashboard_resource` on that
**existing resource_id**, keeping type `module`, changing only the URL.
Never add a second registration, supply inline content, edit dashboard YAML,
or register the dependency. Read back the same ID, count, type, URL and
untouched entries via the list tool. Keep IDs and raw responses private.

| Direction | Existing URL | Set URL | Imported module version |
|---|---|---|---|
| Update | `/local/production-v7.js?v=db4fa6685c49` | `/local/production-v7.js?v=3d14527f95bb` | `1ddb3544e502` |
| Rollback | `/local/production-v7.js?v=3d14527f95bb` | `/local/production-v7.js?v=db4fa6685c49` | `d27d487d867d` |

If already at the requested target, verify only. Wait for HA persistence.
Run `wd08c_release update` again. Require `PASS installed readback` and
`case/installed.json`. This checks on-disk resources allowing only the URL
difference, unchanged dashboard, module hashes and metadata. A repeated
`FILES VERIFIED` means storage has yet to match. Reconcile the API and disk
before proceeding. Never issue a blind second edit.

Reload the frontend normally on each client after readback. Verify the entry
and imported version above, one registration, all six routes, authenticated
loaders and no duplicate dock. Preserve preferences and sessions. No HA
restart, Pi reboot or cache purge is specified.

## Technical recovery closeout

Allow **one** normal guarded encrypted job starting after installed readback,
preferably the next scheduled 03:00 run. If separately authorized and urgent,
use the established WD-00 `run-backup` once instead. Do not trigger a second
run when a qualifying job exists. Keep the timer and retention intact.
After success run `wd08c_release update` again. Require `PASS installed
readback, encrypted recovery and timer`. The helper verifies a distinct
later snapshot and repeats the clean four-member comparison, readback and
receipt checks. `case/installed-recovery.json` binds this proof to the
technical marker. Repeated successful checks reuse that evidence.

Keep private records and restored files protected with the existing recovery
record, including independent encrypted off-host preservation. No private
files belong in Git, chat or www. Remote image bytes and browser preferences
remain outside this backup. Retain prior matched Core recovery evidence.
This targeted check does not certify a full rebuild or isolated boot.

Report file publication, HA readback, recovery verification and physical
acceptance independently. A pending physical review never blocks the
technical backup or requires an acceptance declaration.

## Exact rollback to WD-08B v7

1. Obtain rollback authority. Use the same protected checkout, shell function
   and case. Maintain the same quiet window. Run `wd08c_release rollback`.
   This latches rollback, checks drift and restores just the changed members
   of the module pair from the protected verified originals with their metadata.
   Partial publication is supported. A missing proof, unknown digest or
   unrelated drift requires independent recovery review. Never restore over
   live storage or downgrade Core.
2. If prompted, use the separately approved **Rollback** row above on the
   same module ID. If the old registration remains, leave it alone. Verify
   HA-MCP readback. After persistence run `wd08c_release rollback` again.
   Require `PASS reverted readback` and `case/reverted.json`. Confirm both
   original hashes, dependency version, private dashboard, original resource
   data, navigation, themes and sessions after normal reload.
3. After one successful guarded job starting after reverted readback, run
   `wd08c_release rollback` again. Require `PASS reverted readback, encrypted
   recovery and timer` and `case/reverted-recovery.json`. Preserve the
   evidence privately. The same case cannot roll forward after rollback.
   Report physical checks separately.
