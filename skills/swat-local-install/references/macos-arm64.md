# macOS Apple Silicon

## Confirm the project and environment

1. Locate the uv project root and its current `uv.lock`. Read `project.requires-python`, any project Python selection such as `.python-version`, and the SWAT dependency and platform markers. Identify the applicable locked `swat` entry, version and source for Darwin and the selected interpreter, including any declared group or extra that selects SWAT. If the project configuration and lock disagree, report the two values and stop before changing the environment.
2. Select the project's dedicated venv, typically its own `.venv`. Confirm the physical directory belongs to this project, including symlink resolution. A fresh destination must be absent. For an existing destination, check `pyvenv.cfg` and invoke its `bin/python`. Require `sys.prefix` to resolve to the target venv and differ from `sys.base_prefix`. Resolve ambiguity before using any environment override.
3. Check the selected Python with `-I -B -c 'import platform, sys; print(sys.executable, platform.python_version(), platform.machine(), sys.prefix, sys.base_prefix)'`. For this route it must run natively as `arm64` and satisfy the project's Python constraints. For fresh installation, select an already installed base interpreter.
4. Confirm the locked artifact is the SAS SWAT pure-Python source distribution. The SAS documentation describes this distribution as providing the Python REST path. Determine compatibility from the declared URL or source metadata and project resolver evidence. If no compatible locked artifact can be established, preserve the project settings and report the gap. [SAS SWAT installation](https://github.com/sassoftware/python-swat#installation)

## Sync the locked dependencies

In the commands below, `project_root`, `target_venv` and `base_python` are the absolute paths confirmed in preflight. Use the project's declared dependency selection consistently across preflight and sync. For projects that select SWAT by default, the commands are:

**Fresh environment**

```sh
cd "$project_root" &&
UV_PROJECT_ENVIRONMENT="$target_venv" uv sync \
  --locked --no-python-downloads --python "$base_python" --dry-run
```

Require a successful dry run resolving to the selected Python and target. Recheck that the destination is absent, including a dangling symlink, immediately before running the same command without `--dry-run` to install. A project that excludes development dependencies can pass `--no-dev` in both commands when SWAT is still selected.

**Existing environment**

```sh
cd "$project_root" &&
UV_PROJECT_ENVIRONMENT="$target_venv" uv sync \
  --locked --no-python-downloads --python "$target_venv/bin/python" \
  --inexact --dry-run
```

If the dry run confirms the intended environment and interpreter, with only changes required by the selected locked dependencies, reconfirm the environment and interpreter paths, then repeat with the same arguments and remove `--dry-run`. Stop if uv would create, remove or replace the environment, change its interpreter, or make unexpected dependency changes. For a verify-only request, proceed directly to the offline check once the venv has been identified.

The `UV_PROJECT_ENVIRONMENT` assignment is scoped to that command. The selected venv is the sync destination regardless of shell activation. [uv project environment path](https://docs.astral.sh/uv/concepts/projects/config/#project-environment-path) · [uv sync](https://docs.astral.sh/uv/reference/cli/#uv-sync)

## Verify offline with the selected Python

Set `expected_version` to the applicable lock value. Invoke the venv interpreter directly. This probe does not contact CAS.

```sh
"$target_venv/bin/python" -I -B - "$target_venv" "$expected_version" <<'PY'
from importlib.metadata import distribution
from pathlib import Path
import platform
import sys

venv = Path(sys.argv[1]).resolve()
expected = sys.argv[2]
prefix = Path(sys.prefix).resolve()
arch = platform.machine()
print(f"python={sys.executable} version={platform.python_version()} arch={arch}")
print(f"prefix={prefix} base_prefix={sys.base_prefix}")
if prefix != venv or prefix == Path(sys.base_prefix).resolve() or arch != "arm64":
    raise SystemExit("The interpreter does not match the selected macOS arm64 venv.")

import swat

package = distribution("swat")
module_path = Path(swat.__file__).resolve()
package_root = Path(package.locate_file("")).resolve()
observed = getattr(swat, "__version__", None)
print(f"swat={observed} distribution={package.version} file={module_path}")
if venv not in module_path.parents or not (
    package_root == venv or venv in package_root.parents
):
    raise SystemExit("SWAT came from outside the selected virtual environment.")
if observed != expected or package.version != expected:
    raise SystemExit(f"SWAT version mismatch. Expected {expected}.")
PY
```

Record the locked source and the actual sync output when available. For an existing installation, installed distribution metadata such as `direct_url.json` can provide source evidence. When provenance is needed but unavailable, report the observed import and version separately from the unverified source. Follow [troubleshooting](troubleshooting.md) on failure.
