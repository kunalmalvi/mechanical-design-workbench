# Load paths, component selection and service access

Start with the decision. The two examples in this guide use different models. Treat their values as teaching inputs. Copy the equations or input structure only after checking that the support conditions, interfaces and limits match your product.

| Decision | Adapter | Profile | Reusable input |
| --- | --- | --- | --- |
| Where do the forces and moments go? | `loadpath` | Core | [Three connected interfaces](../assets/cases/loadpath.json) |
| Which combination carries every declared load? | `transmission` | Core | [Drive study](../assets/cases/design-drive.json) and [catalogue](../assets/cases/stage-catalog.json) |
| Does the exported part meet the process rules? | `plate` | Engineering | [Service study](../assets/cases/design-access.json), validation step `process` |
| Can an operator withdraw a part or insert a tool along a specified route? | `service` | Engineering | [Service study](../assets/cases/design-access.json), validation step `withdraw` |

## Before solving

1. Pick a right-handed coordinate frame. Mark load application points, free couples, mounting locations, bearing stations and interfaces on the same revision. List loads absent from the calculation.
2. Identify the allowable design variables and approved supplier records. Define separate conditions for direction, speed, overload, duty and environment. Include relevant application factors in the loads or allowables and record where each factor enters.
3. Write a requirement for each mandatory decision. Set the limits before searching. Rank only acceptable alternatives. Costs cover only the priced choices in the objective.
4. Use [study commands](operations.md) or [recorded revisions](workspace.md). Inspect the controlling load and at least one rejected option. Check a governing quantity by another method and review every remaining hold.

## Transfer loads across interfaces

Run `python "$S/scripts/loadpath.py" "$S/assets/cases/loadpath.json" runs/frame` in a separate project folder. The standalone input is also the `case` for a `loadpath` analysis in either phase.

- `nodes` is a nonempty list. Each node has a unique `id`, an absolute XYZ origin `at_mm` and one `parent`. Exactly one root has a null parent. A child transfers its entire resultant to its parent. Use different nodes for known branches. Resolve unknown load sharing first with a stiffness or constraint model.
- Each applied load names an `id` and `node`. Give the absolute application point `at_mm`, the vector `force_N` and a free vector `couple_Nmm`. Include gravity, external thrust and support couples explicitly when relevant. Never enter both an applied force and its equivalent moment about a second point as separate loads.
- To transfer from A to B, keep the force F and add `(rA − rB) × F` to the couple. Sum child loads at each interface. `interfaces.csv` gives transmitted loads. `root_reaction_N` and `root_reaction_Nmm` are the opposite balancing reaction at the root origin. The solver checks the root sum against direct reduction of all original loads.

For the [example](../assets/cases/loadpath.json), the support reaction is `[0, −100, 250] N` and the reaction moment is `[8000, −26000, −13000] N·mm`. Changing the intermediate origin changes its moment. It must preserve the final reaction when absolute loads and the root stay fixed.

### Fastener demand

Add `bolts` at any node. Enter `xy_mm` as site coordinates relative to that origin, parallel to the global XY plane. The normal is +Z. Supply positive per-site `shear_limit_N`, `tension_limit_N`, `compression_limit_N` and a specific `basis` for them. Use an engineering-approved combined allowable for the actual joint. The example uses a linear envelope.

The plate is rigid and all sites have equal stiffness. Transfer the resultant to the site centroid. With centered site coordinates x and y, in-plane demand is the direct shear divided equally plus `Mz (−y, x) / Σ(x² + y²)`. For normal force, add `Fz/n` and solve `Σ(y N) = Mx`, `Σ(−x N) = My` for the minimum-norm bending component. This also handles patterns with nonzero product of inertia. A geometry unable to react the requested couple stops the calculation.

`bolt_sites.csv` reports signed normal and shear demand. Utilization is shear divided by its limit plus absolute normal demand divided by the applicable tension or compression limit. A ratio above one rejects the option. Negative normal demand describes a compression support at that location. Review the actual clamped surfaces and their load path. This calculation assumes bilateral supports. It cannot establish preload, opening, frictional slip, thread or plate strength, prying, fatigue or tightening torque. Use the [joint models](machine-studies.md) where applicable.

