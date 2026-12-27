# Mechanical Machine Design

A general mechanical engineering skill for individual components, unfamiliar mechanisms, custom machines and complete production systems. Define the function, design variables, interfaces, load cases and acceptance criteria for each project. Use the examples to learn the workflow, then build the actual model for your application.

Start with [SKILL.md](SKILL.md) for the workflow, [project records](references/project.md) for the seven design reviews or [toolchain setup](references/toolchain.md) to configure external tools. The skill is rooted in this directory. Keep `agents/`, `assets/`, `references/` and `scripts/` together when installing it in a skill-aware environment.

## V5 · Run a design study

Read the [general engineering workflow](references/general-design.md) for the input format, supported solvers, CAD features, revision comparison and test correlation. Start with the core environment described below.

```bash
mkdir -p runs
python scripts/design.py assets/cases/design-thermal.json runs/heat
python scripts/design.py assets/cases/design-isolator.json runs/mount
python scripts/design.py assets/cases/design-channel.json runs/channel
```

Open report.html in the chosen output folder. Review candidates.csv and the load cases behind each failure. Use a new output folder for the next revision. The input order defines the baseline. The solver checks permitted alternatives across all defined loads and ranks them by the worst value for each objective. Downstream checks can reject the leading candidate and advance to the next one. No constraint is relaxed automatically.

The engineering environment adds editable assemblies, precise cut profiles, numerical elasticity and offline commissioning. The following studies use the same engine.

```bash
python scripts/design.py assets/cases/design-fit.json runs/fit
python scripts/design.py assets/cases/design-link.json runs/link
python scripts/design.py assets/cases/design-cam.json runs/feeder
python scripts/design.py assets/cases/design-actuator.json runs/axis
python scripts/design.py assets/cases/design-stand.json runs/stand
```

Read selected.folder in result.json. When present, inspect assembly/viewer.html, assembly/assembly.step, the located parts, measured mates and article quantities. The validation directory retains solver inputs and numerical results. Use case.json, manifest.json and the original dependencies to establish traceability. A triaged or screened option remains pending unless its applicable checks have actually run. No numerical result authorizes fabrication or field commissioning.

The compact mill study below is retained for compatibility. The larger roll-stand study exercises the same machinery-independent design workflow as the actuator, thermal and structural examples. It includes illustrative equipment envelopes and a sourced [SKF bearing record](assets/cases/design-sources.json). Treat the exercise costs as assumptions.

## Revision and configuration checks

Numeric project approvals require a reviewed evidence contract. A matching measurement from another part, solver, machine, revision or configuration cannot satisfy the check. Earlier unbound numeric approvals are marked stale. Standalone runs remain available. Read [evidence identity and migration](references/evidence-identity.md) before starting a controlled review.

## Explore the mill design study

Use the engineering environment below. The example evaluates six catalogue combinations, retains the reasons for rejection, generates the selected roll and bearing geometry and verifies the installed gap. It uses illustrative loads and prices. Run these commands from a fresh checkout.

```bash
mkdir -p runs
python scripts/mill.py assets/cases/mill.json runs/mill
python scripts/wireline.py assets/cases/wireline.json runs/wireline
```

Open runs/mill/viewer.html locally in a WebGL 2 browser. Inspect the exploded view, hide parts and compare the fitted assembly with assembly.step. Read alternatives.csv to understand why an option was rejected. The roll bodies and ring envelopes represent a subsystem. Detailed bearings, chocks, frames, drives and safeguards require further engineering.

The [machine studies guide](references/machine-studies.md) includes tested input files for swept clearance, MuJoCo, CalculiX contact, bolt preload, an offline PLC fault matrix, stock removal, forming and gyroid sections. It also documents Blender rendering, engineering change review and measured vibration analysis.

## First run

