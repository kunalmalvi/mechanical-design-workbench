# ![Mechanical Design Workbench](docs/workbench.svg)

[![Engineering verification](https://github.com/kunalmalvi/mechanical-machine-design/actions/workflows/verification.yml/badge.svg?branch=main)](https://github.com/kunalmalvi/mechanical-machine-design/actions/workflows/verification.yml) · [MIT license](LICENSE) · [Python 3.12](docs/installation.md) · [What’s new in 6.0](CHANGELOG.md)

**Mechanical Design Workbench** is an open-source AI skill and Python toolkit for mechanical engineering. Define what a design must do, compare alternatives across load cases and trace the final choice back to the calculations, CAD files and rejected options.

[Quick start](#quick-start) · [Use the AI skill](#use-the-ai-skill) · [Example studies](#example-studies) · [Engineering handbook](docs/index.md) · [Contribute](CONTRIBUTING.md)

## What difference can 2 mm make?

The [two-roll stand](assets/cases/design-stand.json) shown above starts with a 150 mm bearing span. The model predicts too much roll deflection. How little can the span change while meeting a **45 µm** limit?

The study compares 44 combinations of span, bearing and drive. These three use the same bearing and drive.

| Bearing span | Predicted worst-case deflection | Result |
| ---: | ---: | --- |
| 150 mm | 46.65 µm | Rejected |
| 149 mm | 45.72 µm | Rejected |
| **148 mm** | **44.81 µm** | **Selected · D0009** |

Only **0.19 µm** of predicted margin remains. That is a reason to examine uncertainty, bearing support and measured deflection before committing to hardware. The study preserves the rejected trials and generates a 31-solid STEP assembly, part records and an interactive viewer for the selected configuration.

*The header is an exploded view of the selected STEP components. The entry and exit panels are hidden for clarity. The case uses illustrative loads, costs and component envelopes.*

## Quick start

Start with an enclosure cooling problem. The core environment runs this study without a CAD installation or an AI account. Use Python 3.12 on Linux x86-64 or see [installation and other platforms](docs/installation.md).

```bash
git clone https://github.com/kunalmalvi/mechanical-machine-design.git
cd mechanical-machine-design
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python scripts/machine.py doctor
python scripts/machine.py run assets/cases/design-thermal.json runs/heat-01
python scripts/machine.py verify assets/cases/design-thermal.json runs/heat-01
```

Open **`runs/heat-01/report.html`**. Of five options, **D0003** is the smallest conductance that meets the limit in both ambient conditions. At **2 W/K**, the predicted peak is **75.09 °C** against a **76 °C** limit.

- `candidates.csv` explains why each option passed screening or was rejected.
- `requirements.csv` gives the measured or calculated values, limits and margins for each load.
- `manifest.json` records file hashes, solver identity and runtime information.

Use a new directory for each calculation. The `verify` command checks the saved evidence without solving the physics again. For a controlled design review, [freeze a contract before solving](references/operations.md).

## Use the AI skill

Open [SKILL.md](SKILL.md) in a compatible coding agent. Keep `scripts/`, `references/`, `assets/` and `agents/` together with it. Install the runtime for your task using the [setup guide](docs/installation.md). The skill name is `mechanical-machine-design`.

Try a request with a measurable acceptance criterion.

> Use the enclosure example. Keep the five conductance options and both ambient conditions, but lower the maximum temperature to 70 °C. Save a new case, run it, verify the result and explain why the previous choice fails. Show the governing condition and the remaining margin.

For your own project, supply the interfaces, loads, duty cycle, allowable changes and evidence behind each limit. The [general design guide](references/general-design.md) covers unfamiliar mechanisms, custom physics and independent checks.

## Example studies

Run `python scripts/machine.py examples` to list the cases. Choose the [engineering profile](docs/installation.md#engineering) for CAD, meshing, drawing and compiled PLC examples.

| Study | Engineering question | Profile |
| --- | --- | --- |
| [Enclosure cooling](assets/cases/design-thermal.json) | Which conductance meets the temperature limit over a repeating duty cycle? | Core |
| [Cooling passage](assets/cases/design-channel.json) | Does the flow solution converge toward the analytical result? | Core |
| [Isolation mount](assets/cases/design-isolator.json) | Which stiffness works for both supported masses? | Core |
| [Pin and bush](assets/cases/design-fit.json) | Will the fit stay inside both clearance limits at the tolerance extremes? | Engineering |
| [Axial link](assets/cases/design-link.json) | Does the finite-element stress agree with the hand calculation on the exported geometry? | Engineering |
| [Cam feeder](assets/cases/design-cam.json) | Which radius meets pressure-angle, curvature and contact checks at both speeds? | Engineering |
| [Return actuator](assets/cases/design-actuator.json) | How does compiled PLC logic respond when supply or permission is lost? | Engineering |
| [Two-roll stand](assets/cases/design-stand.json) | Which combination meets deflection, drive and assembly constraints? | Engineering |

<details>
<summary><strong>Reproduce the roll-stand study</strong></summary>

From the repository root, activate the engineering environment and run the following commands.

```bash
python scripts/machine.py doctor --profile engineering
python scripts/machine.py run assets/cases/design-stand.json runs/stand-01
python scripts/machine.py verify assets/cases/design-stand.json runs/stand-01
```

Open `runs/stand-01/report.html`. Follow the assembly link to inspect the selected solids in a WebGL 2 browser. The selected folder in `result.json` points to the corresponding `assembly/assembly.step`, `assembly/articles.csv` and `assembly/viewer.html` files. Mass remains incomplete for parts without source data.

</details>

## Engineering handbook

| Work | Guides |
| --- | --- |
| Mechanisms, drives and process loads | [Machine elements](references/systems.md) · [Industrial processes](references/industrial.md) |
| Parametric CAD, STEP, DXF and drawings | [Geometry](references/cad.md) · [Manufacturing](references/manufacturing.md) · [Worked examples](docs/recipes.md) |
| FEA, CFD, thermal and dynamic response | [Analysis methods](references/analysis.md) · [Verification studies](references/verification.md) |
| Materials, tolerances, standards and DFMEA | [Design review](references/design.md) · [Drawing, PDF and video inspection](references/inspection.md) |
| Manufacturing, assembly, reliability, cost, service, safety, security and usability | [Design for X](references/dfx.md) · [Calculations](references/dfx-tools.md) |
| Offline controls, electronics and firmware | [PLC workflows](references/plc.md) · [External tools](references/toolchain.md) |
| Revisions and system handoff | [Evidence identity](references/evidence-identity.md) · [Seven project reviews](references/project.md) |

## Verification and scope

The [verification workflow](https://github.com/kunalmalvi/mechanical-machine-design/blob/main/.github/workflows/verification.yml) checks the documentation, dependencies and example inputs, runs the core suite offline and requires every engineering test to pass. It rebuilds both distributions, compares the archives and runs the cooling example from each extracted copy. See [the test plan](tools/test-plan.txt) and [release guide](docs/release.md).

> [!IMPORTANT]
> Results apply to the declared model and inputs. Review assumptions, uncertainty, physical tests and applicable standards before fabrication or operation. Keep PLC tests offline. External solvers and vendor tools require separate installation and qualification.

## Contributing and license

A useful contribution starts with a reproducible engineering question. Include units, an independent reference and an acceptance tolerance. See [contributing](CONTRIBUTING.md), [architecture](docs/architecture.md) and the [case schema](assets/schemas/design.schema.json). Use the [private reporting process](SECURITY.md) for sensitive issues.

The project’s original code, documentation and examples are available under the [MIT License](LICENSE). Third-party tools, datasets, standards and supplier material retain their own terms. See [design references](references/manufacturing.md#design-references) for related work.
