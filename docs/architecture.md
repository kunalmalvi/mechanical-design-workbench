# Architecture and extensions

The software runs as local processes. A study is a bounded calculation over explicit inputs. A project is a sequence of evidence reviews. You can use a single calculation independently. See [operations](../references/operations.md) for commands.

```mermaid
flowchart TD
    A["Define function, interfaces and load cases"] --> B["Specify variables, limits and objectives"]
    B --> C["Freeze a contract for controlled work"]
    B --> D["Run an exploratory study"]
    C --> L{"Requirement review clear?"}
    D --> L
    L -->|Hold| M["Resolve requirement IDs and replan"]
    L -->|Yes| E["Screen candidates across loads"]
    E --> F{"Feasible candidate?"}
    F -->|No| G["Retain rejected trials and reasons"]
    F -->|Yes| H["Check the highest ranked remaining option"]
    H -->|Rejected| I{"More options?"}
    I -->|Yes| H
    I -->|No| G
    H -->|Accepted| J["Repeat screening and verify records"]
    J --> N{"Declared model checks pass?"}
    N -->|Hold| O["Retain the evidence and withhold selection"]
    N -->|Yes or none declared| K["Review selection and remaining evidence gaps"]
```

## Responsibilities

| Layer | Implementation | Contract |
| --- | --- | --- |
| Automation | [machine.py](../scripts/machine.py) | One design case, a fresh destination, optional independent contract and machine-readable outcome |
| File handling | [caseio.py](../scripts/caseio.py) | Strict JSON, dependencies, script hashes and a completion manifest |
| Model integrity | [model_integrity.py](../scripts/model_integrity.py) | Trace active inputs, check required loads, recompute the affected phase and verify physical balances before confirming selection |
| Joint variation | [robustness.py](../scripts/robustness.py) | Enumerate linked levels and independent combinations, budget screening work, resolve physical inputs, reuse matching analyses and compare matched responses |
| Decision integrity | [decision_integrity.py](../scripts/decision_integrity.py) | Check input domains before phase analyses, compare requirement decisions with independent expressions and identify rivals under bounded objective variation |
| Requirement review | [requirement_review.py](../scripts/requirement_review.py) and [acceptance.py](../scripts/acceptance.py) | Trace sources, identify provable direction and interval problems, stop held studies and reconstruct local formula responses on replay |
| Exploration | [design.py](../scripts/design.py) and [engineering_math.py](../scripts/engineering_math.py) | Dimensioned expressions, discrete alternatives, load cases, registered adapters and ordered objectives |
| Joint motion | [kinematics.py](../scripts/kinematics.py) and [articulation.py](../scripts/articulation.py) | Scaled constraint solve, virtual work, STEP distance bounds and replay |
| Revision impact | [impact.py](../scripts/impact.py) | Compares the selected design inputs and records by domain and stable ID |
| Search domain | [redesign.py](../scripts/redesign.py) and [catalogue.py](../scripts/catalogue.py) | Baseline edits, source checks and quantity filters |
| STEP service access | [service_plan.py](../scripts/service_plan.py) and [sweep.py](../scripts/sweep.py) | Pinned placed solids, adaptive interval checks, removal order search and reverse installation |
| Geometry | [assembly.py](../scripts/assembly.py) | Configured articles, assembly checks and exchange evidence |
| Evidence | [identity.py](../scripts/identity.py) and [runcheck.py](../scripts/runcheck.py) | Compare inputs, output inventory and reported decisions with recorded checks |
| Revision and measurement | [design_audit.py](../scripts/design_audit.py) | Review changes or compare observations with predictions |
| Handoff | [project.py](../scripts/project.py) | Sequential reviews, evidence history, stale decisions and the current ledger |

## Decision contracts

[Acceptance](../scripts/acceptance.py) checks the registry against every study adapter, validates required verdicts and evaluates optional absolute capacity limits. The same policy records screening, validation and repeat outcomes in both execution and replay. [Process balances](../scripts/process_checks.py) independently reconcile forces, volume, work, torque, speed and power where the model supplies the needed quantities. [Boundary tests](../tests/test_acceptance.py) cover missing results, conflicting flags, omitted criteria, exact margins, operating loads, upstream failures, rejected records and fallback selection.