## Size a supported drive

Use `workbench.py seed drive drive` or run the [drive case](../assets/cases/design-drive.json) beside its catalogue. `transmission` models one unshifted external spur pair on parallel Z shafts. The pinion center is at X = 0. The wheel center is at positive X equal to the nominal center distance. Both have Y = 0. `mesh_z_mm` is the common gear mid-plane.

| Inputs | Interpretation |
| --- | --- |
| `input_Nm`, `input_rpm` | Nonzero driving torque with sign for direction, positive speed magnitude. The pinion always drives. |
| `module_mm`, `face_mm`, `pressure_deg` | Common module, effective loaded face width and reference pressure angle |
| `efficiency`, `basis` | Output efficiency in (0, 1] and documented assumptions. All modeled losses are after the wheel shaft. |
| `pinion` and `wheel` | Integer `teeth`, module-based `lewis_factor`, `tooth_limit_MPa`, `shaft_mm`, `E_MPa`, `G_MPa`, `shaft_limit_MPa`, increasing `supports_mm` along Z, `coupling_mm` and two `bearings` in support order |
| Each bearing | `kind` of `ball` or `roller`, `bore_mm` equal to the nominal shaft diameter, `dynamic_N`, `static_N`, `limiting_rpm` and destination `node` |
| Optional `mounts` | Same nodes as `loadpath` with optional additional loads. Four bearing forces are generated at their actual stations. Avoid duplicating them. |

### Calculation and checks

- With module m and tooth count z, pitch diameter is `d = m z`. Input torque T in N·mm gives signed tangential force `2T/d` on the wheel. Separating force is `|Ft| tan(α)`. The pinion receives opposite forces. Speed magnitude divides by the tooth ratio. Useful torque multiplies by ratio and efficiency. Review upstream and downstream torque reactions separately.
- Reference gears use unit addendum, 1.25 m dedendum and standard centers. The root wall check uses nominal root diameter `d − 2.5 m`. The rack undercut screen requires `z sin²(α) ≥ 2`. For reference radius r, add the two lengths `sqrt((r+m)² − (r cos α)²)`, subtract center distance times `sin α` and divide by base pitch `π m cos α` for transverse contact ratio. Reject ratios at or below unity. Add a project-specific reserve. The Lewis screen uses `|Ft|/(face × m × Y)`. Confirm the factor convention and tooth form. This estimates root bending only.
- For a solid circular shaft with one transverse point load P located a and b from its supports, `L = a + b`. Bearing loads are `P b/L` and `P a/L`. Peak bending moment is `Pab/L` and mesh-plane deflection is `P a² b²/(3 E I L)`. For diameter D use `I = πD⁴/64` and `J = 2I`. Combined static stress is `sqrt((32M/(πD³))² + 3(16T/(πD³))²)`. Twist uses `T × distance/(GJ)` between coupling and gear center. The reported maximum deflection compares gear stations. Off-center loading can put the maximum along the shaft elsewhere.
- Each bearing sees pure radial load P and constant speed n. Basic rating life in hours is `(C/P)^p × 10⁶/(60 n)` with p = 3 for balls or 10/3 for rollers. Compare each load with its static rating and each speed with its supplied limit. Add the project's own static reserve, life limit and speed reduction. The example bounds each steady condition separately. It does not combine duty fractions or predict reliability of the complete assembly.
- Inspect `shafts.csv`, `bearings.csv`, `interfaces.csv` and `bolt_sites.csv` in each selected load folder. For the example heavy case, 18 N·m divided by a 0.020 m pinion radius gives 900 N. The mounting couple is 900 N × 80 mm = 72,000 N·mm. The fixture checks this independently of the useful output torque.

Change architecture for helical or bevel gears, backdriving, overhangs, multiple transverse loads per shaft, compliant supports or significant coupling forces. Check dynamic amplification, tooth contact and wear, shaft fatigue, keys, fits, lubrication, alignment, housing deflection, limiting speed and thermal duty before releasing a drive. The solver sizes analytical sections. It does not create production gear teeth or qualify purchased equipment.

