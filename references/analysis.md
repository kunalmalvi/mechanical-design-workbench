# Analysis and verification

Use [machined couplings](couplings.md) for shaft retention, keyways, spline geometry, thermal intervals and withdrawal checks. Use [drivetrain](drivetrain.md) when bending changes the mesh, bearing life depends on several duty blocks or shaft retention controls selection. Use [spur gears](spur.md) to compare ratio, involute contact, backlash and tooth stress against the assembled geometry. Use [rotating shafts](rotor.md) for stepped geometry, fixed-direction radial forces, steady torsion and first bending speed on two bearings. For combined tip loads on a straight rectangular cantilever, see [Changing forces, fatigue and buckling](member.md). Check the support and load model before adapting the example.

## Plan the case

Identify the engineering decision and output quantities first. Record geometry and material revision, units, boundary conditions, load paths, applicable regimes, governing equations, simplifications and acceptance criteria. Inspect mesh and boundary assignments visually. Verify a simple limiting case, then compare three mesh or time resolutions where feasible. Record degrees of freedom, quantity of interest, relative change against the finest result and cost. Treat convergence as quantity-specific. Residual convergence alone does not measure discretization error. Compare with independent evidence, repeat with important input bounds and show uncertainty.

## Static solid analysis with solid.py

Require NumPy, SciPy and a Gmsh executable, compatible shared library or Python binding. mesh.py isolates the mesher. Set OPENBLAS_NUM_THREADS=1 and OMP_NUM_THREADS=1 for small cases if oversubscription is a problem. Start with one watertight STEP volume in mm. Confirm dimensions after import. Run `{"step":"part.step","h_mm":4,"mesh_only":true}` and inspect mesh.log and surfaces.json. Identify each intended surface by ID, location and area. Recheck after any remesh.

For the local 110 mm slider rod use the following illustrative case only when it matches the actual geometry.

```json
{"step":"rod_local.step","h_mm":3,"E_MPa":200000,"nu":0.3,
 "supports":[{"box_mm":[[-5.1,-5.1,0],[5.1,5.1,6]],"axes":"xyz"}],
 "loads":[{"box_mm":[[104.9,-5.1,0],[115.1,5.1,6]],"force_N":[-25,0,0]}]}
```

For a single flat support or load, prefer the [geometric plane selector](manufacturing.md). Each surfaces.json now records the outward unit normal for flat groups, the area-weighted centroid, area and bounds. Automatic refinement refuses numeric surface tags. Replace tags with plane or a reviewed selection box. Existing single-mesh studies still accept tags.

A box selects complete meshed surfaces contained within opposite corners. Alternatively replace box_mm with `"surfaces":[7]` using real tags from that geometry. Confirm boundaries.json including areas, centroids and IDs. A support fixes the listed Cartesian components to zero. A vector is a total force uniformly spread over selected faceted area. This bore case idealizes full fixation and full-bore traction. It cannot predict unilateral bearing contact, pin stresses or fatigue life. Check net force and moment, displacement direction, free residual, strain energy and CAD-to-mesh volume. Check constrained rigid modes, distortion and inadequate thickness resolution. Look for solver errors and invalid geometry despite a zero return code.

Use the built-in solver for small, homogeneous, isotropic linear elasticity in mm, N and MPa. It uses four-point integration on straight-sided quadratic T10 tetrahedra, consistent surface loads and sparse direct solution. Mesh size targets the first-order facets. Refinement controls curved geometry error. Direct solution is capped at 66,000 DOF and can exhaust memory sooner. Read solution.npz for nodal fields, reactions and Gauss stresses. Inspect field.vtk in ParaView. Use solid.inp as a separate CalculiX input deck. Record external solver execution only after running that solver and checking logs and result fields. The deck alone proves no such execution.

For contact, plasticity, large rotation, anisotropy, preloaded joints, transient impact, thermal stress, buckling or fatigue, use a suitable solver and model. Preserve load sequences, friction, preload scatter, geometric imperfections, temperature curves, fatigue details and interface behavior. Evaluate stress away from singular corners and point constraints. A changing peak at a singularity cannot establish strength. Compare deflection or section stresses with a beam, axial or energy calculation. For a tension check, use a rectangular bar with x restrained on its x=0 end, y on the y=0 plane, z on the z=0 plane and total tensile force on the opposite end. Compare axial extension FL/EA and stress F/A.