The [adapter audit](../references/decision-checks.md#adapter-audit) records the decision boundary of each method. A ledger entry describes one executed calculation. Missing capacity data remains a review question. A reference to an output in a formula alone cannot establish a complete requirements set.

## Verification without native solvers

`design.explore` runs the same bounded search against two backends. `Generate` owns the filesystem writes and native calls. `Replay` reads resolved inputs, recorded responses and measurements, then checks every candidate row and the final report. Both use the same unit conversions and rejection rules. A missing analysis cannot silently convert a failed option into a screened one. The [independent tests](../tests/test_decisions.py) include incorrect histories with locally updated hashes.

[Solver records](../scripts/solver_records.py) ties the core numerical adapters to a common table writer and read-only comparator. The verifier compares numeric CSV traces in blocks of 2,048 rows. Channel verification instead reconstructs the discrete equations at the saved field. It can reject altered pressure, velocity, mask or divergence arrays even if someone has updated the file hashes. [Integrity tests](../tests/test_core_integrity.py) exercise these paths. A separately retained receipt still establishes which record was originally reviewed.

After lexicographic sorting, one objective requires retaining only the initial tied group. With two objectives, a distinct point enters the frontier only if its second cost improves the best seen so far. Equal cost vectors share the same outcome. Both scans are linear after sorting. Higher dimensions retain the general dominance test. The frontier describes screening only.

[Material reconciliation](../scripts/assembly_records.py) uses the recorded volume of each positioned occurrence. A part with no mass basis keeps total mass unknown. [Component checks](../scripts/selected_checks.py) recalculate supported analytical loads and replay recorded manufacturing rules and service sampling. A new native simulation or independent measurement requires a separate run. See [verification scope](../references/operations.md#replay-a-decision).

[Variation](../scripts/variation.py) evaluates a restricted expression tree over intervals, nominal values and optional joint samples. [Component](../scripts/component.py) and [route](../scripts/route.py) share the same study interface. Replay calls these calculations without a writer and compares the returned values and CSV records. [Refinement](../scripts/convergence.py) has a separate read-only path. It checks saved model parameters, physical consistency and grid trends without running meshing or field solvers. [Regression tests](../tests/test_robustness.py) cover the independent equations and inconsistent records. A successful replay cannot establish the validity of the underlying model.

## Data and decision model

The [study schema](../assets/schemas/design.schema.json) checks structure. Runtime validation handles formulas, quantities, solver fields and allowed combinations. The number of candidate designs multiplied by the number of load cases is limited to 5,000 per batch. The search ranks enumerated designs by objectives in order. A finite grid cannot establish a global optimum over a continuous domain.

Every load must meet each applicable requirement. A `<=` limit uses the maximum observed value and a `>=` limit uses the minimum. Give two-sided bounds distinct IDs. Preserve those directions when binding project checks.

| Record | Read it for |
| --- | --- |
| `case.json` and original dependencies | Actual inputs and basis for their identity |
| `candidates.csv` and `search/` | Rejection reasons, parameters and trial outputs |
| `result.json` and `report.html` | Status, selected folder, ranking and model limits |
| `requirements.csv` and selected trial folders | Values, margins and repeat calculations |
| `manifest.json` | Inventory, solver, timing, version information and checksums |
| `FAILED.json` or a missing manifest | Failed or interrupted work requiring investigation |

Keep completed run folders immutable. Store annotations separately. A manifest lists selected installed versions. Retain independent native tool and environment records. A receipt relies on an independently retained digest. Validation requires external engineering evidence.

Project writes use an advisory local lock. The ledger is a derived view. Refresh it before use. Several files can change in one operation without a database transaction. Serialize writes and take backups at rest. See [recovery](release.md).

## Measure collision search performance

In the [engineering environment](installation.md#engineering) run the [collision benchmark](../tools/benchmark_collisions.py) from the repository root.

```bash
python tools/benchmark_collisions.py --parts 500 --repeats 8
```

The script checks two known 4 mm³ overlaps, face contact and overlapping boxes with disjoint solids. It then times the exhaustive v6.2 box search and the current axis sweep on the same grid of separated cylinders. Each method gets one warm-up. Execution order alternates. The output includes raw timings, medians in seconds, environment versions and the ratio of the two medians. At 500 parts the exhaustive search considers 124,750 pairs.

The timed section includes bounding boxes and collision search. It excludes geometry creation, STEP exchange and meshing. Separated parts favor the sweep. Dense assemblies with many overlapping bounds can spend most of their time on Boolean intersections. Compare timings only under similar hardware, load and model conditions. A speed ratio is a measurement for that run, never an acceptance criterion for the geometry.

## Extend the system

1. Define the function, load paths, interfaces, validity range and benchmark. Use [new case data](../references/general-design.md) where existing physics suffices.
2. For new physics implement a reviewed `solve(case, out, base)` with explicit units, bounds, dependencies and failure reports. See [the stepped beam solver](../scripts/stepped_beam.py). Keep optional native imports out of the core path.
3. Prove the standalone solver first. To integrate with design studies, register a fixed adapter name in design.py, specify output units and update the schema. Restrict geometry-dependent work to validation. Never load modules or shell commands supplied by a case.
4. Add successful, infeasible, invalid and changed-input cases. Compare with independent calculations or measurements. Check limiting behaviour, unit conversion and convergence.
5. Follow [the contribution procedure](../CONTRIBUTING.md). Publish limits and identify checks requiring a supplier, a different solver or a physical test.
