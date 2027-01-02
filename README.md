[![Mechanical Design Workbench — From a rough idea to a design you can check. Open the interactive workspace.](docs/media/workbench.jpg)](https://kunalmalvi.github.io/mechanical-design-workbench/)

<div align="center">

**[Open the workbench](https://kunalmalvi.github.io/mechanical-design-workbench/)**　·　**[Get the AI skill](https://kunalmalvi.github.io/mechanical-design-workbench/#install)**　·　**[Read the handbook](docs/index.md)**　·　**[Latest release](https://github.com/kunalmalvi/mechanical-design-workbench/releases/latest)**

[![Engineering verification](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/verification.yml/badge.svg?branch=main)](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/verification.yml)　[MIT license](LICENSE)　·　[Python 3.12](docs/installation.md)　·　[Signed builds](docs/release.md#verify-signed-provenance)

</div>

**What would you build if you could test your ideas before cutting the first part?**

Start with a sketch, a measurement or a question in everyday words. Mechanical Design Workbench helps you turn it into a plan, explore alternatives and see what could go wrong. With the local tools, you or your AI agent can build editable models, run simulations and check the files that come back.

## Pick a starting point

| [<img src="docs/media/design.webp" width="92" alt="">](https://kunalmalvi.github.io/mechanical-design-workbench/#design) | [<img src="docs/media/check.webp" width="92" alt="">](https://kunalmalvi.github.io/mechanical-design-workbench/#check) | [<img src="docs/media/fix.webp" width="92" alt="">](https://kunalmalvi.github.io/mechanical-design-workbench/#fix) | [<img src="docs/media/compare.webp" width="92" alt="">](https://kunalmalvi.github.io/mechanical-design-workbench/#compare) |
| :---: | :---: | :---: | :---: |
| **[Design something](https://kunalmalvi.github.io/mechanical-design-workbench/#design)** | **[Check a design](https://kunalmalvi.github.io/mechanical-design-workbench/#check)** | **[Fix a problem](https://kunalmalvi.github.io/mechanical-design-workbench/#fix)** | **[Compare options](https://kunalmalvi.github.io/mechanical-design-workbench/#compare)** |
| What should it do? | Will it fit and last? | Why did it fail? | Which choice meets my limits? |

**Try it in your browser.** No account, installation or API key required.

- [**Describe your project**](https://kunalmalvi.github.io/mechanical-design-workbench/). Choose plain language or engineering detail. Answer what you know and keep the rest as open questions.
- [**Watch a design fail and see the fix in 3D**](https://kunalmalvi.github.io/mechanical-design-workbench/#motion). Play the motion, jump to the closest point and switch between the original and revised designs.
- [**Change a number**](https://kunalmalvi.github.io/mechanical-design-workbench/#calculators). Explore weight, torque, power, speed, pressure, clearance and cost. See the formula and what happens when an input changes.
- [**See what changes the answer**](https://kunalmalvi.github.io/mechanical-design-workbench/#lab). Move a slider and see which limit matters. Try a different load, a tighter fit or a change in material thickness.
- [**Make a decision**](https://kunalmalvi.github.io/mechanical-design-workbench/#compare). Compare up to four options against your own limits. A cheaper design that fails a requirement drops out. Ties and failed searches stay visible.
- [**Take it with you**](https://kunalmalvi.github.io/mechanical-design-workbench/#plan). Add results to the plan, save a draft to reopen later or copy a brief for your AI agent.

The browser uses local calculations and English keyword suggestions. Your entries stay in the tab until you save or share them. CAD generation, simulations and file reviews run in your own engineering environment.

## Already have a STEP file?

**Can you replace a component without dismantling the whole machine?** Specify the permitted exits and tool envelopes. The workbench searches for the fewest removals, identifies obstructions and shows the reverse installation in an offline 3D report. [Try a cartridge replacement](docs/recipes.md#plan-a-cartridge-replacement) or [plan access to your own STEP assembly](references/service-plan.md).

**Check how the parts fit together.** Import a STEP assembly, select a pair of parts and isolate their mating faces. Inspect interference, engagement and clearance in the installed position. [Follow two locating pins through a tolerance check](docs/recipes.md#inspect-an-installed-assembly) or [use your own assembly](references/step-assembly.md).

**Open the part. Pick a surface. See what the model says.** Give your agent a solid and ask it to find the holes, pockets, slots, shoulders and flat faces. The [local inspection tool](references/step-features.md) creates an interactive 3D report you can open offline. Rotate the part, isolate a feature and trace its dimensions to the faces that define it.

> “Does our machining plan match this part? Check the hole count and depth, show me anything the model leaves unclear, and keep the original file unchanged.”

[Try a complete example](docs/recipes.md#inspect-a-step-part) · [Compare a machining plan](references/step-features.md#check-a-proposed-operation) · [See what needs human review](references/step-features.md#how-recognition-works)

## What can you do with the full workbench?

<table>
<tr><td width="50%" valign="top">

### Build a design you can edit

Change a dimension and regenerate the parts. Check interference through motion. Reopen the assembly and individual STEP files to see [how much clearance remains](docs/recipes.md#will-the-parts-still-fit) when size and alignment vary.

[Joint motion and redesign](references/mechanisms.md) · [Parametric CAD](references/cad.md) · [Drawings and DXF](references/manufacturing.md) · [STEP and BOM](docs/recipes.md)

</td><td width="50%" valign="top">

### Find the condition that matters

Explore force, vibration, temperature and flow. Compare predictions against hand calculations, known solutions or measurements. See which operating condition controls the result.

[Simulation methods](references/analysis.md) · [Benchmarks](references/verification.md)

</td></tr>
<tr><td valign="top">

### Learn from the options that failed

Follow the load from a gear tooth to the mounting bolts. Compare shaft sizes, bearing ratings and costs across operating conditions. See which component limits each choice.

Place a bolt pattern once. The same coordinates drill both plates, position the hardware and carry the load. [See why two assemblies that fit still fail the socket check.](docs/recipes.md#fit-the-tool-and-carry-the-load)

**Can tightening it more make things worse?** Too little preload can let the plates slip. Too much can leave too little margin for the next load reversal. [Find the range each bolt can tolerate](references/preloaded-joints.md) and see when the hardware itself needs to change.

[Size a drive](docs/recipes.md#choose-components-for-a-drive) · [Load paths](references/functional-design.md) · [Search and verification](references/operations.md)

</td><td valign="top">

### See what it takes to make and maintain

**It fits. Can you get it back out?** Cut a real keyway, clock a spline and place the retaining rings. Trace the removal path through the surrounding parts. [Inspect the section and both exits](docs/recipes.md#check-a-removable-hub).

**Will it still fit when it gets hot?** Follow each bore from the drawing to the shop floor. Combine size, position, temperature and surface form. [See the tool holder catch a raised edge](docs/recipes.md#check-a-production-fit) and inspect the measurement limits for the passing setup.

**Would you make 20 parts the same way you make 2,000?** Compare setups, tool life and scrap across entire routes. [Find when grinding overtakes turning](docs/recipes.md#choose-a-production-route), or see why the cheapest sheet-metal quote fails at the press and the weld.

**Which material actually costs less to machine?** A cheaper blank can need a slower cut. A longer tool may reach the work and bend too far to hold size. [Compare 24 choices](docs/recipes.md#compare-machining-cost-and-accuracy) and trace each estimate back to the cut and the drawing.

[Try a service study](docs/recipes.md#design-for-service-access) · [Design for X](references/dfx.md) · [Cost and assembly](references/dfx-tools.md)

</td></tr>
<tr><td valign="top">

### Test the unexpected

What if a sensor stops responding? Exercise controller logic offline, compare expected and actual signals, and record what still needs checking on the physical equipment.

[PLC testing](references/plc.md) · [Electronics and firmware](references/toolchain.md)

</td><td valign="top">

### Follow the evidence

Trace a finding to a drawing, PDF page or moment in a test video. Compare revisions, inspect changed margins and verify whether an exported file has changed.

[Inspect evidence](references/inspection.md) · [Compare revisions](references/workspace.md#revisions-and-independent-evidence)

</td></tr>
</table>

**Have a different problem?** Start with the function, interfaces and limits in the [general design guide](references/general-design.md). You can write a project-specific calculation, geometry model or test when the supplied examples do not fit. The [architecture guide](docs/architecture.md) explains how to extend the tools.

## Give your AI agent an engineering task

Copy this into an agent with access to your project and the workbench. Replace the first line with your own question or use the brief from the [project planner](https://kunalmalvi.github.io/mechanical-design-workbench/).

```text
I want to make this design lighter without losing strength or making it harder to repair.

Use mechanical-design-workbench. First explain how the design works and
what needs to stay fixed. Ask about missing inputs that could change the choice.
Compare at least two practical options under the same conditions.
Run the available checks and independently verify the most important result.
Explain why the design won. If a better-ranked option failed, show me where.
Tell me what changed and what still needs a physical test.
Return the editable files and the commands needed to repeat the work.
```

A useful review should let someone else **repeat the calculation, inspect the model and challenge the choice**. The [recorded workflow](references/workspace.md) keeps inputs, trials, checks and outstanding actions together. A design can meet every modeled limit and still have an open review hold.

| Ask for | Inspect |
| --- | --- |
| **A model you can change** | Source parameters, exported geometry, assembly viewer and parts list |
| **A decision you can explain** | Selected dimensions, rejected trials, limiting loads, margin and uncertainty |
| **A manufacturing review** | Drawings, cut profile, tolerances, cost assumptions and outstanding risks |
| **A repeatable check** | Input snapshot, solver identity, run receipt and revision comparison |

The [inspection cover study](assets/cases/design-panel.json) demonstrates the drawing and manufacturing workflow. The [interactive lab](https://kunalmalvi.github.io/mechanical-design-workbench/#lab) lets you try three smaller calculations immediately.

## Why did this design win?

**“Keep what works. Change only what needs fixing.”** Give your agent the dimensions it may change, the increments your process allows and the limits it must meet. The [redesign workflow](references/mechanisms.md#change-only-permitted-dimensions) checks the original first, ranks permitted edits and keeps the evidence for rejected options. If nothing qualifies, you can see what blocked the design.

The lightest part might bend too far. The cheapest assembly might leave no room for a tool. **Follow the decision from the first idea to the last check.**

| Question | Where to look in a local study |
| --- | --- |
| Did we simulate what was requested? | [Trace the original words to the solver inputs](docs/recipes.md#catch-a-transcription-error). Catch a missing option, a changed limit or a unit conversion error before a mapped study runs. |
| What could the chart be hiding? | [Find peaks between recorded points](docs/recipes.md#catch-a-hidden-peak), investigate narrow resonances and see whether numerical error could change the choice. |
| Can a whole range pass? | [Subdivide uncertain ranges](references/robust-design.md#refine-a-continuous-range). See whether every value fits, find an input that fails or identify where more work is needed. |
| What if two small changes happen together? | [Test combinations](docs/recipes.md#when-two-small-changes-coincide). Find a limit that fails only when conditions coincide, then trace the decision to the inputs, geometry and measurements. |
| Could we have ruled out the best option by mistake? | [Check rejected designs](docs/recipes.md#challenge-a-rejection) against a separate calculation. See the exact load and margin where the two answers disagree. |
| Is first place too close to call? | [Give uncertain objectives a range](references/model-integrity.md#check-the-ranking). The workbench checks rivals that could tie or win and shows when you need better measurements. |
| Did the simulation actually use my inputs? | [Trace the load path through the model](references/model-integrity.md). Catch disconnected boundaries and investigate identical solver inputs. |
| What happens if we deliberately push it past a limit? | [Run a controlled failure test](docs/recipes.md#test-two-connected-solvers). Change one input, rerun affected models and check that the same candidate fails for the expected reason. |
| Would a worse result still pass? | [Check the direction of each limit](references/decision-checks.md#read-a-requirement). Catch reversed demand checks, formulas that cancel their own inputs and limits that cannot both be met. |
| Did we forget to check anything? | [Review coverage before solving](references/decision-checks.md#before-a-solve). Find unreferenced demands and see which checks lack an uncertainty allowance. |
| What if the design passes by a tiny amount? | Compare the nominal reserve with a [documented uncertainty bound](references/decision-checks.md#capacity-and-uncertainty). See which options still qualify. |
| What mattered most? | The report lists your objectives in priority order and shows the worst value across operating conditions. |
| Why did we pass over an option? | See where each design failed, from the first load check to assembly fit and final validation. |
| What if nothing works? | Keep the failed trials and their reasons. Use them to plan a new design without silently relaxing the limits. |
| Will it still work when parts vary? | [Check the full range](docs/recipes.md#what-changes-when-parts-vary), identify the dimension with the biggest effect and estimate yield under stated assumptions. |
| How much will an acceptable part cost? | [Follow the production route](references/robust-design.md#manufacturing-route) from raw stock to assembly, including setups, scrap and tool access. |
| Can I trust the simulation? | Inspect [mesh changes](references/robust-design.md#mesh-evidence), check physical balances and compare predictions with measurements held back from calibration. |
| Could a temperature spike hide between samples? | [Bound the peak](references/analysis.md#between-temperature-samples), see how much the sampling interval matters and check heat balance at every node. |
| What if a simulation file disagrees with the report? | [Check the saved evidence](references/operations.md#replay-a-decision) down to thermal and motion traces, or test a channel flow field against the discrete equations. |
| Can someone else check the choice? | [Replay the search](references/operations.md#replay-a-decision) against the recorded calculations, with a separate receipt to detect later changes. |

## Use with an AI agent

**[Choose your agent and get the setup command →](https://kunalmalvi.github.io/mechanical-design-workbench/#install)**

| You have | Start here |
| --- | --- |
| A compatible skills directory | Extract the [portable skill ZIP](https://github.com/kunalmalvi/mechanical-design-workbench/releases/latest) and [set up your runtime](docs/installation.md). |
| Codex, Claude Code, Cursor or VS Code with Copilot | Get the [full source ZIP](https://github.com/kunalmalvi/mechanical-design-workbench/releases/latest) and [connect local tools using MCP](docs/agents.md#connect-the-local-tool-server). |
| A checkout of this repository | Open the folder with your agent. Start with [AGENTS.md](AGENTS.md), [CLAUDE.md](CLAUDE.md) or [SKILL.md](SKILL.md). |
| An existing 6.1 installation | [Back up and migrate the old directory](docs/agents.md#migrate-from-61). Keep older evidence with its original software. |

[Verify the downloads](docs/release.md#verify-signed-provenance) before installation. The local server can inspect a project and prepare a plan by default. Running a study requires explicit permission for the reviewed inputs.

<details>
<summary><strong>Install only the skill files into an existing project</strong></summary>

From the source directory, choose the command for your agent. Replace the example path with your project directory.

```bash
python3.12 tools/install_skill.py --project /path/to/project --harness codex
python3.12 tools/install_skill.py --project /path/to/project --harness claude
python3.12 tools/install_skill.py --project /path/to/project --harness cursor
python3.12 tools/install_skill.py --project /path/to/project --harness copilot
```

The installer preserves existing customizations by stopping on differences. [Check the installation and prepare the engineering tools](docs/agents.md).

</details>

## Run with Docker

Explore the [example studies](#example-studies) without setting up Python. This command lists the cases in the latest published image. For repeatable runs, pin the image digest and keep the matching release files.

```bash
docker run --rm --network none ghcr.io/kunalmalvi/mechanical-design-workbench:latest examples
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
python scripts/machine.py preflight assets/cases/design-thermal.json
python scripts/machine.py run assets/cases/design-thermal.json runs/heat-01 --details
python scripts/machine.py verify assets/cases/design-thermal.json runs/heat-01 --details
```

Open **`runs/heat-01/report.html`** to see the comparison. The third option is the smallest that keeps the predicted temperature under the limit in both environments.

<details>
<summary><strong>Read the evidence or connect an automated workflow</strong></summary>

The third option, `D0003`, reaches **75.09 °C** against a **76 °C** limit in the hotter environment. The next smaller option reaches **84.35 °C**.

- `candidates.csv` records each option, its rank after screening and any rejection stage and reason.
- `model-checks.csv` records declared input ranges, physical balances, reference comparisons and controlled changes. Check `candidates.csv` for ranking intervals and disputed rejections.
- `solver-checks.csv` records executed solver decisions and capacity comparisons, including rejected trials.
- `requirement-trace.csv` follows each rule back to its inputs. Where measurements are available, `requirement-probes.csv` shows what happens to the formula when one value moves up or down.
- `requirements.csv` gives measured values, limits, nominal margins and remaining margins after declared allowances.
- `manifest.json` records file hashes, solver identity and runtime information.

If a command returns `REVIEW_REQUIRED` (exit 6), inspect `coverage.holds` before continuing. A completed `MODEL_REVIEW_REQUIRED` run also returns exit 6. Keep its receipt and inspect the [failed model checks](references/model-integrity.md#read-the-evidence). [Try a deliberately reversed limit](docs/recipes.md#challenge-a-requirement) to see what the review catches.

Use a fresh output directory for each calculation. The `--details` option returns JSON with the governing conditions, margins, rejection examples and file paths. The `verify` command reconstructs the choice from saved measurements and recalculates supported component, variation, production, drive and load-path results. It leaves CAD and full simulations to a fresh run. See [agent integration](docs/agents.md#integrate-with-an-automated-runner) for a working Python example and [operations](references/operations.md) for controlled reviews.

</details>

## Example studies

Choose a study by the decision you need to make or [explore the methods](docs/index.md). Run `python scripts/machine.py examples` to list the inputs. Use [engineering setup](docs/installation.md#engineering) for CAD, meshing, drawing and compiled control tests.

| Study | Engineering question | Profile |
| --- | --- | --- |
| [From brief to simulation](assets/briefs/sled.txt) | Do the [study inputs](assets/cases/design-sled.json) match the source after unit conversion? | Core |
| [Peak detection](assets/cases/design-peak.json) | Does the full motion stay inside the limit between chart points? | Core |
| [Combined operating conditions](assets/cases/design-robust.json) | Does the same option still qualify when independent changes happen together? | Core |
| [Hydraulic cooling](assets/cases/design-cooling.json) | Does the heat entering the cooler match the hydraulic losses, and will a hotter room break the limit? | Core |
| [Linkage](assets/cases/design-linkage.json) | How small a change gives the required stroke without exceeding the drive torque? | Core |
| [Moving assembly](assets/cases/design-swing.json) | Can the parts pass at both ends and still collide in the middle? [Play in 3D](https://kunalmalvi.github.io/mechanical-design-workbench/#motion) | Engineering |
| [Linear guide](assets/cases/design-guide.json) | Which sourced component fits the space and the specified static load screen? | Core |
| [Spring travel](assets/cases/design-spring.json) | Does the design still work when dimensions and material stiffness vary together? | Core |
| [Bearing replacement](assets/cases/design-bearing.json) | Do two parts of the same size meet the same speed, seal and clearance requirements? | Core |
| [Removable brace](assets/cases/design-brace.json) | What is the cost per good part after machining, joining, assembly and scrap? | Core |
| Service access | Which parts must come off first, can the tool reach its working pose and which paths can be reversed? [Inspect the sequence](references/service-plan.md). | Engineering |
| [Assembly inspection](references/step-assembly.md) | Which installed surfaces meet, and how much clearance remains when the made parts vary? [Try the four-part fixture](docs/recipes.md#inspect-an-installed-assembly). | Engineering |
| [STEP inspection](references/step-features.md) | Which faces define this feature? [Check the geometry against the machining plan](docs/recipes.md#inspect-a-step-part) and keep unresolved areas visible. | Engineering |
| [Machining routes](assets/cases/design-routing.json) | Turn or grind the journal, mill the face and drill for the tap. [Compare time, cost and guarded limits across 12 routes](docs/recipes.md#choose-a-production-route). | Core |
| [Sheet metal and welding](assets/cases/design-fabrication.json) | Which cutting, bending and welding cells meet the same drawing? [Check press force, heat input and shrinkage](references/routing.md). | Core |
| [Machining cost and accuracy](assets/cases/design-boring.json) | Which stock, feed and tool projection can hold the bore size? [Inspect cutting loads, available tolerance and cost per good part](references/boring.md). | Engineering |
| [Precision fits](assets/cases/design-machining.json) | Can every pin enter and can the boring tool reach? [Trace a failure to a tolerance corner or a physical obstruction](docs/recipes.md#check-a-production-fit). | Engineering |
| [Removable hub](assets/cases/design-coupling.json) | Which end lets the wheel slide off? [Check the key, spline, ring grooves and removal order](docs/recipes.md#check-a-removable-hub). | Engineering |
| [Integrated drive](assets/cases/design-drivetrain.json) | The teeth pass. Will the gear slip on its shaft? [Follow the load through two shafts and four bearings](docs/recipes.md#follow-a-drive-from-torque-to-bearing-loads). | Engineering |
| [Involute gears](assets/cases/design-gear.json) | Can a drive carry 50% more torque at the same output speed? [See which teeth fit and why the first pair fails](docs/recipes.md#choose-a-spur-pair). | Engineering |
| [Stepped shaft](assets/cases/design-rotor.json) | How much extra load can a shaft take before it needs a larger diameter? [Follow the force through the keyway and bearings](docs/recipes.md#size-a-keyed-shaft). | Engineering |
| [Repeated loading](assets/cases/design-member.json) | Can a part pass a strength check and still fail in service? [Follow the loads through 50,000 repeats](docs/recipes.md#check-a-member-through-its-full-duty) and compare two simulations. | Engineering |
| [Fastener selection](assets/cases/design-fastener.json) | What keeps the joint tight when a load reverses? [Compare the four kits](docs/recipes.md#choose-a-fastener-for-a-reversing-load) | Engineering |
| [Bolted connection](assets/cases/design-mount.json) | Can the joint carry its load, and can you still get a socket onto every fastener? [Follow the four alternatives](docs/recipes.md#fit-the-tool-and-carry-the-load) | Engineering |
| [Drive and mounts](assets/cases/design-drive.json) | Which shafts, bearings, gear width and bolt group carry both operating loads? | Core |
| [Service opening](assets/cases/design-access.json) | Can the tool get in and the part come out through a machinable opening? | Engineering |
| [Force and pump capacity](assets/cases/design-force.json) | [Which option can move the load](docs/recipes.md#check-force-and-pump-capacity) and still meet the power and flow limits? | Core |
| [Enclosure cooling](assets/cases/design-thermal.json) | Which conductance meets the temperature limit over a repeating duty cycle? | Core |
| [Cooling passage](assets/cases/design-channel.json) | Does the flow solution converge toward the analytical result? | Core |
| [Isolation mount](assets/cases/design-isolator.json) | Which stiffness works for both supported masses? | Core |
| [Inspection cover](assets/cases/design-panel.json) | What is the largest opening that retains the minimum web between holes? | Engineering |
| [Pin and bush](assets/cases/design-fit.json) | Will the fit stay inside both clearance limits at the tolerance extremes? | Engineering |
| [Repeated holes](assets/cases/design-pattern.json) | Can both pins engage when size and position vary together? | Engineering |
| [Axial link](assets/cases/design-link.json) | Does the finite-element stress agree with the hand calculation on the exported geometry? | Engineering |
| [Cam feeder](assets/cases/design-cam.json) | Which radius meets pressure-angle, curvature and contact checks at both speeds? | Engineering |
| [Return actuator](assets/cases/design-actuator.json) | How does compiled PLC logic respond when supply or permission is lost? | Engineering |
| [Two-roll stand](assets/cases/design-stand.json) | Which combination meets deflection, drive and assembly constraints? | Engineering |

For a design case in JSON, replace `assets/cases/design-thermal.json` in the quick start with the linked input path. Give the new run a fresh directory and use the same paths when verifying it.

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

The project’s original code, documentation and examples are available under the [MIT License](LICENSE). The bundled Inter font uses the [SIL Open Font License](docs/media/OFL.txt). Third-party tools, datasets, standards and supplier material retain their own terms. See [design references](references/manufacturing.md#design-references) for related work.
