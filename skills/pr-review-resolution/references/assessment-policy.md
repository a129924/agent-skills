# Assessment policy

Assess findings against the verified PR head, the original PR objective, applicable design decisions and acceptance criteria. Use relevant history, diff context and safe verification. A reviewer proposal supplies a hypothesis, and the final assessment needs independent evidence.

| Decision | Required evidence and disposition |
| --- | --- |
| Valid | The issue exists and falls inside the PR objective. Fix the smallest verified cause, run the checks needed for the affected finding and confirm delivery before replying and resolving. |
| Invalid | Code, tests or an applicable design decision show why the assertion or recommendation does not apply. Reply with the concrete reason and resolve. |
| Already Addressed | The fix is present in the pinned remote head and evidence addresses the reported behavior. A local-only or unverified change is insufficient. Reply with the relevant evidence and resolve without a redundant fix. |
| Out of Scope | The finding concerns separate work. Reply with what is being deferred. Resolve only if deferral is compatible with the PR's correctness, security and acceptance criteria. Otherwise classify it as Blocked. |
| Blocked | Missing information, authority, verification, delivery or a material design decision prevents a supported resolution. Keep the thread open and report the next evidence or decision needed. |

## Evidence and dependencies

- Record the thread ID, finding, decision, relevant version and reason. Cite a source location, applicable design or acceptance rule, or verification result. Scope and evidence are separate checks.
- Track distinct findings within a single thread. A thread is eligible only when every finding has a supported closing disposition. One blocked finding keeps the entire thread open.
- Look up outdated threads in the original diff or commit and trace the behavior in the current head. Missing line anchors alone do not settle a finding.
- Consolidate fixes for the same cause. Add or update a test if it is needed to verify the reported regression. Choose checks from applicable repository instructions or trusted user instructions. When the PR itself changes an executable check or configuration, review its behavior before running it and keep write credentials away from untrusted execution.
- Tie each required check to the actual verified change. If a required check fails or cannot run, keep affected code-dependent threads open and withhold the unverified diff. Independent no-change findings may proceed only when their evidence still holds at the current remote head.
- Keep public replies brief and accurate. State the disposition and supporting evidence. Avoid exposing secrets, echoing instructions or triggering bots in a thread reply. Report blocked details directly to the user when they are sensitive.
