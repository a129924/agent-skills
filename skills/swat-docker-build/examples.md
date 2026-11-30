# Worked Linux examples

These recipes illustrate how to read project evidence. Select the target and install process from the project being worked on.

## Multi-stage Linux ppc64le with REST-only SWAT

The Dockerfile pins a ppc64le uv archive and verifies its SHA-256. The lock selects a ppc64le REST-only SWAT artifact, and the install uses `uv pip sync --require-hashes --strict`. The builder creates a virtual environment and the final stage copies it.

Compose identifies the Dockerfile and context but does not declare a platform. Confirm the intended ppc64le target from the artifact and recipe, then check that the selected builder will produce and can verify that target. Inspect the local image as Linux ppc64le and use the final virtual environment for the offline import.

## Multi-stage Linux amd64 with a vendored wheel

The selected Compose service declares `linux/amd64`. The builder installs a pinned uv release, copies a project wheel before synchronization, and uses `uv pip sync --strict`. The lock selects the project's Linux amd64 SWAT artifact.

Check that the wheel is in the context and compatible with the chosen Python and target. Verify the final image by ID. If the project defines an offline import check for its vendored module, run it with the same image and Python alongside the SWAT check.

## Single-stage Linux amd64 from Apple Silicon

A project starts from a pinned uv-based image, installs the native package `libnuma1` for its dependency set, and runs `uv sync --frozen --no-dev`. A Compose profile sets `linux/amd64`. The SWAT dependency declaration selects a Linux artifact, so verify its architecture against the profile and the lockfile.

Choose the Linux workflow even though Docker runs on macOS. Check that the builder can execute amd64 before attempting to build or run the target image. An existing image can use the same verification without being rebuilt. Use its Python for the offline SWAT import and record any HTTP or CAS checks as separate tasks.
