# Worked examples

## Fresh local install

A developer has a uv project with a Darwin SWAT source URL pinned to 1.17.2 and a compatible native arm64 Python. From the project root, point `UV_PROJECT_ENVIRONMENT` at the new project venv and use the [macOS arm64 procedure](references/macos-arm64.md). Run the offline probe with that venv's Python. Report the interpreter, module path, expected and observed versions, and the source shown by the sync.

## Existing venv

A developer specifies a project-owned venv outside the default `.venv`. Read the actual interpreter's prefix, and use the given venv as the explicit uv destination. Use `--inexact --dry-run` with the selected Python and locked options before syncing. If the request is verification only, run the offline probe directly. If uv would replace the environment, report the proposed change and stop.

## Incompatible Python

A project requires Python 3.10 or later and the chosen interpreter is 3.9.21. Report the interpreter path, observed version and the unmet project constraint. The next check is to identify an already installed native arm64 Python that meets the original requirement. Leave the project's requirements and lock intact.

## Wrong interpreter, missing package, or failed native dependency

Check the prefix first. An unexpected prefix indicates a different environment. The correct prefix with `ModuleNotFoundError.name == "swat"` points to SWAT missing from that environment. A traceback such as an `ImportError: dlopen(... incompatible architecture ...)` naming a transitive extension points to a native load failure. Record the failed import and use the corresponding [diagnostic check](references/troubleshooting.md).
