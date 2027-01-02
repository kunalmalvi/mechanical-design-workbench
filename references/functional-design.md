# Load paths, component selection and service access

Start with the decision. The examples in this guide use different models. Treat their values as teaching inputs. Copy the equations or input structure only after checking that the support conditions, interfaces and limits match your product.

| Decision | Adapter | Profile | Reusable input |
| --- | --- | --- | --- |
| Where do the forces and moments go? | `loadpath` | Core | [Three connected interfaces](../assets/cases/loadpath.json) |
| Which combination carries every declared load? | `transmission` | Core | [Drive study](../assets/cases/design-drive.json) and [catalogue](../assets/cases/stage-catalog.json) |
| Can the actual mounting pattern carry load and admit tools? | `assembly.mounts` and `loadpath` | Engineering | [Through bolts](../assets/cases/design-mount.json) and [exercise kits](../assets/cases/mount-kits.json) |
| Will the hub fit, transfer torque and come off again? | [Machined connections](couplings.md) | Engineering with CAD, core replay | [Key and spline](../assets/cases/design-coupling.json) |
| Will the assembled drive hold its ratio and transfer the peak torque? | [Coupled drive](drivetrain.md) | Engineering with CAD, core replay | [Drive and fits](../assets/cases/design-drivetrain.json) |
| Will a gear pair meet speed, play and strength limits in its installed position? | [Involute gears](spur.md) | Core with dimensions, engineering with CAD | [Spur pair](../assets/cases/design-gear.json) |
| Which shaft size meets fatigue, key transfer, bearing life and speed limits? | [Rotating shaft](rotor.md) | Core with dimensions, engineering with CAD | [Keyed drive](../assets/cases/design-rotor.json) |
| Can a cantilever carry changing forces without excessive damage or loss of stability? | [Member checks](member.md) | Core for direct dimensions, engineering for STEP or CalculiX | [Five stock sections](../assets/cases/design-member.json) |
| Can a joint stay closed and resist slip when the load reverses? | [Paired joint checks](preloaded-joints.md) | Engineering | [Fastener selection](../assets/cases/design-fastener.json) and [kits](../assets/cases/fastener-kits.json) |
| Which process meets the drawing and budget at this volume? | [Route selection](routing.md) | Core | [Machining](../assets/cases/design-routing.json) and [sheet fabrication](../assets/cases/design-fabrication.json) |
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

## Generate a through-bolted interface

Start with the [study](../assets/cases/design-mount.json) and [catalogue](../assets/cases/mount-kits.json) together. From an existing project directory, use `python "$S/scripts/workbench.py" --workspace . seed joint mount` to copy both. Replace the exercise data with reviewed dimensions, limits and sources. Retain surrounding parts even if they carry no load. Their position may determine whether the hardware can be installed.

For each connection that must retain preload through reversal, add [paired force states and a joint specification](preloaded-joints.md). A mount without `joint` retains its original support checks.

### One pattern, three uses

1. In `assembly.mounts` give each group an `id` and absolute `xy_mm` site pairs in assembly coordinates. The `upper` and `lower` names refer to occurrences. Each must use its own unrotated, single box definition. Translations are allowed. The bottom of the upper blank touches the top of the lower blank. Model several joints with distinct pairs of blanks. Use separate explicit features for stepped stock, shared blanks, tapped holes, washers or tilted fasteners.
2. The workbench cuts both blanks in their local frames. It adds `IDBolt1`, `IDNut1` and subsequent pairs in pattern order. The bolt head sits above the upper plate and the nut below the lower plate. It checks interference and locates each shank, both through bores and the nut bore in the reopened assembly and individual STEP files. Stock mass comes from drilled volume and density. Supply optional `bolt_kg` and `nut_kg` as sourced unit masses to include them. An unknown mass keeps the total open.
3. Bind each group once in every validation `loadpath` tree using a node such as `{"id":"Support","parent":null,"mount":"Clamp"}`. The solver sets the node origin at X = Y = 0 on the contact plane. Site XY stays in the assembly frame. Use absolute XYZ for applied forces. An applied load must reach each mount directly or through its children. The generated coordinates and ratings replace manual node inputs. The solver checks equilibrium and emits the occurrence ID with each site force. A standalone CAD run does no load analysis.