Use Python 3.12 in a clean environment. Run these commands from the repository root in a POSIX shell.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python -m unittest discover -s tests -v
python scripts/project.py topics
```

On Windows, create the environment with `py -3.12 -m venv .venv` and activate it in PowerShell using `.\.venv\Scripts\Activate.ps1`. The reference platform for both locked profiles is Linux x86-64.

| Profile | Set up | What to expect |
| --- | --- | --- |
| Core | Use the commands above, or build the container below | Numerical, file, quality, DfX and project checks. Tests requiring unavailable tools are explicitly skipped. |
| Engineering | Use `engineering.lock` in a fresh environment. Install CalculiX, native graphics libraries, a C compiler and MatIEC with its matching library. | The full automated suite also checks geometry, meshes, optimization, structural response and compiled control logic. |
| Project tools | Follow the [installation notes](references/toolchain.md) and run tool discovery. | Separate installations for native CAD, open-source or vendor PLC tools, PCB, firmware, CFD, media review and other integrations. Check versions and outputs on the target system. |

Build the core image with package downloads enabled. Its test process runs as a non-root user with the network disabled.

```bash
docker build -t machine-core .
docker run --rm --network none machine-core
```

The [verification workflow](https://github.com/kunalmalvi/mechanical-machine-design/actions/workflows/verification.yml) runs both profiles on pull requests and pushes to main. It rejects skipped or missing tests in the engineering profile. To change dependencies, edit the direct requirements in `requirements.txt` or `engineering.in`, regenerate both lock files with `uv pip compile --python-version 3.12 --generate-hashes` and the corresponding input and output names, then review the diff and run both suites in clean environments.

## Check a machined plate and a flat panel

Use the engineering environment. The examples are editable inputs. Run the following once from a fresh checkout, choosing a new directory for subsequent runs.

```bash
S="$PWD"
cp -R assets/cases runs-plate
(
  cd runs-plate
  python "$S/scripts/plate.py" locator.json runs/locator
  python "$S/scripts/plate.py" panel.json runs/panel
  python "$S/scripts/cutcheck.py" panel_audit.json runs/inspection
)
```

Open the generated detail.pdf and holes.csv in each part folder. Check the numeric rule results and basis. The CNC example exercises blind holes and counterbores. The flat panel produces a DXF, which the checker reads back as exact curves, extrudes and compares against STEP. A displaced bore can pass area and count checks while breaking an assembly interface. The [manufacturing guide](references/manufacturing.md) covers supported geometry, process limits and diagnostic examples.

When evaluating a supplier change, keep the approved case fixed and point step at the proposed part. Compare its actual cut file to the original reference independently. A failure requires review. A completed calculation does not grant manufacturing approval.

## Run a mesh refinement study

```bash
mkdir -p runs
python scripts/convergence.py assets/cases/flow.json runs/flow-01
cat runs/flow-01/result.json
```

This core example solves a fully developed channel flow at three grid resolutions and compares bulk velocity against 0.0125 m/s. Check each change and the final reference error in the history. A successful process exit alone does not mean the model met its limits. See the [verification guide](references/verification.md) for additional cases, expected failures, optional tools and the limits of each method.

## Try a tolerance stack

The example uses dimensions in millimetres. It checks the worst-case **diametral clearance** of a bore and pin.

```bash
mkdir -p runs
cat > runs/fit.json <<'JSON'
{
  "terms": [
    {"name":"bore","coefficient":1,"nominal_mm":10.08,"lower_mm":10.06,"upper_mm":10.10},
    {"name":"pin","coefficient":-1,"nominal_mm":10,"lower_mm":9.99,"upper_mm":10.01}
  ],
  "limits_mm":[0.04,0.12]
}
JSON
python scripts/stack.py runs/fit.json runs/fit-01
cat runs/fit-01/result.json
```

Expect 0.08 mm nominal clearance and 0.05–0.11 mm worst-case clearance. Choose a fresh output directory for every run. The runners preserve the input, result and checksums. Inspect the engineering criteria and warnings before accepting a result.

## Workflows

| Work | Entry points |
| --- | --- |
| Process loads, cams, forming and motion | [Industrial processes](references/industrial.md) · [Drives and machine elements](references/systems.md) |
| Parametric solids, STEP, interference and drawings | [CAD and mechanisms](references/cad.md) |
| Plate features, machining and cut rules, DXF, STL and remeshed FEA faces | [Manufacturing geometry](references/manufacturing.md) |
| Structural, modal, thermal and fluid analysis | [Analysis methods](references/analysis.md) |
| Materials, tolerances, capability and DFMEA | [Design review](references/design.md) |
| Manufacturing, assembly, reliability, cost, service, safety, security and usability | [Design for X](references/dfx.md) · [Calculations and cases](references/dfx-tools.md) |
| PLC I/O, Structured Text, PLCopen XML and scan comparisons | [Offline PLC workflows](references/plc.md) |
| PCB, circuit simulation, firmware and virtual hardware | [External tools](references/toolchain.md) |
| Motion clearance, optimization, quality, production, PLC co-simulation and lifecycle records | [Benchmarks and use cases](references/verification.md) |
| Drawing, PDF and test-video evidence | [Inspection](references/inspection.md) |

## Review boundaries

Keep confidential project inputs, machine credentials, vendor packages and generated production files outside version control. The examples use numerical test inputs. A software regression test cannot establish machine safety, field reliability, regulatory compliance or authorization to manufacture. Keep controller testing offline and obtain appropriate engineering review before physical work.
