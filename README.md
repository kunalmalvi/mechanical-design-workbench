# ![Mechanical Design Workbench](docs/workbench.svg)

[![Engineering verification](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/verification.yml/badge.svg?branch=main)](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/verification.yml) · [MIT license](LICENSE) · [Python 3.12](docs/installation.md) · [Release notes](CHANGELOG.md)

**Bring an idea, a drawing or a problem you want to solve.** Mechanical Design Workbench gives an AI agent the instructions and tools to design parts and machines, run calculations, compare options and show you the evidence. You can also run the Python tools yourself.

**[Try live examples](https://kunalmalvi.github.io/mechanical-design-workbench/)** · **[Download v6.2.0](https://github.com/kunalmalvi/mechanical-design-workbench/releases/tag/v6.2.0)** · [Use with an AI agent](#use-with-an-ai-agent) · [Run with Docker](#run-with-docker) · [Try Python](#quick-start)

## What would you like to do?

| Start with a question | What you can get back |
| --- | --- |
| **“Can we build this?”** | A design brief, alternative concepts, editable models and a list of missing information. |
| **“Will it fit, move and hold up?”** | Clearance and motion checks, strength calculations and a comparison of the conditions that matter most. |
| **“Why is it getting hot, vibrating or failing?”** | A review of drawings, simulation results or test footage, likely causes and a test to tell them apart. |
| **“Can we make it simpler or less expensive?”** | Options compared by material use, part count, manufacturing effort, cost and service access. |
| **“What happens if a sensor or actuator fails?”** | Offline control tests, expected responses and a record of what still needs checking on the actual equipment. |
| **“What changed, and is it ready for review?”** | A comparison between revisions, a parts list, supporting files and unresolved risks. |

Start with a single question or work through a complete system. The [design guide](references/general-design.md) explains how to choose or build a model for a new problem.

## Use with an AI agent

**Want your agent to run and check a study?** [Connect the local MCP server](docs/agents.md#connect-the-local-tool-server) to Codex, Claude Code, Cursor or VS Code with Copilot. Your project controls which inputs can run. Ask the agent to compare revisions, explain failed candidates and show the original evidence.

**Upgrading from 6.1?** [Preserve your project’s existing skill](docs/agents.md#migrate-from-61) before installing the renamed folder.

**Already have a skills directory?** Download the [portable skill ZIP](https://github.com/kunalmalvi/mechanical-design-workbench/releases/download/v6.2.0/mechanical-design-workbench-skill-6.2.0.zip) and extract it there. For the installer, tests and handbook, choose the [full source ZIP](https://github.com/kunalmalvi/mechanical-design-workbench/releases/download/v6.2.0/mechanical-design-workbench-source-6.2.0.zip). [Check your downloads](docs/release.md#download-a-release) before use.

**Working in this repository?** Open it in a coding agent with file and terminal access. Follow [setup](docs/installation.md), then ask the agent to use [SKILL.md](SKILL.md). The repository includes [AGENTS.md](AGENTS.md) and [Claude Code instructions](CLAUDE.md).

**Working in your own project?** From a checkout of this repository, replace the path below with your existing project directory. Choose one command.

```bash
# Codex
python3.12 tools/install_skill.py --project /path/to/project --harness codex

# Claude Code
python3.12 tools/install_skill.py --project /path/to/project --harness claude

# Cursor
python3.12 tools/install_skill.py --project /path/to/project --harness cursor

# GitHub Copilot
python3.12 tools/install_skill.py --project /path/to/project --harness copilot
```

The installer copies the skill into your project and preserves existing customizations by stopping on differences. [Set up the runtime and verify the installation](docs/agents.md). The agent needs the relevant libraries and tools to perform the work.

### Give your agent a starting point

Paste this request alongside a design brief or files you want reviewed.

```text
Use mechanical-design-workbench to help me improve this design.
Start by explaining what it must do and what we can change.
Identify any missing information that could change the decision.
Compare practical options under the same conditions. Run the relevant
checks and independently verify the most important result.
Show me what you recommend, why other options fell short, and what
still needs testing. Include the editable files and how to rerun the work.
```

No project files yet? [Try a complete example prompt](docs/agents.md#give-the-agent-a-useful-brief). If no option meets the requirements, the agent should explain why and keep the failed trials for review.

## Run with Docker

Explore the [example studies](#example-studies) without setting up Python. This command lists the available cases.

```bash
docker run --rm --network none ghcr.io/kunalmalvi/mechanical-design-workbench:6.2.0 examples
```

[Run a study and save the report](docs/release.md#run-the-container) · [View the package](https://github.com/kunalmalvi/mechanical-design-workbench/pkgs/container/mechanical-design-workbench)

The image includes the core numerical tools for Linux x86-64. For CAD, finite element analysis and PLC compilation, follow the [engineering setup](docs/installation.md).

## Quick start

Try the Python tools on Linux x86-64 with Python 3.12. This example compares five cooling options without requiring an AI account or a CAD installation.

```bash
git clone https://github.com/kunalmalvi/mechanical-design-workbench.git
cd mechanical-design-workbench
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install --require-hashes -r requirements.lock
python -m pip check
python scripts/machine.py doctor
python scripts/machine.py run assets/cases/design-thermal.json runs/heat-01 --details
python scripts/machine.py verify assets/cases/design-thermal.json runs/heat-01 --details
```

Open **`runs/heat-01/report.html`** to see the comparison. The third option is the smallest that keeps the predicted temperature under the limit in both environments.

<details>
<summary><strong>Read the evidence or connect an automated workflow</strong></summary>

The third option, `D0003`, reaches **75.09 °C** against a **76 °C** limit in the hotter environment. The next smaller option reaches **84.35 °C**.

- `candidates.csv` records each option and the reasons for rejection.
- `requirements.csv` gives the values, limits and margins for each condition.
- `manifest.json` records file hashes, solver identity and runtime information.

Use a fresh output directory for each calculation. The `--details` option returns JSON with the governing conditions, margins, rejection examples and file paths. The `verify` command checks the saved evidence without solving the physics again. See [agent integration](docs/agents.md#integrate-with-an-automated-runner) for a working Python example and [operations](references/operations.md) for controlled reviews.

</details>

## What comes back from a study?

A [recorded study](references/workspace.md) keeps the original inputs, every trial, the chosen option and the checks behind it together. Open `index.html` in the run folder to see the governing loads, independent comparisons and unresolved questions.

| Start here | What the tool produces |
| --- | --- |
| [Engineering brief](references/workspace.md#start-a-study) | Candidate disciplines, quantities tied to source text and missing assumptions to review |
| [Manufacturing example](assets/cases/design-panel.json) | Checked STEP model, parts list, general arrangement, dimensioned drawing, DXF, tolerance stack, cost and DFMEA register |
| [Design revision](references/workspace.md#revisions-and-independent-evidence) | Changes to inputs, selected parameters, margins, load cases and review holds |

[Browse the engineering handbook](docs/index.md) · [Verify signed downloads](docs/release.md#verify-signed-provenance)

## Example studies

Choose a case to explore. Run `python scripts/machine.py examples` to list the inputs. Use [engineering setup](docs/installation.md#engineering) for CAD, meshing, drawing and compiled control tests.

| Study | Engineering question | Profile |
| --- | --- | --- |
| [Enclosure cooling](assets/cases/design-thermal.json) | Which conductance meets the temperature limit over a repeating duty cycle? | Core |
| [Cooling passage](assets/cases/design-channel.json) | Does the flow solution converge toward the analytical result? | Core |
| [Isolation mount](assets/cases/design-isolator.json) | Which stiffness works for both supported masses? | Core |
| [Inspection cover](assets/cases/design-panel.json) | What is the largest opening that retains the minimum web between holes? | Engineering |
| [Pin and bush](assets/cases/design-fit.json) | Will the fit stay inside both clearance limits at the tolerance extremes? | Engineering |
| [Axial link](assets/cases/design-link.json) | Does the finite-element stress agree with the hand calculation on the exported geometry? | Engineering |
| [Cam feeder](assets/cases/design-cam.json) | Which radius meets pressure-angle, curvature and contact checks at both speeds? | Engineering |
| [Return actuator](assets/cases/design-actuator.json) | How does compiled PLC logic respond when supply or permission is lost? | Engineering |
| [Two-roll stand](assets/cases/design-stand.json) | Which combination meets deflection, drive and assembly constraints? | Engineering |

To run another study, replace `assets/cases/design-thermal.json` in the quick start with the linked input path. Give the new run a fresh directory and use the same paths when verifying it.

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

The [verification workflow](https://github.com/kunalmalvi/mechanical-design-workbench/blob/main/.github/workflows/verification.yml) checks the documentation, dependencies and example inputs, runs the core suite offline and requires every engineering test to pass. It rebuilds both distributions, compares the archives and runs the cooling example from each extracted copy. See [the test plan](tools/test-plan.txt) and [release guide](docs/release.md).

> [!IMPORTANT]
> Results apply to the declared model and inputs. Review assumptions, uncertainty, physical tests and applicable standards before fabrication or operation. Keep PLC tests offline. External solvers and vendor tools require separate installation and qualification.

## Contributing and license

A useful contribution starts with a reproducible engineering question. Include units, an independent reference and an acceptance tolerance. See [contributing](CONTRIBUTING.md), [architecture](docs/architecture.md) and the [case schema](assets/schemas/design.schema.json). Use the [private reporting process](SECURITY.md) for sensitive issues.

The project’s original code, documentation and examples are available under the [MIT License](LICENSE). Third-party tools, datasets, standards and supplier material retain their own terms. See [design references](references/manufacturing.md#design-references) for related work.
