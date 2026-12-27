# Verification, integration and production studies

## Run a case

Use caseio.py with the chosen script and its imports. Copy only the needed example and its inputs from assets/cases into a new work folder. Never change installed resources. Use the active installation directory for S. Examples are numerical regression fixtures. They establish behavior for named inputs and must never serve as real project evidence. Use Python 3.12 and the dependency profiles below.

```bash
cp -R "$S/assets/cases" study
cd study
python geometry.py
python "$S/scripts/align.py" align.json runs/placement
python "$S/scripts/motion.py" motion.json runs/motion
python "$S/scripts/convergence.py" bar.json runs/bar
python "$S/scripts/structural.py" field.json runs/field
```

The motion case intentionally crosses an obstacle between the endpoints. Expect CLEARANCE_VIOLATION. Keep motion.csv and clearances.csv distinct. Each job uses a fresh output directory. Check all warnings, status fields, verification_failures and physical acceptance criteria before interpreting results. Run toolchain.py in the same environment. Missing native executables, compile failures, exhausted motion bounds and absent measurements remain unresolved.

- Base packages for these studies include NumPy 2, SciPy, SimPy, Pint and rainflow. The design profile also uses CadQuery, Gmsh, PyVista, OpenMDAO, SALib and their dependencies. Install external solvers separately according to [toolchain setup](toolchain.md).
- If running from the version-controlled distribution, use its requirements.lock for the core or engineering.lock for all Python workflows. Use pip install --require-hashes -r with the chosen lock in a clean Python 3.12 environment. Neither profile bundles native software, vendor licenses or controller hardware.
- Add basis_files to track related drawings, solver configuration, hand calculations and independent test records. Load models from trusted project copies only. Keep machine credentials and sensitive production information outside deliverables. Do not connect to hardware, control networks or production services.

## Geometry and motion

Use the [manufacturing checks](manufacturing.md) for feature measurements, profiles, STL topology, drawings and geometric load selection. A saved run with NOT_CHECKED cannot be used as a successful project measurement.


- cad.py matches global-coordinate solids one-to-one after STEP export. It compares center and bounds at 0.00001 mm absolute tolerance, then total nonoverlap volume at the greater of 0.000001 mm³ and one part in 100 million. Review tolerances for small or very large features. Coincident duplicate bodies have no independent feature identity. Check datums, intended rotations of symmetric solids, PMI and tolerances explicitly. freecad_check.py repeats the geometric comparison after saving and reopening an FCStd file.
- align.py fits a rotation and translation to at least three non-collinear corresponding points in mm. Confirm installed and local datum identity. Inspect residuals, cylindrical face axes, radii, positions and clashes. A cylindrical surface may be a bore, boss or fillet. Confirm its purpose in context. Check the actual joint degrees of freedom separately.
- motion.py rotates a single STEP body around a fixed axis and translates it in world coordinates with linear progress. The search adaptively bounds the unsampled change in distance using translation length and maximum rotational path length. A sample within the requested clearance plus numerical tolerance counts as a violation. A depth or evaluation limit yields an unresolved interval. Use separate segments or a validated kinematic model for other motions.

## Analysis, dynamics and optimization

| Runner | Example in assets/cases | Interpretation |
| --- | --- | --- |
| convergence.py | bar.json, flow.json | Run actual solid or flow models at successively smaller target element sizes or higher grid counts. Require increasing resolution and two consecutive changes within absolute plus relative limits. Include independent reference values and errors where possible. Inspect field histories and singularities. |
| structural.py | column.json, coupon.json | Generate and execute CalculiX B32 fixed-free buckling or C3D8 finite-strain coupon cases. Compare the first positive buckling factor with Euler load. Inspect true stress versus plastic strain inputs, nominal reaction, PEEQ, logs and solver increments. Validate complex contact or plastic assemblies in their own reviewed decks. |
| structural.py | field.json, fatigue.json | Use PyVista to inspect a legacy VTK point or cell field and peak location. For signed stress in MPa count rainflow cycles and half cycles, apply tensile Goodman correction and interpolate the S-N curve in log space. Reject extrapolation. Verify material, surface, mean stress, environment, duty and scatter independently. |
| multibody.py | multibody.json | Two planar links with a compliant, damped elbow. Check trajectory and energy including dissipation. Use dynamics.py for coupled flexible modes or a native multibody model for more joints and distributed flexibility. |
| optimize.py | beam.json | Screen rectangular cantilever sections by strength and tip displacement. Compare cost and mass on a Pareto frontier. Cross-check OpenMDAO sizing against the analytic optimum. Use SALib for independent uniform ranges and examine sensitivity confidence intervals and sample stability. |
| topology.py | top.json | Solve a fixed-grid plane-stress cantilever by filtered density optimization. Inspect residual checks, volume fraction, change tolerance, compliance history and density.svg. Rebuild boundaries, introduce practical feature sizes, remesh and verify stresses and interfaces. Never fabricate a thresholded density map directly. |
| fault.py | fault.json | Exact AND/OR enumeration for up to 16 independent event IDs. Reuse an ID for a shared cause. Examine minimal cut sets, log-weighted series targets and optional Arrhenius equivalent exposure. Establish activation energy, failure mechanism and operating range independently. |