## Steady channel CFD with flow.py

```json
{"length_m":0.04,"height_m":0.01,"rho_kg_m3":1000,"mu_Pa_s":0.02,"drop_Pa":1.2,"nx":32,"ny":16,"blocks_m":[[0.01,0,0.015,0.0025]]}
```

Use this model only for steady, constant-property, incompressible Newtonian planar laminar flow with repeated geometry along x. Pressure decreases by drop_Pa per period. Walls are stationary and no-slip. Each optional solid rectangle uses [xmin,ymin,xmax,ymax] in metres, aligned to cell edges away from the periodic seam. Leave one connected fluid region. Model blockage changes at fixed physical dimensions when refining. The staggered finite-volume solver uses central diffusion, first-order upwind momentum convection, a pressure gauge and Picard iteration. Up to 16,000 cells. Optional relaxation in (0,1], iterations and tol control nonlinear convergence.

Check iterations.json, pressure gradient, flux spread, local continuity, Reynolds number and resolved wall gradients. Inspect cells.csv and flow.npz. Pressure is gauge pressure including the imposed gradient. Flow is per unit out-of-plane depth. Remove blocks for the exact parallel-plate mean velocity Δp H²/(12 μ L). Compare profiles and flow, then refine both axes together. Exclude developing inlets, unsteady wakes, end effects, turbulence and heat transfer from this model. Use the appropriate solver for those effects.

