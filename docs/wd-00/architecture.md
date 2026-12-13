# WD-00 Home Assistant Core upgrade and recovery architecture

Design dated 2026-12-11 UTC. The reviewed refinements and toolkit are presented for implementation review. Production execution remains a separate gate.

## Scope and entry points

| Deliverable | Document |
| --- | --- |
| Upstream findings and remaining compatibility questions | [Compatibility register](compatibility.md) |
| Artifact identities, backup, recovery and rollback | [Recovery strategy](recovery.md) |
| Isolation, dependency supply and fault qualification | [Candidate qualification](qualification.md) |
| Failure modes, thresholds and stop conditions | [Risk register](risks.md) |
| Reboot, clients, integrations and HA-MCP | [Acceptance matrix](acceptance.md) |
| Execution order and review gates | [Implementation sequence](implementation.md) |
| Dated evidence and continuation state | [Design handoff](handoff-2026-12-11.md), [development handoff](development-handoff-2026-12-11.md), [review corrections](review-handoff-2026-12-12.md), [production integration](integration-handoff-2026-12-12.md) |
| Toolkit operation and existing Pi 5 rehearsal | [Operator runbook](operator.md), [Native ARM64 procedure](native-arm64.md) |
| Storage, transfer and restore coverage | [Backup impact](backup-impact.md) |
| Removable full-image recovery | [Installation and operating runbook](removable-recovery.md), [implementation handoff](removable-handoff-2026-12-12.md) |
| Storage-efficient software recovery proposal | [Design](storage-efficient-recovery.md), [qualification and research](storage-efficient-qualification.md) |

## Target and ownership

The supplied baseline is Home Assistant Container Core 2026.10.2 and Music Assistant Server 2.10.7 on a Raspberry Pi 5 with 4 GB RAM, 256 GB NVMe, Raspberry Pi OS Debian 13 Trixie ARM64 with 16 KiB pages, Docker 29.9.3 and Compose 5.7.1. The two containers use host networking and unless-stopped. Home Assistant uses a bind-mounted configuration directory at `/config`. Both current tag references are mutable. The last reported capacity was approximately 201 GB free, 1 GiB available RAM and 1.1 GiB swap in use. Treat this as planning input and measure afresh in an approved preflight. No production facts were checked live.

Move Core directly to 2026.12.2 only after the direct rehearsal passes. Keep HA-MCP 9.2.0 during Core qualification and initial acceptance. Retain Music Assistant Server 2.10.7 and existing Calendar and Whitewater deployments. Chores remains part of the dashboard acceptance scope. Preserve the six views in one integrated dashboard and the separate Music Development dashboard. Existing sessions, the custom card inventory, shared theme, adaptive dock, iframe behavior, Chromium kiosk and External Viewer r05 behavior are release gates. External Viewer opens an approved URL in a separate guest Chromium window. Closing it returns to the intact kiosk session. Calendar’s loopback-only backend and iframe remain local to the kiosk. Existing iOS Companion and remote iframe unavailability is a baseline limitation.

## Recovery pairs

| Checkpoint | Matched software | Matched state |
| --- | --- | --- |
| A, pre-Core | Core 2026.10.2 and HA-MCP 9.2.0, effective runtime and launch metadata | Last coherent pre-migration configuration, recorder and files. Existing proxy and OAuth state where applicable |
| B, accepted Core | Core 2026.12.2 and HA-MCP 9.2.0, effective runtime and launch metadata | Accepted post-migration state and proxy, captured again immediately before the later MCP window |
| C, accepted MCP | Core 2026.12.2 and HA-MCP 9.5.0, effective runtime and launch metadata | Accepted MCP-era configuration, OAuth state and scoped proxy routes |

A failed Core cutover selects A. A failed MCP cutover selects B. Checkpoints remain distinct, including snapshot IDs, metadata and timestamps. Packaged image identities, dependency provenance, launch definition and durable application data are separate recovery inputs. Music Assistant keeps its own independent image and data baseline. A Core rollback avoids rewinding other services.

## Execution boundaries

Artifact acquisition uses public sources from a clean workspace. Baseline and candidate run one at a time on the existing Pi 5 under a separately authorized isolation and resource plan, using fresh synthetic state and clients. Spare hardware is optional. Future private operator evidence may include controlled local inspection of their own configuration and encrypted recovery evidence after approval, outside this repository. Production verification requires a separate authorization and window. No live configuration or production backups were acquired during WD-00.

Design acceptance requires a demonstrated offline rollback with measured recovery time before a cutover is proposed. Independent review should decide whether a short Core-only window is viable on measured hardware and whether any compatibility gap requires a separate change. The existing encrypted backup scheme and the cold copy are complementary recovery paths.

## Canonical deployment continuity

The active Core data path, Compose path/project/service and scheduled backup entrypoint remain canonical. During promotion a journaled Linux directory exchange puts qualified candidate data at the canonical path before its first startup. The previous data stays private at the other name. A same-file atomic update publishes the pinned Core selection while preserving the effective definitions of unrelated services. Compose then creates the selected service stopped. A persistent journal fences the existing backup job, which keeps its own shared flock and four categories. Docker remains the startup owner. The candidate is created with restart disabled before any first start. Only the recorded acceptance decision can enable the Docker restart policy.

Acceptance requires the actual normal-state authenticated Core API response, config migration evidence, the canonical Compose/unit/inode match and an encrypted restore from the guarded backup job showing recorder integrity, prior history and new writes. The final intent is durable before Docker can auto-restart the candidate. Rollback stops the candidate, reverses path and Compose selection, and recreates the previous exact image with its matching state through the same service and backup architecture.
