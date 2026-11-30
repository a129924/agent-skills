# SWAT installation and import troubleshooting

Keep the failing command, selected Python and venv paths, platform, and error text. Start with the first failed check and avoid reinstalling before its cause is understood.

| Signal | Classification and next check |
| --- | --- |
| `requires-python` or an interpreter constraint rejects the selected Python | Compare its actual version, the project requirement, and any project pin. An explicit uv dry run can show the conflicting value before installation. |
| Unsupported OS, Rosetta or a different Python architecture | Recheck host hardware and run `platform.machine()` with the target interpreter. Report unverified platform support when it falls outside native macOS arm64. |
| uv reports the lock is missing, unreadable or stale | Confirm the project root and read the matching `pyproject.toml` and `uv.lock`. Report the lock error and preserve both files. |
| No compatible distribution, unsupported wheel tag, or rejected build requirements | Identify which package failed, then check its locked source, tags or Python requirements against the selected ARM interpreter. A transitive native dependency can fail even when SWAT itself is pure Python. |
| Download, permission or hash failure | Check the locked URL or registry, the exact transport or filesystem error, and the locked hash where applicable. Keep the source and version selection intact. |
| The Python path or prefix differs from the selected venv | Classify as wrong interpreter first. Invoke the target's `bin/python` directly and repeat the isolated prefix check. |
| Correct Python, `ModuleNotFoundError` with `name == "swat"` | Check for SWAT distribution metadata in the target venv and whether the project selected the dependency or extra. Record the import as failed. |
| Correct Python, `ModuleNotFoundError` names another package | Inspect the traceback and lock for that dependency. Confirm which module was missing and where the import originated. |
| `dlopen`, `Library not loaded`, `incompatible architecture` or a missing symbol | Use the traceback to identify the module or library. Compare the process architecture with `file <extension-path>` and inspect linked libraries with `otool -L <extension-path>` when the failing extension path is available. Record the load error, including if it originates in a SWAT dependency. |
| Import works but version, module location or distribution location differs | Check the locked marker and metadata, and confirm both locations belong to the chosen venv. Report the mismatch even though Python completed the import. |

Report only evidence established by the check. If the cause remains uncertain, include the failing check, relevant exception, and next verification step. A successful sync alone does not establish a successful import.
