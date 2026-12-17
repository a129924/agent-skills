---
name: architecture-semantic-guard
description: "Identify architecture roles and necessary boundaries, then choose or review the smallest implementation that satisfies the current contract. Use when naming responsibilities, composing dependencies, or evaluating new or existing abstractions."
complexity: medium
risk_profile:
  - ambiguity_sensitive
inputs:
  - the current design question, requested change, or bounded review scope
  - applicable contracts, local vocabulary, call sites, composition, and ownership evidence
outputs:
  - an evidence-backed architecture decision or review finding with any unresolved questions
use_when:
  - identifying architecture roles during discovery, planning, design, or implementation
  - justifying a boundary or abstraction during a scoped refactor or review
do_not_use_when:
  - the task is solely domain modeling, language syntax, or library-specific mechanics
  - the task requires performing a full architecture, code, or security review
---

# Purpose

Make the design intent of a bounded architecture change visible in its
responsibilities, boundaries, and composition. Choose the smallest form that
meets the current contract and is easy to maintain. A role describes
responsibility and behavior. Choose its implementation and name separately,
using the contract and project conventions. A callable, a class, or shared
code can express a role whenever it carries the required behavior.

# Trigger / When to use

Use during architecture discovery, planning, technical design, implementation,
refactoring, or review when a role, boundary, or abstraction affects how people
understand or change the system. Use independently or as a focused assessment
within another skill.

For a single Python design ambiguity that changes a caller-visible guarantee,
use `semantic-first-design` for that distinction. For result or failure
translation across layers, use `boundary-outcome-design` for that decision.
Use relevant project and language guidance for concrete API and type mechanics.

# Inputs

- The decision or proposed change, including its authorized scope.
- The applicable contract, project conventions, and local role vocabulary.
- Relevant call sites, composition, dependency direction, and the ownership
  and lifecycle of resources or state, where available.

# Process

1. **Discover context.** Read the applicable architecture notes and the
   smallest set of modules, callers, and composition points that can answer
   the question. Trace dependency direction and identify who owns resources,
   state, and cleanup. Record evidence gaps early.
2. **Identify semantics.** State what each relevant role does, what belongs
   elsewhere, who owns its state, and how it collaborates. Begin with
   established vocabulary in the applicable repository, bounded context, or
   module. Use [the local reference](reference.md) to describe the five
   boundary types and name responsibilities already present in the design.
   Keep cohesive responsibilities together when their obligations stay clear.
3. **Evaluate abstraction.** Name the concrete problem an abstraction would
   solve and trace what happens with the current composition. Check whether
   existing contracts, parameters, or callable injection already suffice.
   Look for evidenced change pressure, an independent lifecycle, a necessary
   restriction, or an ongoing maintenance benefit. Ask whether a returning
   maintainer can find the role, trace its composition, see who owns the
   resource or state, and recover why the abstraction exists without
   reconstructing the implementation history. If a new layer mainly
   compensates for indirection in another layer, reassess the complete chain.
4. **Select implementation.** Choose a form that fully expresses the role and
   preserves the contract. Consider functions or callables, closures, resource
   scopes or context managers, classes, protocols or interfaces, abstract
   base classes, modules, and composition functions as the language permits.
   Prefer a visible composition point and a form that keeps dependencies
   traceable. Weigh the cost of understanding and changing the system over
   time, including meaningful redundancy.
5. **Review consistency.** Apply the guards below to the selected design.
   Verify that names match observed behavior and that callers can follow
   critical dependencies to their composition point. Confirm that necessary
   contracts, access restrictions, isolation, and cleanup still hold.
6. **Return the decision.** Record the roles, recommended form, evidence,
   alternatives, trade-offs, deferred questions, and review findings. Explain
   what could change the judgment. Scale the result to the current task.

## Guards

