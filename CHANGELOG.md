# Change history

## 6.28.0

- Search for a service sequence among user-specified paths on a pinned STEP assembly. Identify the fewest removals with bounded routes and show the surrounding parts at each step.
- Check swept clearance, permitted seat release, tool reach, complete exits and explicit prerequisites. Keep blocked and unresolved trials. Reverse every selected action for installation.
- Inspect travel, rejected routes and installation in an offline 3D report. Replay the STEP measurements, segment evidence and both operation lists.
- Add 26 tests, a [six-part service exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.28.0/docs/recipes.md#plan-a-cartridge-replacement), [model limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.28.0/references/service-plan.md) and [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.28.0/docs/release.md#upgrading-from-627).

## 6.27.0

- Inspect multi-solid STEP assemblies, including repeated parts in nested placements. Trace installed features and interference volumes to individual occurrences.
- Find cylindrical fit candidates and opposed planar faces. Measure finite engagement, axis offset and projected area with openings removed. Flag obstructed gaps.
- Apply sourced manufacturing limits to reviewed interfaces and retain unbound geometry. Explore, isolate and visually separate components in an offline 3D report.
- Add 26 tests, a [four-part exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.27.0/docs/recipes.md#inspect-an-installed-assembly), [inspection limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.27.0/references/step-assembly.md) and [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.27.0/docs/release.md#upgrading-from-626).

## 6.26.0

- Recognize through and blind holes, counterbores, closed pockets and windows, slots, outside cylinders and planar faces in a single imported STEP solid.
- Select, rotate and isolate measured geometry in an offline 3D report. Trace each feature to source faces and replay the inspection with an independent manifest digest.
- Compare reviewed drilling, facing and outside diameter candidates with a pinned routing study. Retain discrepancies, unbound stages and unresolved surfaces for review.
- Add 25 tests, a [worked comparison](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.26.0/docs/recipes.md#inspect-a-step-part), [recognition limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.26.0/references/step-features.md) and [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.26.0/docs/release.md#upgrading-from-625).

## 6.25.0

- Compare complete production routes across milling, turning, through drilling, synchronous tapping, cylindrical plunge grinding, sheet profiling and air bending, and single-pass fillet welding.
- Reuse drawing requirements across alternatives. Check the selected drill against the tap, guard surface and diameter limits and include tool changes, setup, stage losses and stock in the quote.
- Review failed alternatives in `routes.csv`. Replay the process, limit and stage records with the core profile. Keep actual tooling, capability and process qualification open.
- Add 21 regression tests, [two batch-size studies](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.25.0/docs/recipes.md#choose-a-production-route), [calculation references](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.25.0/references/routing.md) and [migration notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.25.0/docs/release.md#upgrading-from-624).

## 6.24.0

- Compare single-point through-boring options by material, geometry, tool projection, pass schedule, feed and expected cost per conforming workpiece.
- Check cutter loads, spindle limits, bar deflection, diameter budget, finish and incoming stock clearance. Recheck the process against the reopened assembly and individual STEP files.
- Preserve failed screens, per-pass limits and batch costs for independent review. Replay the calculation and its three evidence tables with the core profile.
- Add 16 regression tests, a [24-option exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.24.0/docs/recipes.md#compare-machining-cost-and-accuracy), [calculation guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.24.0/references/boring.md) and [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.24.0/docs/release.md#upgrading-from-623). The exercise uses synthetic data. Physical process qualification remains open.

## 6.23.0

- Combine position at MMC or RFS, signed size limits, form, datum error and independent temperature changes on each measured pin and bore. Keep all 20 corner records per interface and STEP source.
- Check through access, bar diameter, tool reach and the holder sweep. Report the setup that failed and the limiting radial clearance for each evaluated candidate.
- Generate guarded dimensional and Ra inspection windows. Check optional paired readings and hold workspace review when they are missing. Allow a clearance reserve for hub removal and ring tools.
- Add 32 regression tests, a [worked fixture](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.23.0/docs/recipes.md#check-a-production-fit), [model limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.23.0/references/production-fits.md) and [migration guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.23.0/docs/release.md#upgrading-from-622).

## 6.22.0

- Machine a closed keyseat and key or integral parallel-sided splines. Add two grooved split rings and a mating hub or gear. Include the machined mass, groove stresses and working engagement in the coupled drive calculation.
- Check shaft steps, fitted neighbors, ring tool clearance and axial withdrawal through both STEP exports. Report local constraint rank after clearance take-up and preserve rejected service paths.
- Bound service fit across temperature changes. Reject tightening procedures that cannot produce the specified preload interval with the declared scatter.
- Add 30 tests and a [removable hub exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.22.0/docs/recipes.md#check-a-removable-hub). Review the [model limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.22.0/references/couplings.md) and [upgrade guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.22.0/docs/release.md#upgrading-from-621).

## 6.21.0

- Connect external gear forces, both elastic shafts, support reactions, basic bearing life, torque transfer and retention in one assembly-driven study.
- Recalculate working angles, contact, backlash and alignment after shaft deflection. Track signed motoring and reverse duty, bearing slopes and alternating torsion.
- Screen interference, key and straight spline connections. Use common installed seat diameters for CAD and effective free-state interference for the pressure calculation.
- Rank stock, face width, support span and fit process by cost and mass. Reconcile both STEP representations and compare nine evidence tables during replay.
- Add 29 tests and a [worked drive](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.21.0/docs/recipes.md#follow-a-drive-from-torque-to-bearing-loads). Check [scope and assumptions](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.21.0/references/drivetrain.md) and [upgrade guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.21.0/docs/release.md#upgrading-from-620).

## 6.20.0

- Size unshifted external spur pairs across tooth counts and face widths. Check backlash over centre and tooth thickness bounds, interference, contact continuity, Lewis bending and full-load Hertz pressure.
- Generate involute STEP teeth with tangent root blends. Measure both exports, compare contours over one pitch and repeat the load check using the mounted parts.
- Preserve candidate rejections and report the governing contact point, member ratings and sampled gaps. Add 24 tests and a [worked torque comparison](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.20.0/docs/recipes.md#choose-a-spur-pair).
- Review [model limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.20.0/references/spur.md) and [upgrade guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.20.0/docs/release.md#upgrading-from-619).

## 6.19.0

- Size stepped shafts on two radial bearings with overhangs, simultaneous forces and balanced steady torques. Generate shoulder fillets and closed keyways on the same profile used for analysis.
- Check modified Goodman fatigue, elastic yield, key shear and contact, basic bearing life, peak lateral displacement and twist. Compare the first bending speed at three inertia resolutions.
- Include both sides of each load and section change in the records. Surface the governing site, limiting bearing and speed allowance in the report and agent output.
- Add 26 tests and a [worked sizing study](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.19.0/docs/recipes.md#size-a-keyed-shaft). Review the [model limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.19.0/references/rotor.md) and [migration steps](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.19.0/docs/release.md#upgrading-from-618).

## 6.18.0

- Check axial force, bending about both axes, elastic buckling, slope and stress concentrations together for a rectangular cantilever. Use explicit dimensions or measure a generated STEP occurrence.
- Follow each root corner through a finite load history. Record rainflow cycles, mean-stress corrections, low-amplitude assumptions and cumulative damage.
- Compare signed tip motion and critical load with separate CalculiX solutions on successive meshes. Hold unresolved comparisons for review. Replay the saved inputs, outputs and tables without launching the solver.
- Add 22 regression tests and a [five-section study](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.18.0/docs/recipes.md#check-a-member-through-its-full-duty). See the [model limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.18.0/references/member.md) and [migration guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.18.0/docs/release.md#upgrading-from-617).

## 6.17.0

- Match each STEP-linked bolt across two absolute load states. Check guaranteed full thread engagement, runout, installation scatter, preload loss and the complete installed range.
- Report separation, unloading, slip, proof and both thread stripping limits. Check corrected axial fatigue only when its joint assumptions hold. Identify the bolt governing each preload bound.
- Replay the return reactions, joint checks and installed preload bounds for evaluated candidates. Distinguish mounts with paired checks from those using support limits alone.
- Add 22 regression tests and a [reversing joint exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.17.0/docs/recipes.md#choose-a-fastener-for-a-reversing-load). See [migration guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.17.0/docs/release.md#upgrading-from-616).

## 6.16.0

- Generate matched through holes, positioned hex-head bolts, nuts and bill-of-material quantities from a shared mounting pattern. Link the actual bolt IDs and coordinates to validation loads.
- Check seating, edge and web material, drill reach, tolerance and projection budgets. Measure straight socket access from both sides of the reopened assembly and the individual STEP files.
- Replay pattern, fit, access and force decisions. Include the signed site loads, nearest obstacles and rejected configurations in the review evidence.
- Add 11 regression tests and a [four-option mounting study](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.16.0/docs/recipes.md#fit-the-tool-and-carry-the-load). See [migration guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.16.0/docs/release.md#upgrading-from-615).

## 6.15.0

- Extract compound units, shared values, ranges, chart counts and operating conditions with exact source offsets. Flag unparsed numbers and uncertain wording.
- Match a pinned brief to actual study fields. Stop mapped solves on stale sources, changed limits, incompatible units, incomplete axes and inconsistent values. Preview converted inputs in a read-only draft.
- Rebuild source comparisons during workspace verification and show the evidence in the handoff. Unlinked briefs now trigger a handoff hold.
- Add 26 regression tests and a [worked input comparison](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.15.0/docs/recipes.md#catch-a-transcription-error). See [migration guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.15.0/docs/release.md#upgrading-from-614).

## 6.14.0

- Locate transient extrema between samples, refine time integration and cross-check undamped free motion. Add linear harmonic response with modal refinement and singularity checks.
- Carry numerical allowances into requirements, capacities and objective comparisons. Hold close decisions and unresolved simulations for review. Add stricter optional mesh checks.
- Subdivide continuous input ranges to distinguish enclosed responses, witnessed violations and unresolved boxes.
- Add 16 regression tests and a [reproducible peak exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.14.0/docs/recipes.md#catch-a-hidden-peak). Read the [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.14.0/docs/release.md#upgrading-from-613).

## 6.13.0

- Cross operating and manufacturing variations across the design grid. Support linked input changes, intermediate points, documented exclusions and explicit screening budgets.
- Recompute physical inputs and changed assemblies. Reuse identical numerical inputs within a candidate pass, repeat the selected screen and check the full evidence on replay.
- Compare original and varied screening ranks, trace combined failures and report matched sensitivity spans, blocked calculations and untested stages.
- Add 26 regressions, a tested agent workflow and a [combined cooling study](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.13.0/docs/recipes.md#when-two-small-changes-coincide). See [upgrade guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.13.0/docs/release.md#upgrading-from-612).

## 6.12.0

- Check physical balances across all reached candidates and loads. Preserve disputed rejections and distinguish missing comparisons after an upstream stop.
- Add input validity ranges and separate requirement calculations with signed margins. Hold selection on a disagreement even when the nominal winner passes.
- Compare bounded objectives in priority order. Check assembly and validation for rivals that could tie or win. Record the intervals and decisions for replay.
- Add 22 regression tests and a ranking dispute through the installed agent server. See [the worked rejection](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.12.0/docs/recipes.md#challenge-a-rejection) and [upgrade guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.12.0/docs/release.md#upgrading-from-611).

## 6.11.0

- Detect disconnected load inputs, inactive design variables, duplicate conditions and missing declared duties. Flag identical solver inputs and flat responses across operating cases.
- Test the provisional candidate with controlled input changes. Recompute definitions and changed analyses, rebuild changed validation geometry and reuse matching solver records within the same study.
- Check thermal cycle energy and declared balances between analyses. Preserve failed checks and withhold selection when a model misses an expected response.
- Add 19 regressions and a [coupled hydraulic cooling study](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.11.0/docs/recipes.md#test-two-connected-solvers). See [model integrity](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.11.0/references/model-integrity.md) and [upgrade guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.11.0/docs/release.md#upgrading-from-610).

## 6.10.0

- Trace requirements through measurements, earlier analyses, definitions and load inputs. Distinguish direct limits, unresolved directions, indirect uses and missing ratings.
- Stop before solving when a known demand has an unexplained floor, a formula cancels its input, sources form a cycle or comparable limits conflict after allowances. CLI and MCP report affected IDs and reasons.
- Inspect local formula responses for each evaluated load. Reconstruct the trace, response tables and summary counts during verification.
- Add 16 regression tests and a negative control through the installed MCP server. Read the [upgrade guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.10.0/docs/release.md#upgrading-from-69) and [requirement guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.10.0/references/decision-checks.md#read-a-requirement).

## 6.9.0

- Reject insufficient cylinder force, inadequate rolling grip and excessive draw stress even when a study omits the corresponding requirement. Preserve each limiting phase and its reserve.
- Check process work, flow, motion, torque and power. Compare demand magnitudes against sourced ratings and apply optional one-sided uncertainty allowances before ranking.
- Review coverage before running a study. Inspect built-in verdicts and capacity checks in `solver-checks.csv` and verify the ledger during replay.
- Add 20 regression tests, an [audit of 27 adapters](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.9.0/references/decision-checks.md#adapter-audit) and a [worked fixture study](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.9.0/docs/recipes.md#check-force-and-pump-capacity) with an independent force calculation. See [migration guidance](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.9.0/docs/release.md#upgrading-from-68).

## 6.8.0

- Preserve decimal precision through acceptance, governing loads, objective ranking and frontier selection. Report the smallest signed stack margin and enforce exact drawing-pass and cylinder travel boundaries.
- Resolve thermal cycles with long time constants, bound peaks between samples and check energy balance at every node. [See the worked peak check](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.8.0/references/analysis.md#between-temperature-samples).
- Recalculate core numerical results and compare saved traces even for rejected trials. Rebuild channel momentum and continuity checks from pressure and face velocities on every grid.
- Check nested formula units, reject nonnumeric dynamics inputs and select the engineering profile for contact and default cam STEP export.
- Add 13 regression tests. Read [verification coverage](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.8.0/references/operations.md#replay-a-decision) and the [upgrade guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.8.0/docs/release.md#upgrading-from-67).

## 6.7.0

- Solve one driven planar degree of freedom with pins, slides, fixed couplings and signed gear ratios. Inspect joint stops, closure, conditioning, speed and ideal effort.
- Bind an ideal hinge to a measured STEP fit, check clearance along the interpolated path and [compare a collision and its correction in 3D](https://kunalmalvi.github.io/mechanical-design-workbench/#motion).
- Rank changes from an approved baseline, retry rejected options and trace the outcome of each adjustment. Identify affected parts, loads, calculations and acceptance criteria in revision reviews.
- Add eight parametric CAD features, cutter width and reach screens and a searchable offline starter catalogue with 11 sourced entries across seven families.
- Add three [worked studies](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.7.0/docs/recipes.md#find-the-smallest-allowed-change) and 23 regression tests. Read the [motion model and limits](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.7.0/references/mechanisms.md) and the [upgrade guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.7.0/docs/release.md#upgrading-from-66).

## 6.6.0

- Check complete input ranges, identify influential dimensions and estimate joint yield with reproducible samples. A favorable sample cannot waive a failed range check.
- Add five component calculations and an ordered manufacturing route with allowances, tool access, stage yields and cost per good unit. Try the spring, brace and bearing substitution studies.
- Explain limiting conditions in the [interactive lab](https://kunalmalvi.github.io/mechanical-design-workbench/#lab). Adjust the force and wire tolerance to see the spring selection change.
- Check mesh trends and saved physics evidence, track structural boundary drift and require a flow extrapolation limit when specified. Compare calibration against held-out loads with explicit measurement uncertainty.
- Preserve nominal dimensions paired with tolerances in a brief. Distinguish prices, sample counts, seeds and percentages.
- Include a verification plan for every search, strengthen replay and add 23 regression tests. Read the [method guide](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.6.0/references/robust-design.md) and [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.6.0/docs/release.md#upgrading-from-65). Preserve old runs with their original software.

## 6.5.0

- Explain the choice in the study report, workspace handoff and agent response. Inspect objective priority, rank after screening, rejection stage and the first higher-ranked failures.
- Reconstruct every design decision, including infeasible searches. Verify inputs, measured limits, ranking, selection, repeat and summaries across all attempted options. Keep an independent receipt to detect changes to the underlying evidence.
- Recalculate supported drive and mounting loads, recheck recorded fit and manufacturing results, reconcile quantities and mass, and replay service sampling on rejected trials as well as the selected design.
- Fix a rounding error at inclusive dimensional limits. A 2.8 mm gap minus a 2.0 mm shim now meets an inclusive 0.8 mm minimum. Read both ends of shared-unit ranges such as “0.8 through 2.3 mm”.
- Preserve signed measurements in the requirements CSV. Speed up frontier calculation for one or two objectives. Add seventeen regression tests.
- Read the [verification scope](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.5.0/references/operations.md#replay-a-decision) and [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.5.0/docs/release.md#upgrading-from-64). Keep the original software for historical records.

## 6.4.0

- Capture bracketed loads with shared units in a brief. Preserve complete peak demands when a final drive or support calculation rejects an overloaded option.
- Size a supported spur stage against multiple operating conditions. Trace mesh forces through shafts and bearings to mounting bolts. Compare approved combinations and retain reasons for rejection.
- Resolve forces and free couples across a tree of interfaces with optional elastic fastener groups. Check force and moment balance at the base.
- Apply process rules to reopened plates and test ordered removal, tool access and reverse installation against all positioned parts. A collision or unresolved interval stops selection.
- Replay selected load calculations, check machining measurements and verify continuous path bounds from the recorded samples. Added thirteen regression tests and two [worked studies](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.4.0/docs/recipes.md).
- Preserve historical evidence with the original software. Read the [upgrade notes](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.4.0/docs/release.md#upgrading-from-63) and the [engineering assumptions](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.4.0/references/functional-design.md).

## 6.3.0

- Redesigned the public workspace and README. Added guided briefs, local drafts, calculators, comparison by mandatory limits and a searchable handbook.
- Fixed a fit decision that could use a search diameter instead of the reopened STEP diameter. A previously accepted option near a limit can now fail. Preserve prior runs and [review the migration](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.3.0/docs/release.md#upgrading-from-62).
- Added location-based selection for repeated cylinders and explicit allowances for diameter, alignment, engagement and surface gaps. The new two-pin example shows why a diameter check alone can miss a bad fit.
- Check both the assembly and individual positioned STEP files. Reports identify the governing margin. Verification reconstructs the selected input and replays the interface checks from the recorded measurements.
- Reduced unnecessary solid comparisons and repeated STEP imports. Retained Boolean equivalence and one-to-one matching. Added eight regression tests and a [reproducible collision benchmark](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.3.0/docs/architecture.md#measure-collision-search-performance).

## 6.2.0

- Renamed the portable skill, installed directories and software archives to `mechanical-design-workbench`. The installer can preserve the 6.1 directory in a separate backup.
- Added a local MCP server with explicit solve permissions, four project configuration formats and hash-locked dependency setup.
- Added English brief extraction, case planning, independent checks, revision comparisons and an HTML review record. Solver decisions and open review actions remain separate.
- Added a manufacturing example that checks the selected STEP against a dimensioned part specification, with a cut profile, parts costs, tolerances and failure review.
- Added interactive browser examples, cross-platform protocol tests and signed build provenance. Keep historical runs with their original software. The implementation inventory changes with this release.

## 6.1.0

- Added repository instructions and a project-local installer for coding agents. The portable skill includes both dependency locks.
- Added optional `--details` output to design runs and verification. Reports include the selected parameters, governing loads, margins, rejection examples and artifact locations.
- Added tests for project installation, preserving customizations, evidence failures, tied loads and infeasible designs.
- Existing design verification binds the complete script inventory. Preserve historical runs with the matching software and issue new contracts for studies repeated on 6.1.

## 6.0.0

- Added a design CLI with runtime diagnosis and separate outcomes for infeasibility, execution errors and invalid evidence.
- Added independently checkable run receipts, input and implementation inventories, atomic completion manifests and stricter JSON handling.
- Added single-writer protection, a blocking project check and detection of added or missing run files.
- Added structural study validation, versioned dependencies, explicit test coverage by profile, documentation checks and reproducible archives.
- Fixed an incorrect handoff when a minimum was compared with the stored maximum across loads. Earlier selected metric decisions require a fresh review.
- Fixed revision audits for nested projects with shared inputs. The review report now shows objective units and direction.
- Format 2 manifests are required for verification. Retain older records with their original software and follow [migration](docs/release.md).

## 5.0.0

Introduced general multi-load design exploration, assembly and exchange checks, downstream verification, revision comparisons, measurement audits and eight example studies.
