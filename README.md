# Mechanical Machine Design

**Version 6.0.0** · [First study](#first-study) · [Documentation](docs/index.md) · [Skill instructions](SKILL.md) · [Verification runs](https://github.com/kunalmalvi/mechanical-machine-design/actions/workflows/verification.yml) · [Changes](CHANGELOG.md)

Design and review components, mechanisms and complete machines. Start with the required function, interfaces, loads and acceptance criteria. Compare candidate designs, keep the reasons for rejection and trace the selected configuration to the source files and calculations.

Use the [AI skill](SKILL.md) to organize and carry out engineering work, or run the Python tools directly. Neither path requires a specific machine family. Eight studies illustrate methods that can be adapted to other products. Each built-in solver has a defined range of application.

## First study

Use a fresh checkout and a POSIX shell on Linux x86-64 with Python 3.12. This exercise sizes the thermal conductance of an enclosure for two ambient conditions. It uses the core environment.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python scripts/machine.py doctor
python scripts/machine.py run assets/cases/design-thermal.json runs/heat-01
python scripts/machine.py verify assets/cases/design-thermal.json runs/heat-01
```

Expect **D0003** with **2 W/K** conductance. The governing peak is approximately **75.09 °C** against a **76 °C** model limit. Open `runs/heat-01/report.html` and inspect `requirements.csv` for both conditions. Each new calculation needs a fresh directory. The `verify` command checks stored evidence without solving the model again.

For controlled decisions, freeze a contract before solving and retain the manifest digest independently. See [operating instructions and exit codes](references/operations.md) for a complete handoff example and a deliberate rejection.

## Choose a workflow

| Goal | Start with | Review before handoff |
| --- | --- | --- |
| Design or revise an assembly | [General design](references/general-design.md) and [case schema](assets/schemas/design.schema.json) | Load coverage, objective order, rejected options and missing physics |
| Generate geometry and shop documents | [CAD](references/cad.md) and [manufacturing](references/manufacturing.md) | Reopened exports, interfaces, tolerances and process limits |
| Assess motion, structures, heat or flow | [Machine elements](references/systems.md) and [analysis](references/analysis.md) | Estimates, boundary conditions, convergence and correlation |
| Review production, reliability, cost and use | [DfX](references/dfx.md) and [calculations](references/dfx-tools.md) | Supplier data, failure modes, service, safety, security and usability |
| Evaluate controls and electronics | [PLC](references/plc.md) and [external tools](references/toolchain.md) | Offline traces, I/O, fault response and target-specific validation |
| Examine drawings, PDFs or test recordings | [Inspection](references/inspection.md) | Revision, calibration, measurement uncertainty and missing observations |
| Coordinate a complete system | [Project reviews](references/project.md) and [evidence identity](references/evidence-identity.md) | Seven reviews from requirements through assembly and acceptance |

## Deploy and maintain

- [Install](docs/installation.md) the core or engineering environment and verify the tools available.
- [Run worked examples](docs/recipes.md) for tolerances, geometry, flow and catalogue selection.
- [Trace the architecture](docs/architecture.md) from a case to a reviewed decision.
- [Deploy or recover](docs/release.md) using verified archives, migration and rollback procedures.
- [Contribute](CONTRIBUTING.md) or [report a security concern privately](SECURITY.md).

The software supports **offline engineering decisions**. Passing a check applies to the declared model and supplied evidence. A responsible engineer still needs to assess physical tests, site conditions, relevant standards and authorization for fabrication or operation. Keep confidential project inputs and live controller credentials outside this repository.
