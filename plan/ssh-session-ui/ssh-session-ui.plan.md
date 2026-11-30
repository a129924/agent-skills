# macOS SSH session UI

## Goal / Outcome

**Goal** Open a local AppKit window from Finder, verify the approved host before entering a password, paste one non-secret code back into the original Codex conversation, run one authorized SSH action, and observe confirmed shutdown without using Terminal.

**Non-Goal** A persistent SSH agent, credential store, shared connections or general remote administration.

## Scope

- **In-Scope** AppKit, session-owned OpenSSH, single-use local handoff, controlled shutdown, existing login check, bounded command and verified downloads, and local review artifacts.
- **Out-Of-Scope** Upload, interactive shell, forwarding, automatic reconnection, broader permissions, user installation and projections, merge and release.

## Locked Decisions

- Baseline `8b3aa4c11670e933fabe774f787797d078854ba2`, feature branch `feat/andrew/ssh-session-ui`, Draft PR base `dev`. The dev checkout and historical topic remain read-only.
- Preserve the original connected client across the paste turn. Bind the approved operation, endpoint, exact master and deadline. Consume a task once, before launch. Serialize stop and the execution signal. Use real managed sandboxes separately for the client socket and the operation's exact mux socket, with direct network off and only the authorized download parent writable for downloads.
- Snapshot the SSH configuration and known-host inputs after preflight, preserve effective settings, and check source drift before authentication and dispatch. Strict host verification precedes the one password prompt. Use a task-private credential channel with kernel peer identity, and keep secrets out of arguments, environment, disk, tool output and chat.
- Keep defaults at 90 seconds for login, 120 for handoff, 120 for commands, 600 for downloads and 900 overall. Confirm the worker and master exited and both the socket and lease were removed. Preserve verified installs and report uncertainty after a possible dispatch without replay.
- Publish only one Draft PR for human review. Stable-library metadata, README and VERSION are outside this topic.

## Boundaries / Exclusions

- **ReadOnly** Other worktrees, prior topic and experiments, governance, existing user and managed configuration, projection surfaces, and legacy askpass, remote directory walker and regression tests.
- **Written** The new paths below and private external build/review outputs under `/private/tmp/ssh-session-ui/`.
- **Modify** Only the existing listed Skill, examples, connection, CLI and download implementation.
- **Deleted** Zero tracked files. Clean only verifiably task-owned runtime resources.

## Status / Allowed Transitions

`planned` → `creator-in-progress` → `review-ready` → `reviewer-in-progress` → `approved` or `needs-rework`. Rework returns to `creator-in-progress`. Contract alignment enables `publish-in-progress`, then `pr-open` at the verified Draft PR. The request authorizes in-scope commit, push and one Draft PR.

## Artifact Paths

| Path | Owner | Role |
| --- | --- | --- |
| `plan/ssh-session-ui/ssh-session-ui.plan.md` | Planning actor | Execution contract |
| `skills/ssh-ops/macos/Package.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Info.plist` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/build-app.sh` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Sources/BCMissionApp/main.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Sources/BCMissionApp/SessionWindowController.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Sources/BCMissionApp/SupervisorClient.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Sources/BCMissionAskpass/main.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Sources/BCMissionIPC/PeerIdentity.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/macos/Tests/BCMissionIPCTests/PeerIdentityTests.swift` | Implementer | App, build or native tests |
| `skills/ssh-ops/scripts/ssh_session_protocol.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/scripts/ssh_session_client.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/scripts/ssh_session_config.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/scripts/ssh_session_supervisor.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/scripts/ssh_session_worker.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/tests/test_ssh_session.py` | Implementer | Controlled regression |
| `skills/ssh-ops/SKILL.md` | Implementer | Skill entry or usage |
| `skills/ssh-ops/examples.md` | Implementer | Skill entry or usage |
| `skills/ssh-ops/scripts/ssh_connection.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/scripts/ssh_ops.py` | Implementer | SSH session or existing operations |
| `skills/ssh-ops/scripts/ssh_download.py` | Implementer | SSH session or existing operations |

## Implementation Steps

1. Check the installed managed sandbox with disposable socket and filesystem fixtures. Use Graphify on a current existing index or record targeted source inspection. Create a private Floorplan blueprint.
2. Implement the app and credential channel. Reuse the existing connection, command and transfer checks, and add exact single-use operation handoff and cleanup.
3. Document the Finder path and run controlled regression. Produce a local Archify lifecycle diagram and an evidence-based Floorplan. Once a real implementation commit exists, validate and render the local PR Lens map before publishing.

## Validation / Acceptance Checks

| TestCase | Evidence |
| --- | --- |
| Two scoped sandboxes | Both exact sockets permitted in their respective invocations. Other sockets, direct network and unapproved writes denied. |
| Trust and credential isolation | Config snapshot, changed or revoked trust, wrong askpass peer, one password and no disclosure. |
| Handoff and cleanup | One original client, expiry, replay, cancel races, watchdog, verified closure and unknown-result handling. |
| Operation regression | Login check, bounded command, both download hashes and exclusive delivery, Terminal master ownership. |
| Native and external acceptance | A real Finder launch, actual Codex paste turn, disposable secret and one explicitly authorized `hostname && id -un` against the selected test host. Keep unverified cases visible. |

## Reviewer Handoff

{"verdict":"approved|needs-rework","blocking_issues":[],"copilot_feedback_triage":{"ADDRESS":[],"DISCUSS":[],"SKIP":[]}}

## Post-merge / release actions

Human review of the Draft PR is the current stop point. This topic does not change stable-library metadata or request merge, tagging, or release.

## Open Questions / Unresolved Items

Real native paste-turn and credential isolation depend on the supported Codex environment. An external host and disposable password require task-specific authorization. PR #134's existing Terminal proof remains separate.
