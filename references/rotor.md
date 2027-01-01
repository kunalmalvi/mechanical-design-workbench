# Size a rotating shaft

Use `rotor` for a **solid, straight shaft on two radial bearings**, with stationary transverse forces and balanced steady torques. The shaft may have multiple shoulders, overhangs, round-ended keyways and attached masses. The screen estimates the first synchronous bending speed for subcritical operation.

Use [drivetrain](drivetrain.md) for automatic force transfer across a spur pair and two supported shafts. For one isolated section use `component` with `rotating_shaft`. For nominal spur gear forces use [transmission](functional-design.md#size-a-supported-drive). Confirm the torque path and coordinate signs before transferring mesh loads. For nonrotating cantilevers under changing force use [member](member.md).

## Start a study

Copy the [shaft study](../assets/cases/design-rotor.json) with `seed spindle rotor`. Replace its example values with project data. Establish a common Z datum, bearing centers, the allowed diameter series, approved load cases, operating speeds, material condition, rated life, speed separation and deflection limits. Keep all sources with the study.

- For **CAD-linked sizing**, use the engineering profile. Place a complete `shape: rotor` feature in one part definition with `density_kg_m3`. Give its occurrence ID to a validation analysis. The occurrence may translate along any axis but must retain local +Z parallel to global +Z with no rotation. Station coordinates are measured from the first shaft end.
- For **analytical work**, the core profile accepts `profile` containing that same feature and `density_kg_m3` directly in the analysis case. Omit `occurrence`. A resolved case with numeric inputs can run through `python scripts/rotor.py INPUT.json NEW_FOLDER`. Use `machine.py` and a complete design study for ranked selection and replay.
- For **multiple operating conditions**, supply separate study loads and use dimensioned expressions. Every condition must pass. A separate case can test reversed torque as a steady state. Reversals over time, start-up cycles, shock, thrust, unbalance and changing duty require additional physics.

## Define geometry once

| Feature field | Convention |
| --- | --- |
| `sections` | Ordered positive `length_mm` and `diameter_mm` plus unique `id`. Adjacent diameters must differ. Use a single section for a uniform shaft. |
| `fillets` | One `id` and `radius_mm` per diameter change in order. Use an empty list for a uniform shaft. Each radius is positive and strictly smaller than the radial step. Neighboring rounds must leave a straight land. |
| `keyways` | Optional list of `id`, `start_mm`, overall `length_mm`, cutter `width_mm` and radial `depth_mm`. Each slot enters from +X, extends along Z and has a flat floor and two semicircular ends. Leave straight stock at both ends and avoid overlapping slots and bearing seats. |

The CAD generator revolves the section outline, rounds the smaller side of each shoulder and cuts the closed slots. It rejects additional operations on a bound shaft. Replay checks the profile and density against the resolved part definition. Generation verifies the assembly and individual STEP solids by intersection. A separate calculation checks volume using cylindrical stock, quarter-circle fillet additions and integrated slot removal from the curved surface. Inspect `assembly/viewer.html` and `assembly/parts/ID.step`. Check surface condition, runout, radii, tolerances and actual fits separately.

## Specify material, bearings and loads

| Input | What to supply |
| --- | --- |
| `basis` | Source, load frame, support assumptions, omitted effects, temperature, fatigue basis and limits. |
| `E_MPa`, `G_MPa`, `density_kg_m3` | Isotropic moduli and mass density. Density comes from the part in CAD-linked mode. |
| `endurance_MPa`, `yield_MPa`, `ultimate_MPa` | Increasing or equal positive strengths. Use fully reversed endurance corrected for relevant service, size, finish and reliability effects before notch factors. Bound all diameters and conditions in the search. |
| `factor` | At least one. Multiplies combined yield, fatigue, key shear and flank contact demand. Avoid duplicating factors already in the input. |
| `rpm`, `min_life_h`, `min_static_factor` | Positive shaft speed, minimum basic rating life for each bearing and minimum static capacity ratio of at least one. |
| `critical_factor`, `max_change_ratio` | Required first bending speed divided by running speed, strictly above one. Specify a maximum fractional change between the two finest inertia discretizations, between zero and one. |
| `max_deflection_mm`, `max_twist_rad` | Limits on lateral displacement anywhere along the shaft and the greatest difference in angular displacement between stations. |

1. Give two `bearings` in increasing Z order. Include `id`, `basis`, center `z_mm`, `width_mm`, `bore_mm`, `kind` (`ball` or `roller`), `dynamic_N`, `static_N` and `limiting_rpm`. Each bearing must fit a complete straight land of matching nominal diameter. Check the manufacturer's permissible abutment, minimum load, fits, lubrication and alignment.
2. In `loads` supply one row per simultaneous action with `id`, `z_mm`, signed `fx_N`, `fy_N` and `torque_Nm`. Use a right-handed frame. Include every external torque and balance their sum. Define all applied weight and process forces explicitly. Disk inertia and profile density do not add static gravity loads automatically.
3. For each keyway specify one torque-transfer load on its straight flank and set `keyway` to its ID. The torque application station is an idealized point. Other stations can carry direct couples. Model distributed transfer separately when it governs local stress.
4. Optional `disks` entries specify `id`, `z_mm` and `mass_kg` for attached translational inertia. Include relevant hub, gear and pulley mass. Do not count the shaft twice.
5. The `notches` mapping must have exactly one record per fillet and keyway ID. Each needs `basis`, elastic normal `Kt`, reversed bending `Kf` and elastic torsional `Kts`. Use a gross circular stress basis, with 1 ≤ Kf ≤ Kt and Kts ≥ 1. Supply geometry-specific values or a justified envelope over the grid. CAD does not determine these factors. A keyway also needs `shear_limit_MPa`, `contact_limit_MPa` and guaranteed `hub_contact_mm`. Use empty `notches` for a smooth shaft.

## Reproduce the calculations

**Reactions and bearings.** Solve force and moment balance in X and Y independently. Keep the signs on overhangs. The reported forces act on the shaft. Reverse them for housing loads. For radial load P and dynamic rating C, basic L10 hours equal 10⁶ (C/P)ᵖ / (60 rpm), with p = 3 for balls or 10/3 for rollers. Static utilization is `min_static_factor` × P/C₀. Check speed against each rating. Zero radial reaction stops the analysis. The calculation omits thrust, minimum load, contamination, lubrication factors and combined system reliability.

**Strength.** Split the shaft at loads, bearings, steps and both ends of each notch region. The bending moment vector is linear and its norm is convex on each interval. Check both endpoints on both physical sides of discontinuities. Use gross diameter d, bending magnitude M and internal torque T in N·mm. The nominal stresses in MPa are b = 32M/(πd³) and t = 16|T|/(πd³). With factor n, the two utilizations are

- Yield = n √((Kt b)² + 3(Kts t)²) / yield strength.
- Modified Goodman = n (Kf b / endurance + √3 Kts t / ultimate strength).

The bending stress is fully reversed at a rotating material point. Torsional shear is steady. Fatigue and yield can govern at different sites. Check direct transverse shear, very short spans, interacting notches, fretting, residual stresses and local contact separately.

**Key transfer.** For round-ended slot length L, width w, radius R and depth h, use only L − w of straight contact. Use the inner floor radius R − h as the torque arm. The smaller of guaranteed hub contact and √(R² − w²/4) − (R − h) sets the effective contact height. Divide the tangential force by effective length times width for shear and by length times height for mean pressure. Check actual key fit, effective flank engagement, load distribution, hub wall and retention.

**Displacement and twist.** Integrate both components of curvature M/(EI) on each interval, enforcing zero displacement at both bearing centers. Check external work against the integral of M²/(EI). Find the maximum radial travel using the endpoints and real stationary points of squared displacement. Integrate signed torque over GJ and retain the full angular range. Here I = πd⁴/64 and J = 2I. The stiffness idealization uses the smaller straight diameter in a fillet region and the concentric core diameter d − 2h under a keyway. This approximation does not capture directional compliance or local warping.

**First bending speed.** Represent distributed shaft mass by Gauss quadrature on each constant section. Use gross circular mass under a keyway and the enclosing diameter over an inside fillet, plus specified disk masses. Convert kg to tonnes for N, mm and seconds. For unit transverse loads at the inertia points, integrate each product of bending moments divided by EI. The product is quadratic between breakpoints, so Simpson integration is exact there. For the resulting flexibility matrix H and diagonal mass matrix D, the largest eigenvalue of √D H √D equals 1/ω₁². Convert with 60ω₁/(2π).

Compare quadrature orders 4, 8 and 12. The final change must meet the specified tolerance. The larger absolute change from the two refinements supplies a numerical allowance, also applied to the speed ratio using a reduced critical speed. An unresolved comparison or overlap with a decision limit requires review. This allowance excludes physical modeling error. The first mode estimates a synchronous critical speed for a slender beam with rigid radial supports. Use a rotor-dynamics model for bearing flexibility, disk rotary inertia, gyroscopic splitting, damping, higher excitation orders, run-up, coastdown or supercritical service.

## Review the result

Open `report.html`, then inspect the selected and rejected trial folders. The `--details` response gives `details.rotors` for each selected load and analysis. Trace the governing ratio, limiting bearing, physical section, notch, side, Z coordinate and mode allowance.

| File | Evidence |
| --- | --- |
| `rotor_spans.csv` | Signed end moments, transmitted torque, twist, peak travel and location for every span |
| `rotor_sections.csv` | Gross diameter, stress factors, combined stress and both strength utilizations on each side |
| `rotor_keys.csv` | Transfer force, effective area dimensions, shear and flank pressure when keys are present |
| `rotor_bearings.csv` | Reaction components, radial loads, life, speed and static checks |
| `rotor_speed.csv` | Inertia resolution, critical speed and changes |

Use top-level metrics in design expressions. These include `shaft_mass_kg`, `max_deflection_mm`, `max_twist_rad`, `min_life_h`, `first_critical_rpm`, `peak_bending_Nmm` and `peak_torque_Nmm`. The dimensionless checks are `yield_ratio`, `fatigue_ratio`, `key_ratio`, `deflection_ratio`, `twist_ratio`, `life_ratio`, `bearing_static_ratio`, `bearing_speed_ratio`, `critical_ratio` and `refinement_ratio`. The upper limit is one. A shaft without a keyway has no key table and zero key utilization.

### Method references

- [Fairfield University, shaft design and endurance corrections](https://faculty.fairfield.edu/wdornfeld/ME312/ShaftsHam.pdf#page=2)
- [SKF, basic rating life and bearing types](https://cdn.skfmediahub.skf.com/api/public/0901d1968044b819/pdf_preview_medium/0901d1968044b819_pdf_preview_medium.pdf#page=14)
- [RGPV, forces and stresses on sunk keys](https://www.rgpv.ac.in/campus/ME/Unit%202%20-%20Machine%20Component%20Design.pdf#page=17)
- [Beam vibration and mass representation](https://groups.seas.harvard.edu/courses/es128/Finite%20Element%20Analysis%20pgs%20387-412.pdf#page=21)

The exercise values and the simplified key, stiffness and inertia models are workbench assumptions. Use project-specific evidence before applying them to a component.