For a workbench study with `flow` or flow `convergence`, run [verification](operations.md#replay-a-decision) against the original case and receipt. It reassembles the staggered operator, removes the imposed pressure gradient from the saved gauge pressures and checks the momentum defect, flux, local divergence and cell averages. Inspect the grid mask for blocked passages. A small algebraic residual can coexist with a large discretization error.

For general CFD, derive the fluid volume, check leaks, label patches, characterize Re, Ma and relevant dimensionless groups, identify moving domains, sources, operating points and property laws. Establish consistent pressure reference and inlet/outlet data, backflow and wall conditions. For turbulence, match layer spacing and wall treatment to the selected model. Resolve wakes, shear layers and narrow passages. Check mesh quality, mass, momentum and energy balances, force histories and transient time resolution. Supply a complete version-specific case and run commands. Consult installed examples and official docs for solver syntax. Separate geometry, meshing, setup, execution, convergence and validation.

## Simulation accuracy

Start with the [free vibration study](../assets/cases/design-peak.json). The decision depends on the largest excursion over time. Plot resolution alone can hide the governing event.

### Read a transient

`samples` controls the uniformly spaced rows in `response.csv`. For design checks read `max_abs_x_m.0`, `max_abs_v_m_s.0` or `max_abs_a_m_s2.0` for the first coordinate. Indices start at zero. Keep the sampled maxima for diagnostics. The energy residual is sampled separately. Review force history, bandwidth, energy and initial conditions.

The solver restarts at each force knot and checks both endpoints. Within each accepted step it probes the dense solution at quarters and refines sign changes of velocity, acceleration and jerk. Acceleration and jerk come from the equations of motion and the force slope on that segment. The peak search also includes all reported samples. Multiple turns within one probe interval can still escape detection.

| File | Review |
| --- | --- |
| `peaks.csv` | Compare each located peak, its time, the sampled peak, the previous level, the estimated numerical allowance and any independent solution. Equal maxima may have different times. |
| `integration.csv` | Inspect actual step counts, step ceilings, tolerances and component maxima at every level. The first level has no comparison. |
| `response.csv` | Inspect displacement, velocity, input work, dissipation, stored energy and the balance residual. |

Optional controls go inside the `dynamics` case.

```json
{"peak_control":{"relative_tol":0.00001,"max_refinements":2}}
```

These defaults allow two refinements after the first solve. Set `max_refinements` from 1 through 4 and `relative_tol` strictly between 0 and 0.1. The initial step ceiling covers at least 32 steps per fastest linear period and 16 across the duration. Each force segment gets at least four steps. Use `max_step_s` for shorter events. Each refinement halves the global ceiling and tightens the integrator tolerance by eight down to its floor. Cubic springs also require an estimated tangent phase step no greater than π/12 at the probes.

For each peak, take the largest of four times the last absolute change, eight times the final integrator relative tolerance times the peak, 128 machine epsilons times the peak, and any analytical discrepancy. A free, undamped linear single coordinate has a separate finite-window sine and cosine solution, including the zero-stiffness limit. Every peak allowance must fit the relative target. These are empirical checks. They cannot certify every continuous extremum. For sensitive decisions, change the method, inspect modal content and compare with independent evidence.

### Find a resonance

Add a `frequency_response` object to the same case for a linear in-phase sinusoidal force. Its amplitudes are independent of the transient load history.

```json
{"frequency_response":{"low_Hz":1,"high_Hz":31,"force_N":[2],"points":9}}
```

Supply one real amplitude in N per coordinate. Choose 5 to 2049 base points, default 65. The sweep solves the complex dynamic stiffness system. It checks band edges, undamped frequencies, damped pole neighborhoods and local maxima on two grids. A single coordinate also receives the analytical resonance frequency when in range. Inspect `frequency.csv` for displacement amplitudes and normalized force residuals. Use `peak_harmonic_m.0` to check the maximum forced displacement. `peak_frequency_Hz` locates the observed maximum and does not carry a frequency error bound.

Compare the two searches. The displacement allowance uses four times their difference with a relative floor of 1e−10 or 128 machine epsilons times the worst conditioning scale, whichever is larger. A singular system withholds a finite peak. Poor conditioning, residual above 1e−8, failed optimization or unresolved amplitude changes require review. An undamped pole can be singular even if a particular force does not excite it. Inspect modal participation and measured damping. Nonlinear frequency response, transient startup and general complex forcing require a different analysis.

### Protect a decision

A standalone `NUMERICALLY_UNRESOLVED` result needs investigation. For a design study check `integrity.numerical_checks` and `model-checks.csv` for all candidates, including rejections. The comparison uses the absolute margin after the separate declared physical allowance. When the estimated numerical allowance reaches that margin, selection stops for review. Objective intervals include the largest numerical allowance over the evaluated loads in addition to declared bounds. Check `candidates.csv` and `integrity.ranking.rivals`.

This protection applies to refined transient peaks, harmonic displacement amplitudes and [final mesh metrics](robust-design.md#mesh-evidence). It covers direct capacities and study requirements and objectives using multiplicative units, arithmetic, `abs` and positive integer powers through eight. Unsupported propagation and feeding an uncertain value into a later solver trigger review. Challenge deltas, measured data, energy residuals, natural frequencies and other solver outputs need their own justified tolerances. Agreement between calculations is separate from validation on real equipment.

## Dynamics and new physics

Use dynamics.py for coupled translational coordinates in SI. Input symmetric mass, damping and stiffness matrices, state vectors, and rows [time_s, F1_N, ...] interpolated linearly. M must be positive definite. Optional cubic_N_m3 adds per-coordinate hardening springs.

```json
{"M_kg":[[2]],"C_Ns_m":[[0]],"K_N_m":[[200]],"x0_m":[0.01],"v0_m_s":[0],"forces_s_N":[[0,0],[1,0]],"samples":101}
```

Inspect response.csv for displacement, velocity, work, dissipation and balance. Check zero-force conservation, static deflection and frequencies. For this single DOF check x=0.01 cos(10t) m. Repeat with smaller max_step_s, tighter rtol and denser samples. For stiff problems try method Radau. Sampling can miss extrema.

For custom systems, derive a dimensionally consistent state and constitutive laws. Reuse dynamics.integrate(rhs,state,end,n,max_step,rtol,method) for smooth initial value problems, or implement the necessary conservative spatial discretization, events, constraints or implicit solve in a project script. Never evaluate code strings from a case file. Write checks for sign, rest state, conservation, manufactured solutions and resolution. Save intermediate fields, actual convergence history, model source and inputs. Test the code before handing it back. For experimental correlation match sensor position, loading, bandwidth, filtering and clocks before comparing waveforms.

Primary references for verification include the [Gmsh manual](https://gmsh.info/doc/texinfo/gmsh.html), [MIT parallel plate flow](https://ocw.mit.edu/courses/2-25-advanced-fluid-mechanics-fall-2013/1a114d602956fa0dd328155f9b45f93d_MIT2_25F13_Couet_and_Pois.pdf) and [NASA CFD verification guidance](https://www.grc.nasa.gov/www/wind/valid/tutorial/tutorial.html). Confirm current tool syntax and governing standards for each job.

## Structural natural frequencies with modal.py

Reuse the same STEP, h_mm, E_MPa, nu and supports as solid.py. Omit loads and supply density_kg_m3 and modes (1–30). Include solid.py and mesh.py. The constrained generalized eigenproblem uses a consistently integrated T10 mass matrix and N-mm-s units. Compare mesh volume times density with returned mass_kg. Inspect modes.npz, mode shapes, residuals, orthogonality and first_Hz. Track corresponding shapes across mesh refinements, especially close modes. Compare with operating orders, gear mesh and transient spectra. Frequency separation targets require an actual excitation and response basis. These modes exclude attached drives, joint flexibility unless explicitly modeled, preload and damping. For a check with zero Poisson ratio and symmetric lateral restraints as in the bar tension example, compare the axial mode against √(E/ρ)/(4L) in SI with a fixed and a free axial end.

## Coupled temperatures with thermal.py

```json
{"nodes":["motor","case"],"ambient_C":25,"capacitance_J_K":[300,500],"ambient_W_K":[0,10],"links":[["motor","case",20]],"phases":[{"duration_s":30,"heat_W":[300,0]},{"duration_s":30,"heat_W":[0,0]}]}
```

Specify constant node capacities, node-to-ambient conductances and links [node1,node2,W/K]. Supply actual heat losses per node and phase. Omit initial_C for periodic operation or provide one temperature per node for a transient. Inspect temperatures.csv and repeat with more points_per_phase to resolve peaks. Check storage change, equilibrium at mean heat load and heat rejection. Validate thermal resistances, contact losses, flow assumptions and local temperature limits. For hydraulic dwell overheating investigate relief/bypass losses and unloading before sizing a cooler. A lumped calculation cannot resolve local fluid or semiconductor hot spots.

### Between temperature samples

Read `sampled_peak_C` and `peak_upper_bound_C` in node order. The difference is `peak_gap_K`. For a maximum temperature requirement bind the node's upper bound, for example `"peak": ["peak_upper_bound_C.0", "degC"]` in the [cooling study](../assets/cases/design-thermal.json).

- If the upper bound meets the limit, the modeled interval is covered to numerical precision.
- If a sampled value exceeds the limit, the model predicts a violation.
- If only the upper bound exceeds it, the study cannot demonstrate compliance at that resolution. Double `points_per_phase` in a new run and compare again. Keep the original limit fixed.

**A reproducible check.** Start two nodes at 100 °C and 0 °C in a 0 °C ambient. Give each a heat capacity of 1 J/K, a 1 W/K path to ambient and a shared 1 W/K link. Set the heat inputs to zero for 4 s. With two intervals, the second node reaches only 6.64 °C at the hottest saved point. Its continuous solution `50 (exp(−t) − exp(−3t))` reaches 19.25 °C at about 0.55 s. A 15 °C limit therefore fails. The [regression](../tests/test_core_integrity.py) checks this solution at three resolutions.

For constant conductances and piecewise constant heat, capacity scaling gives independent exponential modes. Each mode is monotone within a phase. Summing the larger endpoint of each signed modal contribution gives an upper envelope on that interval. It can overestimate the true maximum when different contributions peak at opposite ends. This method uses floating-point arithmetic and covers the modeled nodes only.

Use `node_energy_balance_J` and `max_abs_energy_balance_J` to check integrated input minus net conduction and change in storage. Over the entire network, input energy should equal `heat_to_ambient_J` plus `cycle_storage_change_J`. The solver uses analytic phase integrals. A periodic case should return to its initial temperatures. Verify material properties and actual heat sources separately.

See [Machine studies](machine-studies.md) for integrated cases and [Evidence identity](evidence-identity.md) for revision-controlled project results.
