# Mechanical Machine Design

An engineering skill for moving from a machine specification to editable models, calculations, offline automation tests and traceable design reviews.

Start with [SKILL.md](SKILL.md) for the workflow, [project records](references/project.md) for the seven design reviews or [toolchain setup](references/toolchain.md) to configure external tools. The skill is rooted in this directory. Keep `agents/`, `assets/`, `references/` and `scripts/` together when installing it in a skill-aware environment.

## First run

Use Python 3.11 or later. From the repository root in a POSIX shell:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/project.py topics
```

On Windows, create the environment with `py -m venv .venv` and activate it in PowerShell using `.\.venv\Scripts\Activate.ps1`. The numerical requirements cover the regression suite. CAD, meshing, circuit analysis, media inspection and compilation have separate dependencies. Use the [installation notes](references/toolchain.md) and run tool discovery in the environment where you plan to work.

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
| Structural, modal, thermal and fluid analysis | [Analysis methods](references/analysis.md) |
| Materials, tolerances, capability and DFMEA | [Design review](references/design.md) |
| Manufacturing, assembly, reliability, cost, service, safety, security and usability | [Design for X](references/dfx.md) · [Calculations and cases](references/dfx-tools.md) |
| PLC I/O, Structured Text, PLCopen XML and scan comparisons | [Offline PLC workflows](references/plc.md) |
| PCB, circuit simulation, firmware and virtual hardware | [External tools](references/toolchain.md) |
| Drawing, PDF and test-video evidence | [Inspection](references/inspection.md) |

## Review boundaries

Keep confidential project inputs, machine credentials, vendor packages and generated production files outside version control. The examples use numerical test inputs. A software regression test cannot establish machine safety, field reliability, regulatory compliance or authorization to manufacture. Keep controller testing offline and obtain appropriate engineering review before physical work.