### Inputs and decisions

Each group has a `hardware` object with `source`, `revision`, `material` and dimensions in mm. Use `shaft_mm` for smooth shank diameter, `bore_mm` for the plate hole diameter and `length_mm` for the under-head length. Supply `head_af_mm` and `nut_af_mm` across flats and both `head_height_mm` and `nut_height_mm`. The two hexes are regular prisms. The matching cylindrical nut and shank represent the nominal interface. No physical threads, thread runout or chamfers are modeled.

Give `ratings` the signed support limits and `basis` from [fastener demand](#fastener-demand). Keep dimensions and ratings for each kit together in a revision-controlled catalogue. Document the allowable interaction, material, preload assumptions, support and load factors independently. Confirm that both directions of load are valid for the actual joint.

Supply all `limits` in mm. Positive reserve is available margin. Each gate remains independent.

| Check | Inputs and interpretation |
| --- | --- |
| Fit | `shaft_pm_mm` and `bore_pm_mm` are bilateral diameter half ranges. Half the smallest diametral clearance less measured offset and `radial_shift_mm` must cover `min_radial_gap_mm`. The largest diametral clearance must stay within `max_diametral_mm`. |
| Stock | `min_edge_mm` is material remaining to the closest free edge of either plate. `min_web_mm` is material between neighboring bores. Subtract the maximum bore radius and the radial shift at each affected edge. `drill_depth_mm` is usable through-cut capacity per separate blank after breakthrough and setup allowances. |
| Seating | Require room for the outer hex corners on both blanks. The smaller half width across flats less maximum bore radius and shift must cover `min_seat_mm`. Verify the actual bearing face, local stress, chamfers and burrs separately. |
| Grip | Subtract both thicknesses and nut height from the under-head length. The resulting projection plus and minus the aggregate `stack_pm_mm` must stay within `min_projection_mm` and `max_projection_mm`. Include length, thickness and nut variation in that budget. |
| Tool | `head_tool_mm` and `nut_tool_mm` are maximum **outside diameters** of full straight access envelopes. Check the required internal drive size, extension length and socket depth separately. Each tool must enclose its hex corners. Its radius increases by `tool_allowance_mm` and `radial_shift_mm`. |

Use a conservative radial shift covering both bore location relative to stock and hardware relative to the bore. Include any additional relative motion of obstacles in the tool allowance. Recheck extremes with [combined variations](robust-design.md#combine-operating-and-manufacturing-variations) if needed. Flat stock provides a fixed seat. Holes crossing an edge, touching or intersecting each other are outside this model and stop generation. Screen impossible dimensions before CAD.

### Read the evidence

- `assembly/mount_checks.csv` gives grip, projection, signed stock and tool size margins. `mates.csv` and `part_mates.csv` retain the measured fit decisions. Compare them with the site IDs in `validation/LOAD/ANALYSIS/bolt_sites.csv`.
- `assembly/access.csv` gives the closest obstacle and remaining gap for every side on each STEP representation. Each cylindrical tool sweeps continuously from its seat past the assembly bounds in +Z for the head and −Z for the nut. It excludes its own two blanks and fastener pair. All other solids including adjacent fasteners remain fixed. A blank gap means no other obstacle exists. Contact or separation at or below 0.0000001 mm fails the tool check.
- `assembly/output.json` preserves the resolved plan and all obstacle distances. Core verification regenerates the pattern and decisions from the case and measurements, then repeats the site force calculation. Keep the independent manifest digest. Rerun the engineering profile for a fresh geometric measurement.

The access model assumes a straight approach and a coaxial tool. It does not cover hand access, wrench swing, handling the blanks, tightened joint behavior or the full assembly sequence. Use `service` for other paths. Review preload, slip, prying, opening, thread engagement and strength, substrate capacity and fatigue before making a product decision.

## Size a supported drive

Use [spur](spur.md) for actual teeth, centre tolerances and installed phase. Use `workbench.py seed drive drive` or run the [drive case](../assets/cases/design-drive.json) beside its catalogue. `transmission` models one unshifted external spur pair on parallel Z shafts. The pinion center is at X = 0. The wheel center is at positive X equal to the nominal center distance. Both have Y = 0. `mesh_z_mm` is the common gear mid-plane.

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
