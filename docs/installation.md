# Installation and acceptance

Use a separate Python 3.12 virtual environment for each profile. Linux x86-64 is the reference platform. Run commands from the repository root in a POSIX shell. See the [verification workflow](../.github/workflows/verification.yml) for the CI build.

| Distribution | Contents | Additional requirements |
| --- | --- | --- |
| Full source | Skill, dependency locks, tests, tools, examples and guides | Python and the chosen runtime |
| Skill | Instructions, scripts, references, schema, examples, dependency locks and version inventory | Compatible runtime provisioned from the same release |
| Core container | Numerical runtime, examples and core tests | Docker with build-time dependencies available |

Install one lock directly in a fresh environment. See [pip hash checking](https://pip.pypa.io/en/stable/topics/secure-installs/). For an unavailable wheel or hash, preserve the failure and qualify a suitable build for the target platform.

## Platform coverage

The verification matrix exercises a core numerical study, its saved evidence, negative authorization, the project-local installer and the stdio client on Python 3.12 on Ubuntu, Windows and macOS. The full native CAD, FEA and PLC profile is qualified in the Ubuntu engineering job. See [run results](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/verification.yml) for the exact revision and runner images. Install the [optional tool server](agents.md#connect-the-local-tool-server) separately.

## Core

```bash
python3.12 -m venv .venv-core
. .venv-core/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python scripts/machine.py doctor --profile core
python tools/suite.py core
```

The core suite runs the cases marked `both` in the [test plan](../tools/test-plan.txt) and checks the exact set of engineering skips. The core suite assumes an isolated environment without optional tools on PATH. The container downloads packages at build time. Its test process runs as an unprivileged user with the network disabled.

```bash
docker build -t machine-core .
docker run --rm --network none machine-core
```

## Engineering

Use an approved Ubuntu 24.04 build environment. Provision the system packages below there or use equivalent libraries and compilers supplied by the administrator.

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends libglu1-mesa libgl1 libxrender1 libxext6 libxft2 libsm6 libxt6 calculix-ccx flex bison cmake g++ make curl ca-certificates
python3.12 -m venv .venv-engineering
. .venv-engineering/bin/activate
python -m pip install --require-hashes -r engineering.lock
python -m pip check
```

For offline PLC checks, build the matching MatIEC executable and runtime headers. Stop on a failed download or checksum. Retain the source and build directories and restore both environment variables for later sessions.

```bash
set -e
PLC_BUILD="$(mktemp -d)"
(
  cd "$PLC_BUILD"
  curl -fLsS --retry 3 https://codeload.github.com/beremiz/matiec/tar.gz/dd35fae5004b5c678a8e31d0afe96fd504f7166b -o matiec.tar.gz
  echo 'ff63f7cf1025621074daf1e069ec34f572ea640773e1640cab12c8c4f51b2a72  matiec.tar.gz' | sha256sum -c -
  mkdir matiec
  tar xzf matiec.tar.gz -C matiec --strip-components=1
  cmake -S matiec -B matiec-build -DBUILD_TESTING=OFF
  cmake --build matiec-build --target iec2c --parallel 2
)
export PATH="$PLC_BUILD/matiec-build/bin:$PATH"
export MATIEC_LIB="$PLC_BUILD/matiec/lib"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENMDAO_REPORTS=0 MPLBACKEND=Agg
python scripts/machine.py doctor --profile engineering
python tools/suite.py engineering
```

Every entry in the [test plan](../tools/test-plan.txt) must pass without skips. Confirm the solver distribution, native libraries and material data before applying results to a product. The engineering profile does not provision proprietary suites, physical PLC targets, OpenFOAM, FreeCAD, KiCad, ngspice or firmware toolchains. See [external tool setup](../references/toolchain.md) for the applications your job needs.

## Acceptance and other platforms

Run the [thermal example](../README.md#quick-start) and [controlled handoff exercise](../references/operations.md). Review the actual values, configuration and manifest. For an installed copy set `S` to its directory containing SKILL.md and run `python "$S/scripts/machine.py" doctor` using the same interpreter. Keep project data outside the installation.

On Windows, `py -3.12 -m venv .venv` creates a virtual environment. Activate with `.\.venv\Scripts\Activate.ps1` in PowerShell or use a qualified Linux environment. Treat Windows, macOS, other architectures and different tool versions as separate validation targets. Check path handling, locks and numerical results on each target.

## Common failures

| Symptom | First check |
| --- | --- |
| Profile mismatch | Check interpreter and `python -m pip --version`. Recreate the environment with its matching lock. |
| CAD or mesh import fails | Check graphics and X libraries and read the import error. Use the engineering profile. |
| PLC translation fails | Check `command -v iec2c`, the C compiler and the files `ieclib.txt` and `C/iec_std_lib.h` under MATIEC_LIB. |
| Unexpected core skips or passes | Inspect optional tools inherited on PATH. Repeat in the core container. |
| Existing or interrupted run | Preserve the directory and follow [recovery](release.md). |
