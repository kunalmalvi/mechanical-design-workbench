# Machine studies and design changes

Use the engineering Python 3.12 profile with engineering.lock. CalculiX, MatIEC, Blender and a compatible C compiler are separate native tools. Run only reviewed local cases and software. Keep machinery, control networks and vendor services disconnected. Use the sample values to check software behavior. Establish the real design basis and catalogue data independently.

## Run an integrated example

Set S to the absolute directory containing SKILL.md. Use a fresh workspace and preserve every attempted configuration. For acceptance in a project, first follow [Evidence identity](evidence-identity.md). For an exploratory run, the examples below work directly.

```bash
cp -R "$S/assets/cases" studies
cd studies
python "$S/scripts/mill.py" mill.json mill
python "$S/scripts/viewer.py" viewer.json reviewed-view
python "$S/scripts/wireline.py" wireline.json wireline
python "$S/scripts/robot.py" robot.json arm
python "$S/scripts/joint.py" preload.json fastener
python "$S/scripts/stock.py" stock.json facing
python "$S/scripts/bending.py" bending.json bracket
python "$S/scripts/lattice.py" lattice.json lattice
```

Open mill/viewer.html in a WebGL 2 browser. The mesh data is embedded. No service or network is needed. Drag to orbit, toggle individual occurrences, change the exploded offset, inspect front and top views and reset. Use the STEP shapes for measurement. A color is a display choice. Bearing rings represent overall envelopes.

The following additional jobs use the native tools. Run each applicable command in the same studies directory. geometry.py must run only once in this copy.

```bash
python "$S/scripts/studio.py" studio.json studio
python "$S/scripts/joint.py" contact.json contact
python "$S/scripts/commission.py" commission.json commission
python geometry.py
python "$S/scripts/sweep.py" sweep.json swept
```

Read result.json for scope, status, verification_failures and actual values. A nonzero exit, FAILED.json, absent manifest, exhausted numerical budget or missing input remains unresolved. A screen that accepts one candidate does not establish the optimality of a real machine.

## Two-roll stand and die sequence

- [Mill](../assets/cases/mill.json) uses the [rolling pass model](industrial.md) and one geared drive per roll. Enter one consistent data source per candidate and the actual currency. Establish material state, draft, speed, friction, load factors, component ratings, allowable stress, bearing type, support locations and deflection budget before screening. Each candidate bearing bore sets the journal diameter.
- The screen uses static central loading, simple supports, the round journal section along the whole span and simultaneous nominal torsion. It independently integrates the bending compliance. The roller life calculation assumes a constant equivalent radial load and an exponent of 10/3. The drive power and gearbox capacity are screened per driven roll. Price ranks the feasible sets. The budget includes only the four bearings and two drives.
- Inspect alternatives.csv for every rejection. The example tests three bearings and two drives. The only passing combination has 45 mm journals and a 2.5 mm unloaded roll gap. Set allowable_MPa to 1 in a working copy to verify refusal of every alternative. An infeasible run must produce no new assembly. Do not loosen customer requirements to force a result.
- Confirm installed orientation, interfaces, overhang, shoulder fatigue, fit, thrust loads, roll flattening, mill spring, housing stiffness, thermal growth, alignment, guards and the drive duty separately. The assembly includes the rolls and bearing envelopes only. The nominal exit thickness is not a prediction of the loaded gap.
- [Wireline](../assets/cases/wireline.json) searches combinations of available die bores. It minimizes die count and then peak gross drive power subject to per-pass limits. Check transitions.csv and schedule.csv. Cross-check constant area times velocity at every pass. Missing the final die, excessive force or insufficient power can make the target impossible. Each destination die uses fixed input properties. Recompute route-dependent hardening, annealing, drawing heat, back tension, capstan slip, dancer behavior and real equipment limits before design acceptance.

## Geometry and engineering changes

