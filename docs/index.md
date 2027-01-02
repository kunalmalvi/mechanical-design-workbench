# Engineering handbook

[Repository overview](../README.md) · [Skill entry point](../SKILL.md) · [Worked examples](recipes.md) · [Release history](../CHANGELOG.md)

[Browser workspace](https://kunalmalvi.github.io/mechanical-design-workbench/) · [Interactive studies](https://kunalmalvi.github.io/mechanical-design-workbench/#lab) · [Using the workspace](workspace.md) · [Local agent tools](agents.md#connect-the-local-tool-server) · [Revision workflow](../references/workspace.md)

## Start with the decision

| Goal | Read | Deliverable |
| --- | --- | --- |
| Connect a coding agent | [Agent setup](agents.md) | A project-local installation, a verified example and structured results |
| Set up the software | [Installation](installation.md) | Verified environment and numerical benchmark |
| Automate calculations | [Operations](../references/operations.md) | Separate outcomes for selection, infeasibility, execution failure and evidence failure |
| Solve motion and improve a design | [Mechanisms and redesign](../references/mechanisms.md) | Joint closure, effort, STEP clearance, machining features and approved adjustments |
| Design a new product or mechanism | [General design](../references/general-design.md) | Model limits, alternatives and verification plan |
| Replace a component | [STEP service planning](../references/service-plan.md) | [Removal and installation paths](recipes.md#plan-a-cartridge-replacement) |
| Inspect an assembly | [Measure installed fits and opposed faces](../references/step-assembly.md) | [Review two locating pins](recipes.md#inspect-an-installed-assembly) |
| Inspect a STEP part | [Recognize features and review geometry](../references/step-features.md) | [Compare the part with a proposed operation](recipes.md#inspect-a-step-part) |
| Choose a production route | [Process calculations and stage costs](../references/routing.md) | [When batch size changes the best route](recipes.md#choose-a-production-route) |
| Compare machining plans | [Cutting forces, stiffness and cost](../references/boring.md) | [A choice between two grades and three feeds](recipes.md#compare-machining-cost-and-accuracy) |
| Check production fits | [Position, finish and inspection limits](../references/production-fits.md) | [Two bores, a raised edge and a tool change](recipes.md#check-a-production-fit) |
| Inspect a removable connection | [Machined shaft interfaces](../references/couplings.md) | [Key, spline, rings and service routes](recipes.md#check-a-removable-hub) |
| Compare coupled applications | [Machine studies](../references/machine-studies.md) | Trial records, governing loads and independent checks |
| Hand over a complete system | [Evidence identity](../references/evidence-identity.md) and [project reviews](../references/project.md) | Controlled criteria, source records and a refreshed ledger |
| Maintain a deployed copy | [Architecture](architecture.md) and [release procedure](release.md) | Rebuildable packages and a recovery plan |

## Workflows

| Work | Entry points |
| --- | --- |
| Process loads, cams, forming and motion | [Industrial processes](../references/industrial.md) · [Drives and machine elements](../references/systems.md) |
| Account for tolerances, production yield, mesh error and measurement uncertainty | [Designing for variation](../references/robust-design.md) · [Examples](recipes.md#what-changes-when-parts-vary) |
| Size shafts, bearings and mounts or test a service route | [Functional design](../references/functional-design.md) · [Worked studies](recipes.md#choose-components-for-a-drive) |
| Parametric solids, STEP, interference and drawings | [CAD and mechanisms](../references/cad.md) |
| Plate features, machining and cut rules, DXF, STL and remeshed FEA faces | [Manufacturing geometry](../references/manufacturing.md) |
| Structural, modal, thermal and fluid analysis | [Analysis methods](../references/analysis.md) |
| Materials, tolerances, capability and DFMEA | [Design review](../references/design.md) |
| Manufacturing, assembly, reliability, cost, service, safety, security and usability | [Design for X](../references/dfx.md) · [Calculations and cases](../references/dfx-tools.md) |
| PLC I/O, Structured Text, PLCopen XML and scan comparisons | [Offline PLC workflows](../references/plc.md) |
| PCB, circuit simulation, firmware and virtual hardware | [External tools](../references/toolchain.md) |
| Motion clearance, optimization, quality, production, PLC co-simulation and lifecycle records | [Benchmarks and use cases](../references/verification.md) |
| Drawing, PDF and test-video evidence | [Inspection](../references/inspection.md) |

## Review a result

1. Confirm the machine, component, revision, configuration and assumptions against the source documents.
2. Reconcile the governing load, units and margin in the report with the per-load records. Check the least favourable credible combination. Evaluate missing scenarios separately.
3. Verify the run against independent records. Inspect the exported article and actual solver output. Identify uncertainties and unverified interfaces.
4. Assign each open issue a reviewer, closure evidence and affected decision. Preserve superseded results and identify the successor revision.

See [contributing](../CONTRIBUTING.md) for changes and [security](../SECURITY.md) for untrusted files or suspected integrity failures.
