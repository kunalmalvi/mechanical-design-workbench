# Machined shaft connections

Use a coupling when the decision depends on how a part fits on a shaft, carries torque or comes off for service. Start with the [complete case](../assets/cases/design-coupling.json). A [drivetrain](drivetrain.md) adds duty, bearing and strength checks. A plain [assembly](general-design.md) can use the same geometry with an annular hub, without assuming gear loads.

## Start at the decision

1. Record the installed datum, free dimensions, signed torque history, allowable lost motion, hub travel and service space. Specify a source for material properties, groove factors and holding capacity at the operating speed. Use separate bounds for installation and service.
2. For a project copy run `python scripts/workbench.py seed reducer coupling`. Review the case and the [workspace procedure](workspace.md). The engineering profile builds solids. Core can replay the recorded observations against a separately preserved manifest digest. A successful calculation can still have an independent review hold.
3. Put the shaft and hub in `assembly.definitions` and `occurrences`. Add a `fit` mate from shaft to hub. Add one entry in `assembly.couplings` per machined pair. Each blank must have its own definition, density and one occurrence. Auxiliary IDs are derived automatically.
4. For a drive, reference the coupling ID from the relevant `connection`. Verify the screen and installed results, then inspect both STEP measurement sources and each exit direction. When every candidate fails, keep the rejection records and identify the limiting assumption before expanding the design range.

## Specify the interface

Use a `rotor` blank aligned with global +Z. Start with uncut lands. Shoulder fillets are supported outside the cut region. The hub is a `spur` gear or an unrotated `boss` with diameter, bore and height. A straight land must contain the hub and both grooves. The nominal hub and journal have one installed diameter. Keep other components and shoulders clear of the two ring grooves. Use a separate tool or explicit machined model for angled axes, hollow shafts or multiple hubs on one shaft.

| Input | Meaning |
| --- | --- |
| `id`, `shaft`, `hub` | Unique coupling ID and two occurrence IDs. Reserve suffixes `Key`, `Left`, `Right` and their corresponding part names. |
| `basis`, `material`, `revision`, `density_kg_m3` | Source and data for the separate key and split rings. The integral spline uses shaft material. |
| `kind`, `clock_deg` | `key` or `spline`. Angle of first radial centreline from global +X toward +Y, independent of the gear tooth phase. |
| `length_mm`, `width_mm` | Overall axial length and tangential width. The feature is centred under the hub. The key length includes both round ends. |
| `shaft_depth_mm` or `teeth` | Key depth below the pilot radius, or 2 to 64 equally spaced parallel-sided ribs on the pilot. |
| `hub_depth_mm`, `side_gap_mm`, `top_gap_mm` | Working height above the pilot, extra space on **each** hub slot side and extra space above the key or rib. The slot runs through the hub. |
| `min_rim_mm`, `max_lash_deg` | Minimum remaining wall to the gear root or outside of the hub and maximum total angular play on reversal at this interface. |
| `rings` | One matched pair. Supply `basis`, installed `outer_mm`, `split_deg`, `width_mm`, radial groove `depth_mm`, extra groove width `play_mm`, gap from hub face to groove `spacing_mm`, `max_float_mm`, `tool_mm` for the removal envelope diameter, `root_factor` for groove stresses and `capacity_N` per loaded side. |