| Runner | Working contract | Independent check |
| --- | --- | --- |
| viewer.py | [Viewer case](../assets/cases/viewer.json) with named, positioned STEP solids, colors and display offsets | Reimport assembly.step with cad.py and compare part count and volume. Inspect mating geometry in the fitted view. |
| studio.py | [Studio case](../assets/cases/studio.json) with an explode fraction and RGB hex colors | Blender Cycles uses a local data transfer and creates assembly.png. Compare orientation and visible parts to the same revision of STEP. |
| sweep.py | [Sweep case](../assets/cases/sweep.json) with shared time stamps and one solid per body | Every non-excluded pair is checked for each segment. The sample intentionally collides away from the endpoints. Use identical translations for a clear control case. |
| bending.py | [Bend](../assets/cases/bending.json) with straight tangent lengths, width, inside radius, thickness and turn angle from flat | Blank length equals the tangent lengths plus the turn in radians times the sum of inside radius and K times thickness. Inspect formed.step, flat.step and reopened flat.dxf. Calibrate the factor and validate springback and bend tooling. |
| stock.py | [Facing study](../assets/cases/stock.json) with the supported toolpath operation and grid pitch | A height map in stock.npz integrates removed volume. Halve grid pitch and compare. The example removes 5,000 mm³. No machine-ready commands, holder simulation or general five-axis removal. |
| lattice.py | [Gyroid](../assets/cases/lattice.json) with periodic cell size, field level, resolution and number of slices | Compare signed STL volume against integrated section areas. Change samples_per_cell and layers independently. A passed mesh still needs feature, support, material and slicer review. |

For sweep.py each pose is [translation X, Y, Z in mm, angle in degrees]. A missing poses array means fixed placement. Each axis and pivot are fixed in world coordinates. Rotation acts before translation. Use continuous, unwrapped angles. Each segment interpolates these four values linearly. The distance bound uses relative translation plus both angular paths times their enclosing radii. Three samples cover an interval to one quarter of its duration. If the bound cannot clear the required distance, the algorithm subdivides or returns UNRESOLVED. The bound applies only to the prescribed path. Account for link closure, acceleration, deformation, tolerance, drive error and unmodeled positions explicitly. Exclusions need a pair and reason and must be reviewed separately.

For change.py, use the same datum frame for both revisions. Keep the change request linked to lifecycle.py and re-evaluate the recorded dependencies. A sample case follows.

```json
{"component":"PL-104","old_revision":"A","new_revision":"B","old_step":"A.step","new_step":"B.step","request":"ECR-7","owner":"Design","impacted_checks":["LOC7","FIT2"],"volume_tol_mm3":0.001}
```

The runner localizes both added and removed material, reopens the difference files and checks volume balance. A moved hole can preserve net volume. The comparison does not authorize a change. A geometric match can coexist with changes to markings, tolerances or material.

## Structural and motion evidence

- [Contact](../assets/cases/contact.json) uses two axially guided C3D8 blocks, a gap, zero Poisson ratio and frictionless penalty contact. CalculiX solves the nonlinear closure. The independent reference uses series compliance of both blocks and the interface. Compare all increments and both reactions in contact.csv. Sensitivity to penalty and mesh is necessary for a real joint.
- [Preload](../assets/cases/preload.json) is a separate spring model. Use per-bolt loads. The bolt increment fraction is bolt stiffness divided by combined stiffness. After separation the bolt carries the external load alone. Check both preload endpoints, remaining clamp force and proof margin. Add prying, thread engagement, transverse loading, preload uncertainty, fatigue, temperature and the actual joint geometry separately.
- [Robot](../assets/cases/robot.json) calculates both-link inverse kinematics for the requested positive or negative elbow branch in the XZ plane. The inverse target verifies reachable geometry. The simulated motion starts from the specified initial state. The URDF describes geometry, joints and inertia. The MuJoCo XML includes the compliant elbow. Both files are loaded. The check compares the passive trajectory to an independent two-link model at each time sample. Inspect mujoco.csv, trajectory.csv, energy closure and timestep sensitivity. No powered control, contacts or real joint stops are inferred.

## Offline control and condition monitoring

[Commissioning matrix](../assets/cases/commission.json) compiles the generated Structured Text against the hydraulic plant. Inspect each run, its first alarm scan, alarm persistence, pressure and both command channels after a trip. Scans start at zero. Check normal, blocked supply, permit loss and stop. Shift the permit alarm window by one scan as a negative control. Record alarms and output commands separately from measured stopping time or safety validation. Review [PLC guidance](plc.md) before preparing target-specific work.

For condition.py supply a calibrated, uniform CSV with columns time_s and acceleration_m_s2. Use a fixed-speed segment with at least three complete windows and four revolutions per window. Establish a site-specific RMS threshold, bandwidth, calibration, load state and reference speed. Example input follows.

```json
{"file":"acceleration.csv","rpm":1500,"window_samples":4096,"rms_limit_m_s2":2.5,"basis":"Numerical exercise only"}
```

The tool measures AC RMS, the first three shaft-order RMS contributions and a linear trend. It identifies exceeded limits. It does not infer a bearing failure, predict remaining service life or authorize continued operation. Require corroborating sensor and inspection evidence.
