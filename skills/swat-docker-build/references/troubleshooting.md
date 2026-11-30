# Troubleshooting SWAT Docker builds and imports

Start with the error from the failed step. Keep the selected target and the exact image ID for checks against a built image.

## Build

### Wheel platform mismatch

- **Search for** `is not a supported wheel on this platform`.
- **Check the evidence** Compare the selected wheel's Python, ABI, and platform tags with the interpreter and target OS and architecture in the install stage. Check the selected lock entry or direct artifact URL. A Linux marker by itself does not distinguish architectures.
- **Next step** Use the matching artifact through the project's existing lock and install process, including its required hashes. If no compatible artifact can be verified, report the missing combination before retrying.

## Image inspection

### Execution format error

- **Search for** `exec format error` in the failing build or container command.
- **Check the evidence** Compare the requested target and the builder's declared platform or inspected image OS and architecture. Check builder or emulation support and identify the exact executable from the failing `RUN` or container entry point. If the platform matches, check that executable's format and any script interpreter declaration.
- **Next step** Correct the evidenced platform, builder support, executable or interpreter selection, then retry the failed step. Confirm the resulting image platform before continuing to import.

## Offline import

### SWAT module missing

- **Search for** `ModuleNotFoundError: No module named 'swat'`.
- **Check the evidence** Confirm the inspected image ID and final-stage Python executable or virtual environment. Trace the locked install and, for multi-stage builds, what was copied to the final image.
- **Next step** Select the project's intended Python if it already contains SWAT. If the final image lacks the dependency, fix the install or copy through the existing recipe, then inspect and smoke-test the resulting image.

### Shared library missing

- **Search for** `cannot open shared object file` and preserve the named `.so` and complete loader error.
- **Check the evidence** Review which SWAT artifact was installed, the final base image and native dependencies in the build and final stages. Identify which package or artifact should provide the named library for the target platform.
- **Next step** Address the verified dependency or loader-path problem in the final image using the project's package and base-image evidence. Inspect and smoke-test the resulting image.
