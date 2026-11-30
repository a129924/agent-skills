# Linux build and verification

Use this workflow when the target image OS is Linux. Establish the CPU architecture independently. Native builds and cross-platform builds must both produce and run the intended image. Before building or verifying, confirm the effective Docker context points to the intended local daemon.

## Build a local image

1. Identify the intended Dockerfile, selected Compose service or build target, context, and build arguments from the project's existing entry point. Check `.dockerignore` for the required lockfiles and vendored artifacts. Keep runtime credentials and local configuration out of the build context and image.
2. Reconcile the target architecture from the build command, Compose platform, Dockerfile and base image, and dependency artifacts. Check that Python, its ABI, and SWAT's supported tags or artifact metadata match. If no target is explicit, confirm what the selected builder and recipe will produce before building. A Linux-only dependency condition does not identify a CPU architecture.
3. Use the project's pinned install and lock mechanism. Check hashes where the project requires them. Include native libraries and any copied virtual environment in the final stage when the chosen package requires them. A single-stage recipe and a multi-stage recipe can both satisfy this check.
4. When the requested task includes a build and the required tools and dependencies are available, use the established entry point and produce a locally inspectable image. Identify its local reference for verification. For a [wheel rejected during installation](troubleshooting.md#wheel-platform-mismatch) or an [execution format error during a build step](troubleshooting.md#execution-format-error), check the corresponding evidence before retrying.

## Verify an existing image or the build result

1. Resolve the local reference with `docker image inspect` and record the full image ID, OS, and architecture. Compare the platform with the requested target. An architecture mismatch invalidates verification for that target even if the image could run on this host. For an [execution format error](troubleshooting.md#execution-format-error), check both the image and the program that Docker tried to start.
2. Identify the Python executable actually used in the final image from the recipe, runtime entry point or trusted image documentation. Run the smoke test with that executable as the entry point and the inspected image ID. Substitute the resolved values in this example. The default service and its credentials or mounts are unnecessary for this check.

   ```sh
   docker image inspect --format '{{.Id}} {{.Os}} {{.Architecture}}' IMAGE_REFERENCE
   docker run --rm --network none --pull=never --entrypoint /path/to/image/python IMAGE_ID \
     -c 'import swat; print(swat.__version__)'
   ```

3. Compare the reported SWAT version with the expected version when provided. Confirm a REST-only or binary variant only from evidence tied to this image ID, such as a build record identifying the selected artifact or identifiable package metadata in the image. A lockfile without a link to the inspected image, import success, and version output leave the variant unconfirmed.
4. If the smoke test fails, distinguish [SWAT missing from the selected Python](troubleshooting.md#swat-module-missing), a [missing shared library](troubleshooting.md#shared-library-missing), and an [execution format error](troubleshooting.md#execution-format-error). Record the failed command, image ID and specific evidence needed for the next step. An offline smoke test verifies import and version. Live connections require a separate test.
