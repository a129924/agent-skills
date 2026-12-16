# GitHub operations

Use GitHub CLI, GraphQL, a connector, or an equivalent tool that supplies the required operation and readback. Confirm tool capability and write authority for the selected target. The thread ID, the original comment ID and the PR conversation comment ID are different identifiers.

## Bind target and read all context

| PR state | Allowed execution |
| --- | --- |
| Open, ready or draft | Use the user's authorized scope. Assessment-only requests are always read-only. Perform writes only where repository rules and actual tool permissions allow them. |
| Closed or merged | Read-only. |

- Match the host, base repository and PR number or node ID. Record PR state, draft flag, head repository, branch ref and SHA. For a fork, check both the actual head repository/ref and whether the authorized identity can write there. A same-named branch in the base repo is insufficient.
- In GraphQL, paginate `pullRequest.reviewThreads` and the `comments` connection of each relevant thread to completion, following `hasNextPage` and `endCursor` independently. Retain thread IDs, `isResolved`, `isOutdated`, anchors and review associations. Use published review comments. An incomplete or failed read must be identified as such, including a response that returns data with relevant errors.
- Before writing, confirm the PR is still open and authorization and applicable restrictions still allow the operation. Ensure observed versions and scope still apply. Recheck whether a thread is resolved, reopened, or has gained or materially changed relevant content. If the head or relevant base has changed unexpectedly, stop affected writes unless the new baseline has been fully assessed and verified. Never infer clearance from a partial response.

## Deliver the verified commit

- Verify the worktree and remote before staging. Include only intended files. Compare the resulting commit with the verified diff and record its SHA. Push normally to the confirmed destination after checking the expected current remote head. Confirm the PR points to the exact verified commit, as commit ancestry alone can include unverified changes.
- On a push error or timeout, check the PR and destination ref before retrying. If the exact verified SHA is already delivered, reuse it. If the original head remains and the failure is known, retry only when the error is recoverable, the same commit remains valid, and permissions permit it. An unexpected or unknown remote state stops affected writes.

## Publish a reply, then resolve

- Use a thread reply operation and the correct thread or root comment identifier for that API. A direct line-comment reply and a PR conversation comment have different endpoints. If a tool stages a reply in a pending review, it is not visible evidence. Use a published reply route with readback.
- Look for a published reply from the acting identity to the same thread, with the same disposition and equivalent evidence at the current valid version. Reuse it when still applicable. Confirm any new reply from its returned ID and a fresh thread read. Resume a previous attempt by following the current evidence, including a reply already delivered before a failed resolve.
- Resolve only after the reply is visible and the refreshed thread still qualifies. GitHub GraphQL `resolveReviewThread` takes a thread node ID. Confirm `isResolved` afterward. If another actor resolved first, record that status and skip redundant writes. For timeouts, read back first. An uncertain result suppresses further affected actions and the re-review request.

## Deduplicate a re-review request

A new session that starts with zero unresolved threads returns a no-op, even if the prior run stopped just before posting its review request. An explicit re-review request proceeds to the checks below. For an interrupted round, confirm the prior verification applies to the exact current PR head and read back the relevant replies and resolved threads. A zero count alone does not establish those facts. If the evidence is incomplete, report the gap and skip the post. Leave confirmed prior writes in place.

1. Re-read the PR state, version and complete published unresolved threads. Stop if any relevant version changed, a thread reopened or changed without assessment, a finding is blocked, delivery is unconfirmed, or the read is incomplete. Find the relevant completed published review or clearly identifiable review batch for the current round. For an explicit zero-thread re-review, use the latest relevant completed review as the baseline. If the baseline cannot be established, report the ambiguity.
2. Read the relevant conversation comments and submitted reviews to completion, and check any visible automatic review activity. Relate exact configured-command comments and equivalent review requests to the baseline review IDs, the verified final SHA and intervening PR/head events. A completed new review batch at the same SHA can establish a new round. A new invocation or a repeated comment alone cannot. If an equivalent request or pending/completed automatic review covers this round, skip the post. If the evidence is insufficient to tell whether it covers this round, stop and report uncertainty.
3. In the eligible serial case, post one standalone PR conversation comment containing only the configured command, with default body `@codex review`. Submit no more than one attempt per execution. Save the visible comment IDs before posting. On timeout, read back for a newly visible comment with the exact body and acting identity. Treat multiple indistinguishable matches as uncertain. If it is still uncertain, report the outcome and end without retrying. A visible comment ID or URL confirms posting. GitHub reads and writes are separate operations, so concurrent independent actors can race this check. Use one executor per PR and report detected competition or uncertainty.

## Platform references

- [GitHub Pull Request GraphQL reference](https://docs.github.com/en/graphql/reference/pulls)
- [GitHub conversation and review comments](https://docs.github.com/en/rest/guides/working-with-comments)
- [Codex GitHub code review](https://learn.chatgpt.com/docs/third-party/github)
