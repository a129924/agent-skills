# Roles and boundaries

Use the vocabulary of the relevant repository, bounded context, or module
when it has a clear meaning supported by use. The role list gives common
descriptions for responsibilities and behavior. Choose classes, interfaces
or protocols, and module or file boundaries when the current contract or
project practice calls for them. Treat a role suffix as an optional local
naming convention. For example, `open_resource()` can serve as a Provider
through its existing callable contract. The verb describes how callers
obtain the resource, and the function can share a module with related
operations.

## Five boundary types

| Boundary | What to identify | Evidence |
| --- | --- | --- |
| Semantic | Where responsibilities or design intentions differ | Role names, intended callers, responsibility descriptions |
| Implementation | Where the language places executable or organizational structure | Function, class, module, file, or package |
| Abstraction | Which contract hides or isolates a concrete choice | Interface, callback contract, protocol, or intentional module API |
| Lifecycle | Who creates, borrows, owns, releases, or restarts a resource or state | Acquisition and cleanup paths, ownership transfer, cancellation |
| Dependency | Which components may know about or depend on each other | Call sites, imports, composition, layering rules |

A function can read, validate, and return one coherent snapshot while
preserving distinct semantic responsibilities. Extracting a helper gives
it an implementation boundary. Isolation becomes an abstraction boundary
when callers rely on a contract that hides the concrete choice. Check
lifecycle and dependency restrictions independently whenever responsibilities
share an implementation.

## Role vocabulary

| Role | Responsibility | Outside responsibility | Common forms | Ownership and lifecycle | Common misuse | Positive example / negative example |
| --- | --- | --- | --- | --- | --- | --- |
| Factory | Create or compose objects | Operate the objects after construction | Function, callable, class | Make transferred ownership and cleanup obligations clear | Chain factories with identical contracts | Assemble a reader with its parser / add a factory for a constructor with no composition need |
| Provider | Give access to a resource, object, or capability | Define consumer policy | Callable, module function, object | Specify whether access is fresh, shared, or borrowed and who closes it | Hide broad service discovery behind a vague name | Lend the configured clock / hide unrelated dependencies in a global provider |
| Loader | Load data or resources from a source | Interpret all consumer decisions | Function, callable, class | Define whether each call acquires and releases the source | Keep an undocumented open handle | Load a snapshot and close its file / return an open stream under a value-only contract |
| Reader | Read, query, or project data | Change stored state | Function, module, query object | Borrow or receive sources with clear snapshot and transaction expectations | Hide side-effecting updates in reads | Return a customer projection / persist a status change while listing customers |
| Writer | Change or persist data | Choose unrelated business policy | Function, module, object | Know who owns commit, rollback, and resource release | Commit a transaction owned by the caller | Save within a caller-owned unit of work / commit another operation's transaction |
| Adapter | Translate between interfaces or contracts | Invent rules owned by the destination | Function, wrapper, class | Preserve the ownership and error guarantees of the contracts | Hide a different guarantee under a compatible method shape | Translate a client response to a port contract / absorb failures that the receiving contract needs |
| Mapper | Convert data between representations | Control resource access or orchestration | Function, table, module | Keep resource access and ownership explicit when conversion depends on them | Hide source I/O in a conversion | Convert an order row to a domain record / fetch remote state while mapping fields |
| Resolver | Identify or select a target from criteria | Run the selected target | Function, callable, object | Clarify whether a selection is a borrowed value, reference, or identifier | Combine selection with undisclosed side effects | Resolve a configured export format / start an export as part of looking it up |
| Runner | Drive execution, including the required flow controls | Own unrelated domain policy | Function, class, module | Declare who owns cancellation, shutdown, or restart | Absorb product decisions into scheduling | Run queued cases until cancelled / decide customer eligibility while driving the queue |
| Handler | Respond to a specific request, command, or event | Own unrelated operations | Function, callable, class | Respect request scope, borrowed services, and response obligations | Become the entry point for unrelated behavior | Handle an order-cancel command / coordinate billing migration inside a cancel handler |
| Policy | Express a decision rule or constraint | Execute or commit the decision | Function, rule object, module | State which configuration or ruleset applies when mutable | Hide resource operations behind a judgment | Decide whether a refund is eligible / submit the refund as a side effect of eligibility |
| Manager | Own named state or a resource lifecycle | Serve as a catch-all for miscellaneous code | Class, resource scope, module | Define invariants and who starts, retains, and stops the resource | Call a stateless collection of helpers a manager | Own a shared subscription until shutdown / group formatting and parsing in a manager |
| Coordinator | Sequence collaborating capabilities to complete one operation | Take over their internal rules or resources | Function, callable, class | Identify what is borrowed and who owns cross-step effects | Grow an unrelated workflow hub | Coordinate reserve, bill, and confirm / replicate every collaborator's rules |
| Repository | Provide a domain-facing access contract for domain objects | Expose arbitrary storage mechanics | Module, class, interface with implementation | Clarify aggregate and transaction ownership | Make callers depend on storage shape under a domain name | Retrieve an order aggregate / return a raw database cursor to domain callers |

## Choosing a form

Start with the work a caller needs and the guarantees it uses. A function,
callable, closure, or module can express stateless behavior or capture a
bounded dependency. A class or resource scope can express ownership,
invariants, or lifecycle. A protocol, interface, or abstract base class can
express a required substitution or isolation contract. A composition function
can keep object construction visible.

Compare forms by what a returning maintainer can recover from the names,
call sites, and composition point. Can they find the role and its active
dependency, see who owns cleanup or state, and tell which contract or
constraint earned the abstraction? Can they see where a change belongs and
which callers it affects? Fewer lines or layers help when they make those
answers clearer. A thin function can be worth keeping if it makes a stable
operation easy to find or gives changes to its behavior a clear home.
Reassess a chain when each added abstraction only compensates for the one
before it.