For CFD use foam.py on a complete, reviewed case. The openfoam.json lid-driven cavity requires a compatible icoFoam distribution. Support for installed turbulence, multiphase, cavitation and conjugate heat transfer solvers depends on the distribution and case. Require suitable boundary conditions, phase or wall properties, convergence, integral balances, grid and timestep sensitivity and validation data. A terminal output file alone cannot validate a model. The coupled cylinder model below does not resolve spatial fluid-structure interaction.

## PLC and commissioning

- Use [PLC workflows](plc.md). Verify logical scan results and I/O status separately. A clean host run with no mapping remains UNMAPPED. Never close field I/O qualification with a symbolic test. When a supplied map has overlapping points, missing assignments or calibration exceptions, the aggregate status requires I/O review even if all logic scans match.
- twin.py uses MatIEC and a C compiler to run the generated ST instance at each exchange. A signed coil controls a metering valve serving a compressible chamber and a spring-return mass. Integration includes gravity-free axial motion, damping, compliant travel stops and ideal tank makeup. Use SI values and a period in milliseconds. Inspect hmi.csv, trace.csv, peak pressure, command transitions, feedback and alarm state. Repeat with smaller timesteps. Independently check response, stroke, pressure, actuator capacity, energy and stop behavior.
- Use twin.json as the nominal test. Set injections to {"blocked_supply":0} with expected_alarm 100 for the advance timeout or {"drop_permit":8} with expected_alarm 2 for running-permit loss. Other latched injections are stop, device_fault and stuck_extended. Indices start at zero. This is a process-control simulation with idealized sensors. Verify the target controller and all protective functions separately.
- plc_trace.py automatically tracks both source CSVs so a changed recording invalidates a submitted review. Re-run comparisons created before this upgrade. Confirm time alignment, acquisition provenance and signal identity before submitting.

## Manufacturing and lifecycle

- toolpath.py generates an offline facing path or audits the documented linear subset. Use toolpath.json for the input contract. A supplied file starts with G21 G90 G94, then one explicit XYZ move per line in G0 X… Y… Z… or G1 X… Y… Z… F… form. Unsupported modal syntax is rejected. The tool checks travel limits, rapid movement below clearance and conservative swept tool boxes against fixtures. Its preview.txt is an analysis artifact. Actual postprocessing needs verified work offsets, tool and holder geometry, fixturing, controller kinematics, removal simulation, setup review and authorized proving.
- production.py models serial FIFO operations with finite parallel machines, triangular processing time, independent rejection, retries and scrap. Inspect each replication, utilization and queue time. Compare alternatives at the same arrival process, resources and seed policy. The deterministic benchmark finishes ten units in 310 seconds.
- quality.py accepts balanced crossed gauge data with part,operator,trial,value. Use the supplied quality.json and measurement.csv. It retains the operator-part interaction and identifies negative variance estimates clipped to zero. Check measurement resolution and model adequacy. For Phase II SPC use model spc with measurements_csv holding contiguous group,value observations, unit, basis, baseline_mean, individual baseline_sigma and optional range_limits from a stable baseline. Investigate signals before capability analysis.
- lifecycle.py links change requests, supplier records, standards, PFMEA, control plans, APQP, PPAP, maintenance and validation. See lifecycle.json and RECORDS in the script for exact detail fields. Set required according to the product and customer. Open or rejected items require action and due. Reviewed records need a reviewer and keyed attachment locators. Unresolved links propagate upstream. Check current applicable standards, authorized clauses, change impact, validation and actual customer disposition separately. An empty findings list only verifies record structure and dependencies.

## External adapters and evidence

Use external.py for trusted local case directories only. Review all source, scripts, extensions and referenced data first. Native solvers may execute code. The copied work folder is not a security sandbox. Use an isolated engineering environment with no live interfaces. Require the exact installed backend, an input path relative to case_dir, reviewed_by, expected success_markers in the log and named fresh outputs. Fail on missing tools, pre-existing output paths and absent completion evidence.

| Profile | Exact backend and intended operation |
| --- | --- |
| openfoam_mesh | checkMesh -case on a completed mesh directory |
| linuxcnc_preview | Standalone rs274 batch interpreter with tool.tbl and a reviewed .ngc file. Inspect listing.txt and PROGRAM_END. Use rs274.json only for the bundled offline fixture. |
| elmer, aster, su2 | ElmerSolver .sif, run_aster .export or SU2_CFD .cfg. Check distribution-specific conventions and numerical results. |
| openmodelica | omc on a reviewed .mos batch script with declared simulation results |
| gazebo_sdf, ros2_bag | Static gz sdf validation or offline ros2 bag metadata inspection. No live ROS graph or robot control. |

Check each command against the installed version. Unsupported native packages remain explicit dependencies. Detect PyChrono with toolchain.py and develop model-specific integration if present. Treat FreeCAD CAM, full Gazebo execution and native PLC engineering as target-specific tasks. Do not claim those applications ran from discovery or a file conversion.

See [Machine studies](machine-studies.md) for integrated cases and [Evidence identity](evidence-identity.md) for revision-controlled project results.
