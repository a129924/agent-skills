# Worked decisions

These examples describe bounded changes. Each decision follows the stated
contract and evidence, with findings scoped to the affected behavior.

## Same role in Python and TypeScript

Both projects read a customer import snapshot from a source selected at
startup. The caller owns the source. The loader returns validated rows and
keeps the source borrowed. The read and validation share one stable operation.

```python
def load_customer_import(read_text: Callable[[], str]) -> list[CustomerRow]:
    return parse_customer_rows(read_text())
```

```typescript
function loadCustomerImport(readText: () => string): CustomerRow[] {
  return parseCustomerRows(readText());
}
```

The call sites inject one reader. The function makes the operation
discoverable and keeps composition visible. Both forms preserve the same
semantic, dependency, and lifecycle boundaries. **ACCEPTED** for the thin
wrapper and the cohesive read-and-validate operation.

A proposed chain adds a factory provider and a factory that each forward
the same reader for a single implementation. Its only cited purpose is to
satisfy a pattern and allow unspecified future formats. The composition
point already provides injection. **WARNING** for the evidenced extra
lookup and redundant abstraction. Use the existing callable contract and
defer further extension until a concrete need is known.

## Borrow two views through one Loader

In this example, `open_backend(source)` is the Loader. It returns a
context manager that opens and closes the backend. The Reader needs the
read operations exposed by `DocumentView`. The Writer needs the native
backend's write operations. Both consumers use the existing acquisition
contract, `with acquire(source) as borrowed:`, and finish using the
borrowed value before the scope exits.

```python
from contextlib import contextmanager

def open_resource(source):
    return open_backend(source)

@contextmanager
def open_document(source):
    with open_backend(source) as backend:
        yield DocumentView(backend)

# Composition root
reader = Reader(open_document)
writer = Writer(open_resource)
```

`DocumentView` borrows the backend and exposes only the document read
operations. The Loader's context manager owns cleanup in both paths,
including when a consumer raises. Each invocation has its own acquisition
scope. The composition root makes each choice visible by injecting the callable.

**ACCEPTED** for `open_document` where the restricted view is the Reader's
contract. `open_resource` can also earn its place as a named native-resource
acquisition operation. Even when it forwards unchanged, the name may give
maintainers a clear path from the Writer to shared acquisition and make
that operation easy to find across callers. The role distinction fits the
existing acquisition contract and needs no extra provider hierarchy or
factory to choose it.

**SUGGESTION** to inject `open_backend` directly into the Writer when the
Loader's name, ownership rules, and composition already make the same
intent clear. If both consumers can use the Loader under the same
operation and access contract, both may receive it. Judge each wrapper by
the guarantee or maintenance benefit it adds to direct injection. Preserve
the restricted view wherever the Reader depends on it.

## Keep a class that owns a real lifecycle

A stream consumer keeps one subscription, must stop it on cancellation,
and exposes a shutdown operation. The composition path creates an owner
with a defined lifetime, and the shutdown hook closes what it acquired.

**ACCEPTED** for a class or resource scope with explicit ownership. The
real lifecycle earns a dedicated implementation boundary. **BLOCKING**
for a proposed stateless wrapper that discards the required cleanup
guarantee. A language with another resource-scoping construct can use it
when the same acquisition and shutdown behavior remains visible.

## Respect local vocabulary and inspect actual behavior

An import module uses “Reader” for consuming an already-open file and
“Loader” for opening a source and returning a complete snapshot. Its
architecture notes and callers follow those meanings. **ACCEPTED** for
this distinction.

A newly proposed `Reader` opens the file and holds it beyond the request.
The caller treats all readers as borrowers. Point to the call site and
the retained handle when reporting **WARNING** for semantic drift. If the
verified borrowing or cleanup contract is violated, report that separate
contract finding as **BLOCKING**. Ask who owns the handle when the contract
cannot be determined.

## Separate simplification from a required boundary

A persistence adapter translates a database exception to the documented
domain outcome and leaves transaction ownership with the caller. A proposal
to delegate directly exposes the driver exception. **BLOCKING** for
violating the established public outcome contract. Preserve translation and
ownership. Consider an ordinary function body for the adapter when it
provides the same isolation and caller guarantee.

In the same review, an unrelated scheduler appears to have avoidable
indirection. Record its location as a deferred decision and keep the
persistence change bounded.

## Handle missing evidence and optional improvements

A proposed factory duplicates the only observed assembly call. The
reviewer can follow the new forwarding layer, but cannot see the runtime
composition or determine who acquires the resource. Record the observed
forwarding and defer a lifecycle recommendation until the owner confirms
acquisition and cleanup. A missing contract leaves that decision
incomplete.

If the assembly is confirmed to be visible and safe, and the small
existing class adds no concrete maintenance burden, a composition function
is a **SUGGESTION**. Explain which step it simplifies and what guarantees
it retains.
