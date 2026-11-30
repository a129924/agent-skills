---
name: swat-local-install
description: Install a uv project's locked SAS SWAT source distribution into a dedicated local macOS arm64 virtual environment, verify its offline import, or diagnose installation and import failures.
complexity: medium
risk_profile:
  - ambiguity_sensitive
  - external_tooling
use_when:
  - Install or verify SWAT in a local project's dedicated virtual environment.
  - Diagnose a SWAT installation or offline import failure.
do_not_use_when:
  - Build or verify a Docker image, connect to CAS, or deploy an application.
  - Install into a system or shared Python environment.
inputs:
  - Project root, declared Python requirement, and uv lock with the applicable SWAT version and source.
  - Target virtual environment path and the Python interpreter to inspect or use.
  - Failed command and error output when diagnosing a failure.
outputs:
  - Platform route, target Python and virtual environment, and expected and observed SWAT evidence.
  - Installation and import outcomes, with the next diagnostic check when applicable.
---

# Purpose

Install or verify a project's SAS Scripting Wrapper for Analytics Transfer (SWAT) package in its dedicated local Python environment.

# Trigger / When to use

Use when a developer asks to install SWAT in a uv project, verify that project's local installation, or diagnose why its local install or import failed.

Docker image requests belong to `swat-docker-build`. CAS, SAS Studio and deployment requests belong to their own workflows.

# Inputs

- The project root, Python requirement and interpreter selection, and the applicable SWAT version and source in `uv.lock`.
- The dedicated project virtual environment path, with intent to create, sync, verify or diagnose it.
- The failing command and its error output, when available.

# Process

1. Identify the target before picking a platform. For local projects, record the host OS and hardware architecture as well as the target Python's version and process architecture. On macOS use `uname -sm` and, when needed, hardware evidence such as `sysctl -n hw.optional.arm64` or `system_profiler SPHardwareDataType`. Use the target Python to check `platform.machine()`; under Rosetta the hardware and Python architectures differ.
2. Select a route.

   | Target | Action |
   | --- | --- |
   | Apple Silicon macOS with native arm64 Python | Follow [macOS arm64](references/macos-arm64.md). |
   | Apple Silicon macOS with x86_64 Python | Report Rosetta/x86_64 as pending verification. |
   | Intel macOS | Report macOS x86_64 as pending verification. |
   | Windows | Report Windows and its detected architecture as pending verification. |
   | Linux | Report Linux and its detected architecture as pending verification. |
   | Other OS or architecture | Report the observed details and the missing platform evidence. |

3. On failure, use the observed stage and error text to select a [diagnostic branch](references/troubleshooting.md). For each unverified platform, report the missing interpreter, compatible artifact or clean-install and import evidence as applicable.

# Examples

- Appropriate: Sync the project's locked SWAT source distribution to a new macOS arm64 venv and import it with that venv's Python.
- Outside the trigger: Verify SWAT inside a Linux container or check whether a CAS server accepts logins.

# Outputs

Report the platform route and host/Python architectures, target venv and actual Python path and version, locked SWAT version and source, observed SWAT version and module location when available, and the outcome of each check. Use **passed**, **failed**, **static evidence only**, or **not run**. For failures, include the first actionable error and next verifiable check.

# Validation

- A completed verification uses the exact target venv interpreter and checks the environment prefix, installed module and distribution locations, and the locked version.
- **SOFT FAIL**: Preserve useful checks and mark the result incomplete when the platform, package source or observed version lacks the needed evidence.
- **BLOCKED**: Pause installation when the target is ambiguous or shared, the lock is missing or stale, the required artifact is incompatible, or uv proposes replacing the existing environment or interpreter.

# Failure Handling

- Inspect project evidence first. Ask for the particular setting or environment path only if multiple plausible targets remain.
- When a tool or artifact is unavailable, report the observed error and which check can still be completed with existing evidence.
- For an import failure, preserve the exception and classify it using the troubleshooting reference. Report the import as failed.

# Boundaries

The macOS route covers a uv project with a current lock and the SAS SWAT pure-Python source distribution. System or shared Python, system packages, dependency re-locking, pip projects, native SAS binary support and CAS connectivity are outside this route.

# Local references

- [macOS arm64](references/macos-arm64.md) covers project preflight, fresh and existing environments, and offline verification.
- [Troubleshooting](references/troubleshooting.md) maps observable errors to diagnostic checks.
- [Worked examples](examples.md) covers a fresh install, an existing environment, and failure classification.