The [keyseat and shaft design notes](https://gpambala.ac.in/wp-content/uploads/2018/03/Digital-Contents-Mechanical-Engg.pdf#page=61) give background on shear, bearing pressure and separation from other stress raisers. Use approved profile dimensions, tool radii and manufacturer ratings for the application. The generated hardware uses explicit dimensions and carries no implied catalogue designation.

## Check motion, strength and the export

With pilot radius R, working height h, width w and side gap g, the first top corner reaches a slot wall at the smallest positive angle t satisfying `(R + h) sin(t) + w cos(t) / 2 = w / 2 + g`. The check uses twice this angle for full reversal, verifies clearance at the top through take-up and measures the remaining wall to the far slot corner. This is nominal play at a centred pilot. Add wear, radial wander and gear backlash separately at a common reference shaft.

Both ring grooves permit motion. Total axial float is twice the sum of spacing and play. Let S be the straight length and B the face width. Use `S = length − width` for a key and the full rib length for a spline. Working overlap is the smaller of S and `(B + S − float) / 2`. Each loaded ring must independently carry the factored axial demand. Supply a derated limit for the actual shaft, groove, seating face, ring and speed.

A drive connection specifies `coupling`, `basis`, `factor`, `retention_N`, `shear_limit_MPa`, `contact_limit_MPa`, `root_shear_limit_MPa` and `root_factor`. Splines also need `sharing_ratio`. The solver derives engagement and count. A key reduces the bending core by twice the cut depth. Integral splines grow outward from the pilot, so the pilot is already the root. The beam resolves both ring grooves, conservatively bounds distributed inertia and includes the separate hardware as concentrated masses. Include purchased hardware and processing in fixed cost.

| Record in the selected assembly | What to review |
| --- | --- |
| `coupling_dimensions.csv` | Compare the reopened assembly and individual files. Inspect material volume, grooves, ring locations, slot and rib widths, end positions, areas and angular error expressed as arc length. Geometry comparison tolerances are numerical checks only. |
| `constraint_stages.csv` | Local rigid-body rank of ideal bilateral constraints after clearance take-up. Two pilot sections restrain radial translations and tilt. The loaded flank bounds spin. The stops bound axial travel. This local rank does not establish whole-machine mobility or rigidity. |
| `coupling_checks.csv` | Read measured geometry alongside engagement, lash, rim, float, local freedom and permitted exits. A negative linear margin, excessive angular play or no common exit rejects the assembly. |
| `service_routes.csv` | Left is −Z and right is +Z. Check the removal and reverse installation orders in **both** exports. Each path removes eligible fitted annular components on that end and the near ring before sliding the hub off. The key and opposite ring remain in place. |
| `mates.csv`, `part_mates.csv` | Inspect both installed dimensions and any separate thermal budget. |
| `drive_connections.csv`, `drive_sections.csv` in the analysis folder | Inspect signed duty, contact and shear, retention, groove and hub-root stresses. Plain assembly runs have no applied load verification. |

The service calculation sweeps the reopened outside contour axially beyond the assembly at fixed phase. It also checks shaft steps, cylindrical tool space and prerequisite annular parts. Positive intersection volume above 0.000001 mm³ blocks the path. Include surrounding hardware and guards in the model. A zero-volume touch can pass this nominal check. Provide tooling allowance and independently verify the actual method, removal force, elastic ring opening, plier access, wear and handling. The sequence covers hub service with an existing key and opposite stop. It does not establish an initial factory build sequence.

The split bands omit lugs. The key pocket has semicircular ends and a flat floor. Straight splines have square ends and parallel flanks. Confirm cutter access and runout, root radii, taper, slot tolerances, edge contact, centring, balance, fretting, stress concentrations and ring speed limits. Use a separate contact or fatigue analysis and physical evidence where these can govern.

## Temperature and fitted dimensions

Add `thermal` to any `fit` mate for a free-state diametral clearance check. Supply a `basis`, signed `free_clearance_mm` interval including size variation, service `allowed_mm` interval, `shaft_ppm_K` and `bore_ppm_K` expansion coefficients, and independent `shaft_delta_K` and `bore_delta_K` bounds relative to the reference state. All intervals use two ordered numbers. For calculated coefficients use `ppm/K`. Positive clearance means the bore is larger. Negative clearance means interference.

The linear model adds bore expansion and subtracts shaft expansion at the measured diameters. Take independent extremes, including negative changes. `hot_min_mm` and `hot_max_mm` report the resulting service range. Keep installed alignment and overlap checks separate. For a press drive the declared effective interference band used in the pressure calculation must cover the thermal result. A machined positive drive rejects predicted interference at the pilot. Check [bearing fit effects](https://www.skf.com/africa/en/products/rolling-bearings/principles-of-rolling-bearing-selection/bearing-selection-process/bearing-interfaces/selecting-fits), gradients, elastic distortion, axial expansion, bedding and loss of internal clearance independently.

## Allow for variation during service

Add `path_allowance` to a `couplings` entry to check distances as well as intersections. For example, put this object inside the connection.

```json
{"path_allowance":{"basis":"Illustrative transverse and axial envelope bounds for one setup","moving_mm":0.01,"obstacle_mm":0.01,"setup_mm":0.01,"min_gap_mm":0.01}}
```

Set nonnegative bounds on the maximum spatial displacement of each moving surface and each remaining obstacle, plus the relative setup error. Include the effects of rotation at the furthest relevant point, temperature, manufacturing and deflection as appropriate. Use the largest applicable bound for each group over the entire path and a positive residual gap. Their sum is the minimum nominal separation for every checked pair. The triangle inequality bounds the loss. The rule can be conservative when errors correlate.

Both STEP sources must leave the same route open. Inspect `nearest`, `closest_mm`, `required_mm` and `margin_mm` in `service_routes.csv`. An empty nearest entry means no external obstacle was present. A blocked shaft step remains a separate failure. See `coupling_measurements` in `output.json` for each measured pair. Detailed distance checks on teeth can be slow. Without this option the existing intersection test applies.

The check applies to external obstacles on the bearing, tool and hub sweeps. It excludes the intentional mating surfaces, the shaft and the connection's own hardware. Check working spline and key fits, ring removal, bearing pull force, tool actuation, angular phase and the actual disassembly sequence separately.
