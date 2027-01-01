# WW-12B.2c · five exact destinations for the r05 Chromium guest

[PR #13](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/pull/13) · [Dated handoff and tests](HANDOFF-2027-01-01.md) · [Offline utility](r05.py)

The wall should open the selected GIF as an ordinary top-level destination in its existing guest window. Chromium plays the animation. Closing that guest should uncover the same Mountain dashboard. This change has **no installed helper, player, new permission, dependency or service**. The dedicated player was withdrawn at `f00c82b`. Do not install earlier development commits.

## Proposed authorization delta

Insert the following five complete strings once each into the three existing authorization collections **only if all three gates match**. Keep every old entry and every other byte. No domain, directory, extension or prefix grant. Exclude Highway 6. No alternate spelling, port (including explicit 443), user information, query or fragment.

| Camera | HTTPS literal |
|---|---|
| Lodge | `https://webcams.skiwhitewater.com/webcams/time-lapse/lodge.gif` |
| Summit | `https://webcams.skiwhitewater.com/webcams/time-lapse/summit.gif` |
| Raven | `https://webcams.skiwhitewater.com/webcams/time-lapse/raven.gif` |
| Glory | `https://webcams.skiwhitewater.com/webcams/time-lapse/glory.gif` |
| Snow Plot | `https://webcams.skiwhitewater.com/webcams/time-lapse/weatherstick.gif` |

The owner’s WW-12B.2b check passed all six original fingerprints. The wall’s native iframe uses a different route from the phone’s confirmation flow. Three installed components contain all five stills and no explicit GIFs. This makes a destination denial likely. Line numbers and absent literals alone cannot identify the first rejection or exclude generated rules.

| File identified by verified role | Owner observations in pristine r05 | What the stager requires |
|---|---|---|
| Worker | 22 lines, Set at 1, authorization at 8–13, native send at 17 | Unique literal Set used by exact membership, denial and the same URL forwarded to the native message |
| First pinned content script | 35 lines, Set at 4, authorization at 16–28, trusted check at 28 | Raw href attribute, trusted-event denial, exact Set membership controlling the message and unchanged URL field |
| Registered Python executable | 158 lines, camera entries at 13, membership at 58–59, decision at 118 | Literal collection, positive membership in a predicate, negative decision on the original message URL and later use of that binding |
| Second pinned content script | 41 lines, no camera literals | Verify, never stage |
| Launcher and manifest | Verified launcher and keyed MV3 0.5.0 extension | Verify, never stage |

The first and second content roles follow the approved hashes, independent of manifest order. Leave the extension version, key, native registration, caller and frame checks, launcher, guest arguments, storage, Close control, authentication, HA, Mountain, mobile and backups untouched. No custom retrieval or media retention.

## One private staging run

The only outstanding input is the result of this run against the approved originals. **No installation or browser restart.** Use a trusted local, non-root account with permission to read the six original files. Use a fresh, user-owned mode 0700 scratch directory outside Git, browser profiles, installed directories and synced folders. Place the supplied private `ww12b-r05-2c.py` there. Its only difference from the reviewed public script is the six original SHA-256 values in `PINS`. Never repin from the files being checked.

In that directory prepare a private mode 0600 text file `paths.txt` with three lines, in order, each an absolute canonical file path, without quotes or labels.

1. Existing wall launcher.
2. Loaded extension manifest.
3. Executable named by the verified native registration.

Run once from that directory. No prompts, role arguments, network access, browser execution or installed script execution.

```sh
python3 -IBS ww12b-r05-2c.py stage < paths.txt
```

For a build from public source use `r05.py` in the same invocation and append a fourth input line pointing to the independent private JSON receipt. Its keys are `launcher`, `manifest`, `worker`, `content1`, `content2` and `host`, each mapped to the approved lowercase SHA-256. Use only one variant. Keep all input files and staged bytes private.

| Exit | Action |
|---|---|
| 0 | Review the six files under the newly created `ww12b-stage/` privately. Expect `worker`, `content1` and `host` with suffixes `.original` and `.candidate`. Check each diff for one insertion of five comma-separated strings. Retain the status report for review. No activation. |
| 2 | No candidates written. The same JSON report gives the unmatched roles and a bounded structural outline of their decision lines. Only share the reviewed JSON. It replaces strings and numbers with `literal`, anonymizes names as `v1`, `v2`, etc. and preserves selected operation labels. No further general inspection is needed. |
| 1 or interruption | Stop. Check inputs, ownership, modes, fingerprints and scratch privately. Never use partial output, reuse an old stage or override a failed gate. |

The tool rejects links, role drift, unsafe file modes and a host other than mode 0700. It resolves the declared scripts from the verified manifest. JavaScript recognition covers a direct negative guard or a named positive helper feeding a negative guard. It requires a direct `url` message field and the raw anchor attribute. Parsed `.href` can silently erase an explicit port. The Python AST check handles literal sets, tuples and lists, including annotations and standard collection wrappers. It verifies the proposed tree differs by exactly five constants. Mappings with unknown values, transformations, ambiguous consumers and unsupported syntax stop staging. No manual line-number bypass.

These checks cover a narrow set of source forms. They cannot prove the complete behavior of arbitrary code. The actual expressions remain private. A successful stage still needs private review of raw input, all earlier and later checks, guest launch and return. If any gate is unnecessary or already accepts these destinations, stop and narrow the patch. Do not substitute a synthetic file or change any control to get a match.

## Later installation and recovery

These steps require separate approval. Keep the existing denial until review and acceptance gates are met.

1. **Reconcile privately.** Map the staged roles to the active unpacked extension and authorized executable. Check the sole native origin, transport, host target, keyed identity and launcher against the existing record. Stop on managed or signed packaging requiring another update mechanism. Verify each original against its independent pin and compare candidate bytes, syntax and exact destination decisions on an offline disposable replica. Record the original and candidate hashes, owner/group, modes, ACLs and extended attributes privately.
2. **Prove recovery first.** Verify a stable encrypted System checkpoint by exact snapshot and member for the installed extension, manifest, launcher, native registration, executable and return mechanism. Restore the original set to a clean private destination and compare bytes and metadata. Historical r05 evidence and scratch originals alone are insufficient. Missing coverage blocks installation. Preserve existing paired HA recovery, profile and credential exclusions, schedules and retention. There are no new deployed paths. Keep the offline tool, receipt and scratch outside the deployment.
3. **Install only after authorization.** Close the owned guest and stop the dedicated kiosk. Recheck the originals for drift. Replace only the three confirmed files at the original paths using same-filesystem atomic replacement per file, retaining original metadata and host 0700. Verify the complete set before relaunching just the dedicated kiosk once. The next native invocation loads the host. On any partial failure restore all three before restart. No desktop Chromium, OS, HA or Mountain restart.
4. **Accept physically under separate approval.** Test each camera from Overview, Webcams and enlargement. Confirm one trusted tap opens one isolated guest, animation, existing Close, and the same signed-in camera, scroll and dialog on return. Check repeat taps, offline failure and return. Exercise the five JPGs, Calendar weather, Avalanche, ordinary denials, Highway 6 exclusion, fallback, manual exit/relaunch and phone confirmation. Initial URL membership cannot enforce redirects, downloads or later navigation. Existing guest containment remains unverified and unchanged. Stop for owner review on unexpected behavior. No live provider tests were performed here.
5. **Reverse or finalize.** For any failure, stop launches, close the owned guest and stop the dedicated kiosk. Restore the three exact originals with saved metadata from verified rollback material. Recheck all six approved hashes, identity and registration. Relaunch only the dedicated kiosk and verify the old denial, previous links, return and session. For acceptance verify a new stable encrypted checkpoint and targeted clean restore against candidate identities. Exact file restoration, functional recovery and complete system recovery require separate evidence.

[Original research](https://github.com/taylorrussell-sudo/russell-pi-infrastructure/tree/966e746747bcafd9444a3fcba00998a34eca66d3/research/ww-12b-wall-timelapse) · [Existing recovery guidance](../../docs/wd-00/backup-impact.md)
