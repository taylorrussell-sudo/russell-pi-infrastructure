# One proposed read-only inspection for ChatGPT review

**Proposal only. Do not run under WW-12B.** No Pi access, command execution or policy change has been approved. The immediate question is which installed component owns the rejection and whether it can prevent disallowed requests **before** the guest connects.

## Minimum scope

Prefer a verified copy of the installed r05 release or private installation receipt if it answers these questions. Otherwise, after separate owner approval, use the wall account at a private local terminal. Identify the actual loaded extension ID and release from the owner's installed inventory, including whether it is packed or unpacked. Identify the active manifest files and declared scripts, registered native host target, rule file and guest launcher from the same inventory. Compare to the saved kiosk mapping locally. Keep paths and IDs private. Do not guess from the old Mountain tab experiment.

The single command below prompts locally with echo suppressed. Enter canonical absolute paths of **only** these reviewed regular files. Supply the actual host executable path separately so a manifest cannot cause an arbitrary file read. Include the worker/background, content scripts and any separate policy or launch helper that participate in this path, one file per prompt. Blank ends an optional group. Skip nonexistent groups. Do not include login profiles, Preferences, cookies, environment files, HA stores, user data, logs or general system inventories. If the release location or identity is unknown, stop for private reconciliation with the owner. No scanning, privilege escalation or running installed code. Do not run over untrusted mounts or symlinked paths.

```sh
python3 -I -B -S - <<'PY'
import getpass, json, os, re, stat, warnings
warnings.simplefilter("error", getpass.GetPassWarning)
limit = 1024 * 1024
def ask(label):
    return getpass.getpass(label + " (private): ")
def read(path, role):
    if (not path.startswith("/") or path.startswith("//") or
        os.path.realpath(path) != path or path.split("/")[1] in ("dev","proc","sys","run")):
        raise ValueError()
    entry = os.lstat(path)
    if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or entry.st_size > limit:
        raise ValueError()
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as f:
        meta = os.fstat(fd)
        if not os.path.samestat(meta, entry) or not stat.S_ISREG(meta.st_mode):
            raise ValueError()
        data = f.read(limit+1)
        if len(data) > limit or len(data) != meta.st_size:
            raise ValueError()
    print(role, "group_or_other_writable", bool(meta.st_mode & 0o022),
          "executable_bit", bool(meta.st_mode & 0o111))
    return data
def hints(role, data):
    if b"\0" in data:
        print(role, "binary_or_encoded_review_locally")
        return
    text = data.decode("utf-8").lower()
    terms = {"notice":"not approved","gesture":"istrusted","anchor":"data-lapse",
             "dialog":"external-link-address","native_send":"sendnativemessage",
             "native_port":"connectnative","guest":"--guest","redirect":"redirect",
             "still":"current.jpg","gif_directory":"/webcams/time-lapse/",
             "camera_host":"webcams.skiwhitewater.com","loopback_parent":"127.0.0.1:8123"}
    print(role, "literal_hints", [k for k,v in terms.items() if v in text])
    print(role, "literal_https_gifs_in_order", [
        "https://webcams.skiwhitewater.com/webcams/time-lapse/" + k + ".gif" in text
        for k in ("lodge","summit","raven","glory","weatherstick")])
try:
    extid = ask("Active viewer extension ID")
    if not re.fullmatch("[a-p]{32}", extid):
        raise ValueError()
    ext = json.loads(read(ask("Active extension manifest"), "extension"))
    host = json.loads(read(ask("Registered native manifest"), "registration"))
    scripts = ext.get("content_scripts", [])
    matches = [v for item in scripts for v in item.get("matches", [])]
    print("MV3", ext.get("manifest_version")==3,
          "native_permission", "nativeMessaging" in ext.get("permissions", []),
          "worker", bool(ext.get("background",{}).get("service_worker")),
          "all_frames_any", any(i.get("all_frames") is True for i in scripts),
          "document_start_any", any(i.get("run_at")=="document_start" for i in scripts),
          "broad_match_hint", any(v=="<all_urls>" or "://*" in v for v in matches))
    print("stdio", host.get("type")=="stdio", "sole_expected_caller",
          host.get("allowed_origins")==["chrome-extension://"+extid+"/"])
    target = ask("Verified native executable")
    if target != host.get("path"):
        raise ValueError()
    hints("host", read(target, "host"))
    for group in ("content", "worker", "policy", "launcher"):
        for n in range(1, 9):
            role = group + str(n)
            path = ask(role + " or blank to finish group")
            if not path:
                break
            hints(role, read(path, role))
except (Exception, KeyboardInterrupt):
    print("Incomplete. Stop for local review. No raw output.")
    raise SystemExit(1)
PY
```

## Interpret locally before sharing

This is static triage. The command deliberately emits only fixed labels, booleans and ordinals. Local metadata comparisons and reading the relevant decision branches are still necessary. It does not prove loaded identity, parse code semantics, follow imports, inspect a binary, discover managed overrides or prove network enforcement. An unmatched string can mean a generated rule. A match can be a comment. Lowercasing is only for locating text. Never base a destination decision on it. Any access failure, unexpected writer, ambiguity or mismatch stops the review. Do not paste raw output, source, paths, hashes of private configuration, extension IDs or screenshots into Git.

Return a locally reviewed summary for ChatGPT using roles only.

1. Confirm the extension version and ID match the release receipt, actual native registration and sole allowed origin. Check the kiosk parent and saved Mountain frame match, content injection timing, isolated world, all-frame reach, visibility, trusted-click requirement, anchor versus copy-dialog detection and whether the warning appeared before a guest was seen. Use the existing report, without a new live tap.
2. Identify the exact warning owner and triggering condition if possible. Trace the message shape, sender checks and literal/constructed matches through content, worker, host and policy. Record yes/no/unknown for each of the five keys. Identify dynamic policy sources and the **roles** needing a change. If necessary supply a manually rewritten minimal predicate with reserved example origins and no operational details.
3. Establish what actually runs in the separate guest. Confirm profile separation, whether guest traffic has a pre-request and response gate, how redirects and secondary navigations are prevented, how guest closure is observed, and how focus returns. Record the trust boundary of the close control. No guest-side enforcement proof means no approval to add GIFs.
4. Retain the exact canonical paths, source package mapping, code versions and checksums, ownership, modes, ACLs, registration precedence, backup member mapping and rollback selectors in the private change record. This command neither accesses backups nor qualifies them. No network, remote debugging, HA access, provider request, browser restart, log collection or new installation is needed for this proposal.
