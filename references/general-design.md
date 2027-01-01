# General mechanical engineering workflow

Use this workflow for new equipment, changes, individual parts or troubleshooting. The model follows the physics and the user's deliverable. A machine name alone gives neither a load case nor an acceptance limit.

## Translate the brief

1. State what must move, carry load, contain, separate, transfer heat, convert power or control a process. Identify the system boundary and customer interfaces. Draw a functional diagram, then one free-body diagram for each distinct load path. Record coordinate frames, duty, units, environment, service life and failure consequences.
2. Give each requirement an ID, quantity, unit, limit, source, load case, verification method and owner. Mark missing values explicitly. Separate parameters fixed by the customer from admissible design variables. Treat proposed ranges as exploration until accepted. Preserve uncertainty in materials, loads, boundary conditions, manufacturing variation and test equipment.
3. For a new architecture compare credible alternatives across all mandatory requirements. Record why an alternative was rejected. For example, a mechanism can be force-limited, stiffness-limited or thermally limited at different operating conditions. Establish the governing one before optimizing cost. For a narrow question answer it directly.
4. Develop a project-specific model. Choose the lowest complexity that captures the dominant effects. State neglected physics, independent checks and the next model needed if those effects are significant. Connect each effort and flow through the system, including losses, stored energy, reactions, bypasses and constraints.
5. Separate screening from verification. Design for tolerance, degradation and service access. Generate the actual geometry of surviving alternatives, check interfaces and re-evaluate predictions with the exported geometry or an independent solution. Include a deliberate failure case and a parameter perturbation. Where applicable, declare [model challenges and physical balances](model-integrity.md) before solving. Trace the result through [requirement checks](decision-checks.md#inspect-a-local-response) and rerun the physical model when changing upstream inputs. Explain the reason if the result is unchanged.
6. For any complete system follow [all seven reviews](project.md). Connect physical, electrical, control and operator interfaces to [DfX](dfx.md), drawings, DFMEA and the inspection plan. Record measured acceptance separately. Preserve failed attempts. A numerical optimum can still be unsuitable.

## Choose the model by physical behavior

| Governing behavior | Start with | Independent check and escalation |
| --- | --- | --- |
| Load-bearing part, pressure boundary or joint | Equilibrium, section loads, material condition and fit | Reactions, stress concentrations, fatigue, contact, buckling, fracture and applicable construction code. Escalate beyond elastic models where needed. |
| Motion, restraint or positioning | Degrees of freedom, kinematics, force and virtual work | Energy, singular poses, backlash, flexible modes, stopping and complete path clearance |
| Thermal or fluid path | Control volumes, losses, heat balance, pressure drop and transient capacity | Mesh and time resolution, property ranges, operating point, boundary sensitivity and measurements |
| Conversion or transmission of power | Torque-speed envelope, losses, inertia and load history | Peak, continuous, transient and reverse power, overload, lubrication and temperature |
| Automated or human-operated process | Sequence, interfaces, recovery and foreseeable failures | Simulated signals, independently specified fault response, isolated verification and measured commissioning |
| Unfamiliar or coupled mechanism | Constitutive relations, interface equations and measured closures | Solve independently where possible. Test limits, conservation, parameter sensitivity and identifiability. Report uncertainty. |

If no solver matches, derive the governing equations and implement the missing model in a reviewed project working copy. State its inputs, sources, unit conventions, state variables, boundary and initial conditions, numerical method, convergence test, outputs and failure conditions. Use an analytical limiting case, a second independent method, a deliberate invalid input and a realistic comparison. Preserve code, data and tool versions. Never silently substitute the nearest named machine example.

## Run a study

Use [operations](operations.md) for verified runs, environment checks and automation. Direct solver commands below require explicit inspection of result status.

Use the [toolchain](toolchain.md) and a fresh working directory. Set S to the directory containing SKILL.md. A formula-only study needs the core environment. CAD, meshes, drawings, commissioned simulations and external solvers require the relevant engineering tools.

```bash
cp -R "$S/assets/cases" studies
cd studies
python "$S/scripts/design.py" design-thermal.json enclosure
python "$S/scripts/design.py" design-link.json link
python "$S/scripts/design.py" design-channel.json passage
```

Open `report.html` and `candidates.csv`. Sort the nonempty `screen_rank` values numerically to see the order of consideration. A missing rank means the trial failed initial screening. Follow `rejected_at` and `reasons` to the relevant trial and check the measurements before proposing a change. See [decision replay](operations.md#replay-a-decision). `result.json` identifies the selected folder. Inside it inspect screen/checks.csv, repeat/screen/checks.csv, and any validation or assembly records. Every attempted calculation keeps its inputs and output. Each screen case runs on every enumerated design, followed by downstream checks in priority order. Rejected geometry remains in its trial folder for diagnosis. Use only the selected paths from result.json for review. NO_FEASIBLE_OPTION leaves selected null. An exception produces FAILED.json and no usable manifest. Inspect verification_failures and the checks even if a command exits successfully.

## Create an unrelated design

A complete example sizes an end-loaded circular rod using an illustrative allowable stress. The exercise checks nominal tensile stress and uses area as a cost proxy. A real application could require thread root strength, fatigue, joints, stability, corrosion and inspection.

```json
{
  "machine":"Tension fixture","revision":"A","component":"Tie","component_revision":"01",
  "configuration":"axial","basis":"Method demonstration only",
  "parameters":{"diameter":["mm",8,10,12]},
  "constants":{"density":[7850,"kg/m^3"],"length":[250,"mm"]},
  "loads":{"run":{"force":[2,"kN"]},"peak":{"force":[6,"kN"]}},
  "definitions":{"area":["pi*diameter**2/4","mm^2"]},
  "screen":{"requirements":[
    {"id":"stress","expr":"force/area","unit":"MPa","op":"<=","limit":90}
  ]},
  "objectives":[{"id":"weight","expr":"area*length*density","unit":"kg","sense":"min"}]
}
```

The 8 mm rod exceeds 90 MPa at peak load. The 10 mm option meets this single requirement at about 76.39 MPa. Use the same method for dimensionally consistent formulas in other fields.

- **Inputs** — parameters map each name to a unit followed by discrete allowed numbers. The first combination is the baseline. Use constants for immutable quantities. Each named load supplies the same fields in the same units. Fixed geometry must be independent of operating cases. Split separate architectures into separate studies. Compare them against identical criteria. The runner checks up to 5,000 case and combination pairs per batch. Partition a larger search, retain all runs and compare all survivors.
- **Formulas** — definitions map a name to an expression and target unit in dependency order. Use distinct names beginning with an ASCII letter. Operators include addition, subtraction, multiplication, division and small literal powers with **. Functions include abs, sqrt, min, max, sin, cos, tan, exp and log. Use pi and declared physical quantities. Use Pint units, including mm, MPa, kg/m^3, rpm, rad/s and degC. Use 1 for ratios and delta_degC for temperature differences. Use watts for power and distinguish angular speed from cycles per second. Currency quantities in INR, USD, EUR, GBP and JPY have separate dimensions. Exchange rates require a dated, explicit input.
- **Catalogue options** — provide catalog_file, catalog_issue and choices. See [source records](../assets/cases/design-sources.json). Each choice explicitly permits IDs and basis classifications. The runner binds each numeric property under the choice name followed by an underscore and the property name. Items in a choice must have matching fields and units. Preserve supplier sources, effective dates, controlled extracts or quotations with basis_files. A published label does not authenticate a record or prove interchangeability. Confirm operating limits and installed interfaces.
- **Screening** — each requirement has a unique id, expression, unit, op and limit. Use paired lower and upper checks for a tolerance band. Zero margin is accepted. Choose required engineering reserves in the limits. Write all hard requirements, including those beyond a solver's own internal validity checks. Check simultaneous extreme conditions when credible.
- **Numerical boundaries** — formulas, unit conversions, comparisons, ranking and frontier tests use 34-digit decimal arithmetic. Formula literals retain the digits you wrote. A decimal number supplied as a JSON value still goes through the JSON float parser. Solver results and trigonometric, exponential and logarithmic functions also have floating-point limits. When candidates look tied in summaries, compare their expressions, `screen_rank` and the full demand and signed margin in `checks.csv`. JSON summaries and objective columns use ordinary floats. A smaller numerical difference does not improve the accuracy of an engineering input.
- **Tolerance stacks** — `stack.py` compares signed endpoint sums with the limits using fractions of the parsed decimal values. `minimum_margin_mm` is the smallest reserve across all specified sides. Zero passes an inclusive limit. A negative value fails even if a rounded endpoint appears to equal the limit. Check the signed sensitivities and the dependence model before reasoning about yield.
- **Selection** — objectives use min or max. The runner compares the worst load for each objective in listed priority order. The original enumeration breaks ties. screen_frontier identifies nondominated screen results. It does not describe full feasibility. SCREENED rows have pending downstream checks. CAD or validation failures reject the trial and the next ranked option is tried. An invalid case or solver exception stops the study. Diagnose the failure before proceeding. The selected screen must reproduce.
- **Source control** — for project decisions, [freeze the complete case](evidence-identity.md) with solver design.py and the five exact identity fields. Select a named worst-case measurement such as selected.metrics.stress with its unit. Trial and baseline values cannot qualify the selected design. Preserve the original case and resources. Restart a decision with new evidence when they change.

## Capacity and uncertainty

Review [decision checks](decision-checks.md) before defining the search. Bind each known positive equipment rating to the appropriate scalar demand in `capacities`. Use signed requirements for other comparisons. To reserve an absolute allowance in the criterion unit, include `"uncertainty": {"bound": 150, "basis": "Illustrative resistance range"}` in that requirement. See [the fixture study](../assets/cases/design-force.json). Keep the allowance distinct from any variation or load factor already in the calculation.

## Connect calculations and physical models

An analyses array in screen or validation runs in order. Each entry has an id, solver, case with the adapter's normal schema, and read mapping output names to a numeric result path and its native unit. Use dotted paths for nested fields and zero-based array indices. Each step may consume earlier values in the same phase and load. Use {"calc":"force","unit":"N"} inside the case to convert a quantity before passing it to an adapter. For plain numbers the native solver convention applies. Confirm all input meanings and units independently, especially mixed arrays, ratios and fields without a recognized unit suffix. Unknown symbols, inconsistent formulas and unregistered adapters stop execution.

Examples exercise the same interface across unrelated domains.

| Input file | What it exercises | Additional tools |
| --- | --- | --- |
| [Linkage](../assets/cases/design-linkage.json) | Joint closure, singularity screening and minimal design changes | Core |
| [Swing](../assets/cases/design-swing.json) | Measured hinge, machining checks, moving clearance and playback | CadQuery |
| [Guide](../assets/cases/design-guide.json) | Source selection, static rating and width filters | Core |
| [Spring](../assets/cases/design-spring.json) | Guided compression, stress and travel with uncertain dimensions and stiffness | Core |
| [Brace](../assets/cases/design-brace.json) | Column stability, tool access, shrinkage, scrap and cost per good part | Core |
| [Bearing substitution](../assets/cases/design-bearing.json) | Manufacturer records, fit envelope, clearance class, seals, speed and radial life | Core |
| [Coupled drivetrain](../assets/cases/design-drivetrain.json) | [Trace torque through gears, elastic shafts, bearing seats and the housing](drivetrain.md) | CadQuery |
| [Spur pair](../assets/cases/design-gear.json) | [Choose tooth counts and width, check backlash, bending and contact pressure, then roll the STEP teeth](spur.md) | CadQuery |
| [Keyed shaft](../assets/cases/design-rotor.json) | [Steady torque, overhung loads, fatigue, bearing life and first bending speed](rotor.md) | CadQuery |
| [Combined loading](../assets/cases/design-member.json) | [Rectangular cantilever under changing forces](member.md), fatigue and two independent mesh comparisons | CadQuery and CalculiX |
| [Fastener selection](../assets/cases/design-fastener.json) | [Thread engagement, preload, joint opening, slip and axial fatigue at both ends of a cycle](preloaded-joints.md) | Engineering |
| [Through bolts](../assets/cases/design-mount.json) | [Matched holes, load transfer, grip, manufacturing allowances and socket paths](functional-design.md#generate-a-through-bolted-interface) | Engineering |
| [Supported drive](../assets/cases/design-drive.json) | Spur mesh, shaft and bearing selection, mounting reactions and site limits | Core |
| [Service opening](../assets/cases/design-access.json) | Process rules on STEP, ordered disassembly and access for a tool | CadQuery, ezdxf, ReportLab |
| [Guide and bush](../assets/cases/design-fit.json) | Fit corners, installed cylindrical surfaces, overlap and mass | CadQuery |
| [Axial link](../assets/cases/design-link.json) | Parametric section, two loads, reopened STEP, T10 elasticity, exact stress and DXF verification | CadQuery, Gmsh, ezdxf |
| [Cooling passage](../assets/cases/design-channel.json) | Two viscosities, analytical velocity and three finite-volume grids | Core |
| [Heat rejection](../assets/cases/design-thermal.json) | Duty cycles, ambient conditions and competing objectives | Core |
| [Isolation mount](../assets/cases/design-isolator.json) | Transient response, two supported masses and energy balance | Core |
| [Cam feeder](../assets/cases/design-cam.json) | Pressure angle, contact and curvature at two speeds | ezdxf |
| [Return actuator](../assets/cases/design-actuator.json) | Offline compiled Structured Text with nominal, blocked supply, permit loss and stop traces | MatIEC and C compiler |
| [Roll stand](../assets/cases/design-stand.json) | Component catalogue, tolerance corners, frame profiles, hardware envelopes and beam screening | CadQuery and ezdxf |

Follow [Functional design](functional-design.md) for load transfer, sizing and removal order. For range checks, material and process assumptions, see [Designing for variation](robust-design.md). Available in either phase are component, variation, route, transmission, loadpath, process, stack, dynamics, thermal, servo, flow, joint, wireline, commission, cam, plc, twin, robot, stepped_beam and flow convergence. Generate geometry first for solid, modal, sweep, plate, service or solid convergence. Bind geometry inputs by occurrence instead of step. Service automatically includes every occurrence. Use the actual named, installed part. Validation has a fresh environment for each load. Recompute prior physics if needed. Verify mesh and boundary selection before trusting any value. Check command timing, signal polarity and fault logic independently of machinery safety.

For new model families use formulas directly or extend the project copy. The adapter signature is solve(case, out, base). Write outputs beneath out. Return finite JSON quantities with units, verification_failures and scope. Register a reviewed local adapter explicitly in design.py, track its input dependencies in caseio.py and add passing, failing and independent regression cases. Keep the original installed files intact. Do not execute code or paths from untrusted case files. Use separate trusted runners for vendor software and complex workflows. Read back their actual outputs and freeze the full evidence chain.

## Geometry and manufacturing

Use assembly.py independently with a resolved assembly object or include assembly in a study. Define reusable definitions with id, revision, material and features. Provide density_kg_m3 for homogeneous volumes or a sourced unit_kg. Missing weights make the total unavailable. Include part source for an imported shape. Map resource IDs to project-relative single-solid STEP files under resources at the top level. Place instantiated parts under occurrences with unique id and part, optional color, at_mm, rotate_deg and explode_mm. Rotation uses fixed X, Y, Z in order about the local origin before translation. Each occurrence is one connected solid.

| Feature | Local convention |
| --- | --- |
| box | Positive size_mm from the local minimum corner |
| cylinder | diameter_mm and length_mm along +Z |
| sphere | radius_mm about the origin |
| profile | Closed xy_mm polygon without repeated end point, depth_mm along +Z |
| revolve | Nonnegative radius and axial coordinate pairs in rz_mm about +Z |
| step | Named resource in its original coordinates |

See [manufacturing features](mechanisms.md#model-manufacturing-features) for slots, keyways, counterbores, countersinks, grooves, bosses, ribs, external thread ridges and tooling rules.

Feature actions are add, cut and intersect. Use transformations on both features and occurrences. An action must change material and leave one valid solid. Use custom CadQuery or native feature models for complex surfaces, fillets, detailed thread forms, welds, detailed bearings or spatial mechanisms. Reopen and inspect those outputs through the same verification process.

## Fit and gap checks

For straight cylindrical fits with machining limits, follow [Production fits and bore access](production-fits.md). The optional `manufacturing` block replaces the simple variation and temperature budgets on that fit.

Define a separate `mates` entry for each critical interface. Give it a unique `id` and name two positioned occurrences `a` and `b`. Check both STEP exports. A clean interference check alone says nothing about the remaining working clearance. Use the [two-pin case](../assets/cases/design-pattern.json) for a complete example.

### Select the intended surfaces

For `kind` equal to `fit`, occurrence `a` carries the external shaft and `b` the bore. Specify the nominal diameters `shaft_mm` and `bore_mm`, maximum centerline offset `max_offset_mm`, positive minimum engagement `min_overlap_mm` and inclusive diametral limits `clearance_mm`. Each selected face must be a complete cylindrical band with two circular ends. Supply `shaft_axis_mm` and `bore_axis_mm` when a diameter repeats. Each is one XYZ point in millimetres on the corresponding finite axis **after positioning**. Choose a point inside the band, away from shoulders. A missing or ambiguous match stops the study.

The diameter and axis-point search tolerance is 0.00001 mm. The calculation uses the actual reopened diameters. The numerical comparison allowance of 0.000000001 mm and axis parallelism threshold of 0.000000001 in sine are software thresholds. Never count them as available process tolerance.

### Bound the variation

Omitting `variation` records a nominal check. When bounding a fit, include all five nonnegative entries. Use zero only where justified. Document the source of each limit and avoid counting a measured offset twice.

```json
{
  "variation": {
    "shaft_pm_mm": 0.006,
    "bore_pm_mm": 0.010,
    "radial_shift_mm": 0.007,
    "axial_shift_mm": 0.5,
    "min_radial_gap_mm": 0.008
  }
}
```

1. Let `D` and `d` be measured bore and shaft diameters. Add the two symmetric **diameter** half-widths to get `t`. Check both `D − d − t` and `D − d + t` against the specified diametral limits.
2. Add the extra **relative radial** displacement to the measured offset. Check this sum against `max_offset_mm`. Subtract it from `(D − d − t) / 2` to get the least one-sided gap. Compare that value with `min_radial_gap_mm`.
3. Keep the measured lengths fixed. Translate the bore interval along the shaft axis by both extremes of `axial_shift_mm`. Check the smaller intersection length against `min_overlap_mm`. This accounts for a shaft that projects past a bore.
4. Inspect the limiting check and its signed margin in `mates.csv` and `part_mates.csv`. A negative reserve beyond numerical round-off fails. Nonparallel axes and positive-volume clashes are separate rejection reasons.

For `kind` equal to `distance`, prescribe `min_mm` and `max_mm` for the nearest surfaces of two solids. Optional `variation` requires both `closing_mm` and `opening_mm`. Compare the measured gap minus closing and plus opening to the limits. A closure larger than the gap produces a negative reserve even with a zero lower limit. A nearest-surface distance cannot identify a particular pair of faces.

These are rigid checks at a prescribed pose. A budget applies only to its named interface. Check the source of each position bound, dependencies across a pattern, datum errors, tilt, form, wear, heat, distortion, retention and the insertion path separately. Use a specific contact model for interference fits. Review swept clearances for motion. The exploded view is illustrative.

## Flat profiles

For a prismatic article set profile_axis to local X, Y or Z. The runner orients thickness along +Z, puts the bounding minimum at the origin, writes a millimetre DXF for straight segments and full circles, reopens it and verifies the extrusion against the reoriented local STEP. A blind pocket cannot pass a through-cut comparison. Review local datum, contour chart, process allowance, tool clearance, surface treatment, tolerances and inspection before generating production instructions. Use [manufacturing guidance](manufacturing.md) for additional features and process checks.

## Change control and test evidence

Run design_audit.py with the five current identity fields and current giving the study output directory relative to the case. Place the audit case at the common project root containing the study directories and original dependencies. Preserve their relative paths. For revision comparison add prior and reason. Use different revision or configuration identifiers. Inspect changes.csv and recheck.csv. The tool conservatively lists all selected metrics for review. Compare geometry with change.py and reopen dependent work under lifecycle.py. A change review stays open until reviewed.

For comparison against physical evidence supply measurements_csv, origin, basis and limits. Each limit is an object with load, id, unit and max_error. The CSV header in order is machine,revision,component,component_revision,configuration,load,id,unit,observed,uncertainty,instrument,record. Use one row per identified observation. The acceptance statistic is absolute prediction error plus the supplied nonnegative absolute uncertainty, in the same unit as the check. Treat uncertainty as a declared bound. Each requested measurement must be present. Use exercise for numerical tests. Only measured data from a traceable test can support a physical comparison. A label alone cannot establish authenticity. Correlate synchronized channels and calibrated video measurements separately as needed.

For an exploratory correction, specify [training loads and independent test conditions](robust-design.md#independent-test-conditions). Keep the original error table and review the uncertainty allowances.

## Reference assumptions

The shaft adapter uses a symmetric stepped simply supported beam with a centered distributed load. It checks reactions, two mesh levels and center displacement against virtual work. See [Duke University beam elements](https://people.duke.edu/~hpgavin/StructuralDynamics/StructuralElements.pdf). Euler–Bernoulli assumptions can be poor for short, thick sections. The roll example keeps the conservative uniform-journal bending screen separate from this illustrative model. Neither establishes loaded strip thickness or assembly resonance. The frame and panel profiles are geometric studies. Fastener, bearing, drive and barrier envelopes require detailed interfaces, retention, attachment, guarding, maintenance and independent structural verification. See [SKF 22209 E](https://www.skf.com/uk/products/rolling-bearings/roller-bearings/spherical-roller-bearings/productid-22209%20E) for the named bearing. Other ratings and all prices are exercises.