## Check a part and its service sequence

Use `workbench.py seed access access`. Put `plate` and `service` in `validation.analyses` after the assembly is defined. The selected STEP files are the geometry authority. A numerical failure rejects the trial. A malformed model or ambiguous geometry stops the run for diagnosis.

### Manufacturing

Use the [plate specification](manufacturing.md) and supply `occurrence` in place of `step`. The rectangular stock must have its installed minimum corner at the origin and top entry along Z. Include the process basis, minimum bore, web and edge and the relevant CNC or sheet rules. The check compares the expected solid with the reopened part, measures features, runs process limits and produces `detail.pdf`, `holes.csv` and `rules.csv`. Sheet profiles also generate a checked DXF. Allow for tool geometry, fixturing, tolerances, stock, surface treatments and inspection independently.

### Ordered access

The study binds every exported occurrence. Do not send a subset. Standalone `service.py` instead takes `bodies`, each with `id` and a local positioned `step`. Use one solid per body. Include all obstacles. Define a nonnegative `clearance_mm` and an ordered `steps` list.

| Step kind | Details |
| --- | --- |
| `remove` | Give the unique step `id` and installed `body`. Start at its installed pose and withdraw it beyond the original bounding box. It is absent from later steps. Leave a fixed reference body. |
| `tool` | Give the unique `id` and `envelope`, a box or cylinder with absolute `at_mm` in its working pose and optional `rotate_deg`. Withdraw it to clear space. The reverse path tests insertion. It leaves the part inventory unchanged. |

For either step, `path_mm` contains 2–100 XYZ **displacements** from that starting pose, beginning at `[0,0,0]`. Translation is piecewise linear with fixed orientation. The final body must clear the original assembly bounds by the specified clearance plus tolerance along at least one axis. Removed parts leave the work area. Model alternate staging explicitly. The tool must represent the full interference envelope. Confirm it reaches the intended feature.

For each moving and remaining pair, evaluate separation at endpoints and midpoints. If an interval covers travel s, its minimum sampled gap minus s/4 bounds the entire interval from below. Subdivide uncertain intervals. A sample at or below clearance plus numerical tolerance fails. Exhausting `max_depth` or `max_evaluations` without a proof also blocks selection. Defaults are 15 levels, 1,500 evaluations per pair per segment and `tolerance_mm` = 0.00001. Carry manufacturing variation in the clearance or geometry, separately from this numerical tolerance.

Inspect `sequence.csv`, `segments.csv` and `distances.csv`. Use `clearance_bound_mm` for the requirement. `minimum_sampled_gap_mm` alone cannot establish a continuous path. A complete pass includes `reverse_installation`, the reversed removal order and paths from cleared poses. Tool motions are checked separately. Contact, sliding fits, screw motion, applied forces, workspace beyond the end pose, human reach and safe isolation require further assessment. Use [swept motion](machine-studies.md) for prescribed rotations.

## Evidence and sources

The verifier reconstructs selected analysis inputs and repeats the new load calculations. It checks process measurements against the specified features, rules and part hash. It checks service step order, pair coverage, endpoints in the recorded travel coordinate, sampled gaps and the lower bound between adjacent samples. It does not rerun the CAD kernel. Retain the original digest independently. Use a new run for independent geometry verification.

- [Bearing rating life, SKF](https://cdn.skfmediahub.skf.com/api/public/0901d19680495562/pdf_preview_medium/0901d19680495562_pdf_preview_medium.pdf#page=36)
- [Beam deflection tables, University of Illinois](https://courses.grainger.illinois.edu/tam251/fa2017/BeamDeflectionTables.pdf)
- [Gear tooth bending, UNC Charlotte](https://engineering.charlotte.edu/academics/senior-design-program/engineering-toolkit/mechanical/gears/bending-stresses-in-gears/)
- [Bolt pattern force distribution, MechaniCalc](https://mechanicalc.com/reference/bolt-pattern-force-distribution)
