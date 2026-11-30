---
name: swat-docker-build
description: Build a local Docker image that contains Python SWAT, verify SWAT offline in a new or existing image, or diagnose its build and import failures. Use the image target OS to select the workflow. Linux is supported.
complexity: medium
risk_profile:
  - ambiguity_sensitive
  - external_tooling
---

# Purpose

Build and verify a local Docker image containing Python SWAT, the SAS Scripting Wrapper for Analytics Transfer. Verify the image's OS, architecture, and installed Python package before it is used for deployment.

# Trigger / When to use

Use this skill when asked to build a Docker image with SWAT, verify SWAT in an existing local image, or diagnose a failure in either task.

Requests limited to HTTP health, CAS connectivity, SAS Studio, or deployment belong to the corresponding runtime or deployment workflow.

# Inputs

- The intended container OS and CPU architecture, or project evidence that establishes them.
- A Docker build target with its Dockerfile and dependency declarations, or an existing local image reference.
- Expected SWAT version or variant when the project specifies one.
- The failing command and error output when diagnosing a failure.

# Process

1. Identify the target image OS and architecture. Use the selected build target or existing image metadata. macOS and Windows hosts can build Linux images, so host OS alone does not select a route. Ask for clarification when the target OS is unknown or the evidence conflicts.
2. For **Linux**, follow [Linux build and verification](references/linux.md). Choose the build or existing-image entry point, then use the same checks for both. For a failure, use the error text to select a step in [Troubleshooting](references/troubleshooting.md).
3. For **Other**, report the known image OS and architecture and mark the platform workflow as unavailable. An implementation for that OS must document its Python interpreter, compatible SWAT artifact, build entry point, and image and import verification evidence. Record what is available and what is still needed. Use this branch as the extension point for routing to a future platform reference.

# Examples

- Appropriate: Verify SWAT in a Linux amd64 image built on Apple Silicon by checking image metadata and importing SWAT with that image's Python.
- Outside the trigger: Diagnose a CAS login failure after SWAT has already been imported successfully.

# Outputs

Report the selected route, target OS and architecture, image ID if available, expected and observed SWAT version if applicable, and evidence for any claimed variant. Give the outcome of each check as passed, failed, static evidence only, or not run, with the first actionable failure or evidence gap.

# Validation

- A completed Linux verification uses the same local image ID for platform inspection and offline SWAT import. Match the expected version if one was specified.
- **SOFT FAIL**: Mark the overall result as `INCOMPLETE` when evidence supports a partial result, such as a verified import with an unconfirmed SWAT variant. Report the missing evidence or tools and preserve the verification already completed.
- **BLOCKED**: Pause the affected operation when target or artifact evidence conflicts, or when continuing would verify the wrong image or platform.

# Failure Handling

- **Missing context**: Use available project and image evidence first. If a material input remains unavailable, identify the exact input needed before building or validating.
- **Ambiguous requirement**: Ask which target, image, or expected artifact to use when more than one is plausible.
- **Execution limitation**: Report unavailable Docker tooling, artifacts, or target execution support. Report static findings separately from checks that were not run.

# Boundaries

The workflow ends at local image verification. Registry publication, image archives, deployment, HTTP checks, and live CAS access require their own workflows.

# Local references

- [Linux build and verification](references/linux.md) covers the Linux build entry points, preflight checks, and local verification.
- [Troubleshooting](references/troubleshooting.md) maps observable errors to evidence and the next diagnostic step.
- [Worked examples](examples.md) shows how platform and dependency evidence affect three Linux recipes.