| Guard | Action |
| --- | --- |
| Recursive abstraction | Trace a layer added to compensate for earlier indirection back to the original problem. Reassess the chain before adding another layer. |
| Pattern formalism | Use vocabulary to describe responsibilities. Require a concrete constraint or benefit from actual behavior, ownership, or a confirmed contract before adding a role, class, interface, or factory, or splitting a cohesive component. |
| Semantic drift | Compare the name and behavior against the applicable project vocabulary, confirmed contracts, and ownership. Keep established terms that accurately describe local behavior. Cite a consequential mismatch at a call site, contract, or composition point before proposing a rename. |
| Speculative abstraction | Keep designs grounded in current requirements or identifiable change pressure. Defer extension points driven solely by hypothetical use. |
| Semantic redundancy | Preserve a thin wrapper when it gives callers a meaningful name, an injection point, or an identifiable maintenance benefit. |
| Cohesion preservation | Keep responsibilities together when they serve the same stable operation and their obligations stay visible. Split when an independent change, ownership, or contract calls for it. |
| Scope preservation | Record out-of-scope issues and their consequences. Keep changes within the authorized topic. |
| Contract preservation | Preserve public behavior, security and isolation guarantees, dependency restrictions, and resource ownership and cleanup during simplification. |

# Examples

- Positive: Keep a small `loadCustomerImport` function that names a stable
  operation and accepts the caller's selected reader. Make the reader visible
  at composition and let the caller retain ownership of the borrowed resource.
- Negative: Add a factory interface and a factory provider to select the sole
  implementation of that function. When both layers forward the same inputs
  and provide no distinct contract, expose the existing composition instead.

# Outputs

Return a compact assessment in the current conversation, plan, or review.
Include identified roles and their responsibilities, the recommended form and
its abstraction rationale, considered alternatives, maintenance trade-offs,
deferred decisions, and applicable findings. Refer to a contract, call site,
or composition location for each consequential claim.

| Severity | Use |
| --- | --- |
| `BLOCKING` | Evidence confirms a violation of an established contract, necessary boundary, or authorized scope. |
| `WARNING` | Evidence shows semantic drift, recursive abstraction, or a concrete maintenance burden. |
| `SUGGESTION` | The current design is acceptable and a simpler approach is available. |
| `ACCEPTED` | A specific semantic or maintenance benefit supports the design. |

These labels describe findings within the assessment. Any decision to approve,
merge, or broaden the work belongs to the applicable project process.

# Validation

## Required checks

- Explain the role separately from its implementation. Identify the caller
  guarantee, resource owner, or dependency rule behind each necessary boundary.
- Give a concrete reason for each added abstraction and weigh a simpler
  feasible option. Check local vocabulary, visible composition, and scope.
- Verify that proposed simplifications retain required contracts and
  boundaries. Tie each finding and severity to observed evidence.

## Incomplete or blocked decisions

Return supported observations when some evidence is missing. If competing
interpretations would change a necessary boundary, public contract, or
authorized scope, set aside that decision until its owner confirms the
missing fact. Reserve a `BLOCKING` finding for a confirmed violation.

# Failure Handling

- **Missing context.** State which contract, call site, composition point, or
  ownership detail could not be established. Mark dependent claims as
  unverified and explain what evidence would settle them.
- **Ambiguous requirement.** Identify the competing interpretations and the
  affected decision. Ask the responsible party only for a distinction that
  changes the result. Continue with independently supported observations.
- **Execution limitation.** State which source was inaccessible. Leave the
  affected recommendation provisional and use the evidence that is available.

# Boundaries

Keep this assessment within the requested architecture decision. Domain
modeling, full architecture, code, and security reviews, and any subsequent
editing or refactoring have their own scope and owners. Use the project's
established design rules and contracts. These instructions impose no single
architecture pattern, mandatory role set, language construct, or approval step.

# Local references

- [reference.md](reference.md) defines boundary types and a vocabulary for
  role responsibilities, ownership, and implementation choices.
- [examples.md](examples.md) shows worked decisions, including matched
  Python and TypeScript cases and unresolved ownership.
