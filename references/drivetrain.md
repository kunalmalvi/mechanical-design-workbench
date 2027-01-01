# Couple a spur drive to its shafts and bearings

Use `drivetrain` to answer a design question that depends on the whole load path. For instance, a stiffer shaft can reduce backlash under load but a wider interference band can still overstress the hub. The [complete study](../assets/cases/design-drivetrain.json) contains one service cycle, two shafts, four bearing envelopes and two intermeshing gears.

## Start with the physical boundaries

1. Confirm the ratio, permitted rotation, torque and speed history, bearing layout, centre adjustment, installation tolerances, duty and required life. Separate actual operating data from assumptions. Use signed torque and speed at the driving port. Confirm that a positive motor power model applies.
2. Run `python scripts/workbench.py seed gearbox drivetrain` to copy the example. Edit the working copy. Keep the assembly dimensions and occurrences as the single source of geometry. Use parameter lists for available stock or approved alternatives and dimensioned expressions for dependent dimensions. A fixed housing must retain its prescribed shaft locations.
3. Run `machine.py preflight` and review the coverage. Run and verify in a new folder using the [operating procedure](operations.md). The complete search needs the engineering profile to generate STEP. The core profile can replay its receipts or evaluate a standalone resolved input with `python scripts/drivetrain.py INPUT.json NEW_FOLDER`. For standalone work supply `model` containing the resolved assembly, use numeric values and omit `measured`.
4. Inspect both `details.drivetrains` entries per study load, plus the independent STEP measurements. Check moments and power at one governing condition. Keep the failed options, the digest and the physical review items.

Use [spur](spur.md) for a pair without a support model, [rotor](rotor.md) for a shaft with multiple applied radial loads or disks, and [transmission](functional-design.md#size-a-supported-drive) for catalogue selection and mount reactions. The integrated calculation supports one steady external spur stage between parallel shafts. It does not resolve thrust, additional belt or weight loads, bearing or housing compliance, multiple gear stages, planetary trains or dynamic engagement.

## Connect the geometry once

The `screen` analysis defines `basis`, `mesh`, `input`, `output`, `duty`, `initial_alignment_mm`, `max_alignment_mm` and `costing`. The `validation` analysis names the same screen. Each screen requires exactly one installed validation. Keep distinct analysis IDs and use their top-level results in explicit requirements.

```json
{
  "id":"installed",
  "solver":"drivetrain",
  "case":{"from_screen":"sizing"},
  "read":{"loadedPlay":["max_backlash_mm","mm"],"traction":["connection_ratio","1"]}
}
```

The solver derives profiles and positions from `assembly` before screening. During validation, it reconciles the resolved profiles with the recorded assembly, including both shafts, both gears and all component masses, including any generated keys and rings. It requires compliant fit and rolling measurements from **both** the assembly STEP and the occurrence files. Substituting a second duty, editing a shaft dimension in validation or claiming a geometric measurement in the study is prohibited.

| Record | Inputs and assumptions |
| --- | --- |
| `mesh` | The [spur pair limits and materials](spur.md#pair-and-material-inputs). Omit gear profiles, placement, torque, speed and phase. The solver supplies these. `load_factor` multiplies the actual torque once when computing the design load. The supplied shaft factor and connection factor are separate strength margins. |
| `input`, `output` | Each identifies a `shaft` and `gear` occurrence, torque `port` at `start` or `end`, two ordered `bearings`, `rotor` ratings and one `connection`. All axes are parallel to global +Z. The line of centres may have any XY direction. |
| Shaft and gear | Each shaft is one solid `rotor` feature with straight lands, optional shoulder fillets and no pre-cut keyways. Each gear is a complete `spur` feature. Supply `density_kg_m3` on all four definitions. The model includes distributed shaft inertia and the calculated mass of the gear at its own mid-plane. |
| `rotor` | The [shaft material, notch and acceptance fields](rotor.md) including `notches` for all actual shoulders. Omit density, profile, speed, loads, bearings and disks. The load path supplies these. |
| Bearing geometry | Use one annular `boss` per bearing with `diameter_mm`, `bore_mm` and `height_mm`. Specify supplier `unit_kg` and `source` on the definition. The envelope represents installed size and rated mass. Internal raceways and rolling elements are outside the CAD model. |
| Bearing ratings | `id` matches the occurrence. Supply `basis`, `kind` of `ball` or `roller`, `dynamic_N`, `static_N`, `limiting_rpm`, `min_radial_N` and `max_slope_rad`. Update catalogue data when bore or operating conditions change. |
| Interfaces | Provide one `fit` per shaft to each of its three mounted components and a `roll` mate ordered input gear then output gear. Use assembled common diameters. Nominal line contact in CAD is distinct from free-part tolerances. Each seat must be coaxial, fully supported on one straight land and clear of other seats. Verify shoulder access, axial locking, bearing fits and housing separately. |
| `costing` | `basis`, `currency` (INR, EUR, USD, GBP or JPY), `shaft_per_kg`, `gear_per_kg` and `fixed_cost`. Supply rates per net kilogram. Include bought bearings, process costs and connection hardware in the fixed term. Mass covers the named components and generated connection hardware. |
| `duty` | Each block has a unique `id`, signed `torque_Nm`, signed `rpm` and positive `hours`. Both signs must match. Negative pairs describe reverse motoring. Zero-speed stall, braking and regenerative operation require a different model. Represent low-speed starting loads as specified snapshots. Acceleration torque must already be included. |

Every outer study load is a separate scenario, each with its own complete repeating duty. Keep all blocks simultaneous within a scenario's history. Use the `hours` entries as relative durations. Zero-speed dwell needs separate static checks. Adjust the interpretation of running hours when downtime is material.

## Follow the loads

Let $i=z_2/z_1$, $K$ be the service multiplier, $T$ the signed input torque in N·mm, $n$ input rpm, and $r_{b1}$ the pinion base radius. The ports see $KT$ and $iKT$ on shafts rotating at $n$ and $-n/i$. The mesh balances each port torque. The common normal load magnitude is $F=K|T|/r_{b1}$. Magnitudes of the normal load and radial support reactions therefore remain constant across centre conditions for each block.

The transverse force acts at the midpoint of the **common face overlap**. Gear inertia is placed at the centre of its own face. Both are referenced to the corresponding shaft datum. One elastic influence calculation per shaft is sufficient because the shaft sections are circular, the supports are rigid, and there is just one radial load plane on each shaft. The [beam calculation](rotor.md) integrates each span and enforces zero displacement at both supports. A reaction may reverse for an overhung gear.

### Deflection changes the working angle

For each tight, nominal and loose unloaded centre $a$, define $B=r_{b1}+r_{b2}$. With driving-point flexibilities $c_1,c_2$ along the force, the relative displacement magnitude is $s=F(c_1+c_2)$. In a frame aligned with the tooth normal, the projection perpendicular to the force stays at $B$. The projection along it increases by $s$. This gives the loaded distance $a'$ without a fixed-point iteration.

$$
u=\sqrt{a^2-B^2}+s,\qquad a'=\sqrt{B^2+u^2},\qquad
\alpha'=\operatorname{atan2}(u,B).
$$

The implementation rotates the force frame to match the displaced axes. The separating component is $F\sin\alpha'$ and signed tangential component is $\operatorname{sign}(T)F\cos\alpha'$. It checks displacement closure, both torque arms, signed reactions and moment balance. Use `housing_fx_N` and `housing_fy_N` with the global coordinates for the corresponding support load. Preserve the block and station together.

Gear faces follow the local shaft slopes as rigid planes. The alignment demand is the norm of the relative slope times overlap width plus the nonnegative installation allowance `initial_alignment_mm`. Compare with `max_alignment_mm`. The solver finds the nearest and farthest distance along the tilted face line and repeats the tooth and backlash checks over that range. The free assembly phase is checked separately. Under load the pair can rotate into flank contact. The calculation retains the worse demands from unloaded-centre geometry at peak torque and the displaced conditions.

This is a small-deflection model. The three unloaded centre positions are sampled. The calculation does not redistribute tooth load across a tilted face or model mesh stiffness, backlash impacts, crowning, housing distortion or thermal growth. Supply appropriate load factors and a justified alignment allowance. Escalate a close or edge-sensitive result to contact analysis and measurement.

### Shaft and bearing checks

For each shaft, use the larger absolute end torque and radial demand for elastic yield, displacement, twist and peak section stresses. Include zero in the signed torque history. Half the torque range sets alternating torsion and the midpoint sets mean torsion. Combine alternating equivalent shear with maximum fully reversed bending by the distortion-energy criterion, then apply modified Goodman with the supplied corrected endurance. This envelopes duty extremes. It provides no cumulative shaft damage or transient fatigue life.

The first bending speed includes gear mass and is checked at three mass integration resolutions. A refinement failure or overlap with the numerical speed allowance requires review. Verify gyroscopic behaviour, actual support stiffness, speed ramps and rotor balance separately.

For a bearing with block reaction $P_j$, duration $h_j$ and speed magnitude $n_j$, the revolution-weighted equivalent radial load, average speed and basic rating life are

$$
P_{eq}=\left(\frac{\sum h_j n_j P_j^p}{\sum h_j n_j}\right)^{1/p},
\qquad \bar n=\frac{\sum h_j n_j}{\sum h_j},\qquad
L_{10h}=\frac{10^6}{60\bar n}\left(\frac{C}{P_{eq}}\right)^p.
$$

Use $p=3$ for balls and $10/3$ for rollers. Each block contributes once. Static rating with its factor, minimum radial load, speed and slope are checked against their individual extrema. Basic rating life assumes radial loads only. Verify supplier speed, temperature, clearance, lubrication, contamination and mounting limits independently.

## Check a torque connection

For a [machined key or spline with two retainers](couplings.md), reference the assembly coupling by ID and supply only the strength fields described there. Keep the following standalone interface for press fits and strength-only comparisons.

All standalone connections need `kind`, `basis`, a `factor` of at least one and positive `retention_N`. This is a required simultaneous holding capacity at the hub. Axial thrust through the bearing arrangement is outside the model.

### Interference

Give effective diametral `min_interference_mm` and `max_interference_mm` in the free state, `friction_min`, `hub_limit_MPa` and `shaft_limit_MPa`. Account for dimensional variation, bedding, operating temperature and surface condition in the effective range. The installed solid uses a common interface diameter. Overlapping free-size solids would give a false installed clash.

For interface diameter $d$, gear root diameter $D$, seat length $L$, and effective diametral interference $\delta$, the open-ended elastic cylinder calculation uses

$$
H=\frac{D^2+d^2}{D^2-d^2},\qquad
p=\frac{\delta}{d\left[(1-\nu_s)/E_s+(H+\nu_h)/E_h\right]}.
$$

The shaft Poisson ratio follows from $E_s/(2G_s)-1$. Subtract and add a cosine pressure variation $2F(1+6|e|/L)/(\pi dL)$ at the two fit extremes, with $e$ the load eccentricity along the face. This idealized variation balances the side force and overturning moment. Loss of positive pressure rejects the connection without inventing a friction rating.

Minimum traction capacity is $\mu p_{low}\pi dL$. Required traction is the connection factor times the vector magnitude of circumferential force $2|T_{seat}|/d$ and axial retention demand. At the upper pressure, screen hub bore equivalent stress and shaft stress including torsion, axial demand and a conservative shaft bending envelope. The rim is approximated as an annulus. Local tooth loads, finite-length edge stresses, plasticity, fretting, hub splitting and installation force require separate verification.

### Keys and straight splines

Use `kind` of `key` or `spline`. Specify `engaged_mm` of straight load-carrying length, `width_mm`, `shaft_depth_mm`, `hub_depth_mm`, `shear_limit_MPa`, `contact_limit_MPa`, `root_shear_limit_MPa`, `root_factor` and independent `retention_capacity_N`. For splines give integer `teeth` and `sharing_ratio` so that at least one tooth participates. Use the minimum effective flank dimensions and a justified load-sharing bound.

The solver uses root diameter $d_r=d-2h_s$, effective tooth count $N$ and force per participating flank $2|T_{seat}|/(N d_r)$. It checks rectangular shear area, bearing area, torsional root shear and the separate retainer. For a key, the curved shaft surface reduces effective contact height. The shaft model uses the inscribed core across the full face, gross inertia mass and the specified root factor on bending and torsion. Without an explicit coupling the nominal CAD seat remains a smooth envelope. These are strength estimates. Detail the actual cuts, teeth, flank fit, centring method and retainer before releasing a drawing. For a machined shaft keyway use the separate [rotor feature](rotor.md#define-geometry-once).

For a separate connection run `python scripts/drive_joint.py INPUT.json NEW_FOLDER`. Supply `diameter_mm`, `hub_outer_mm`, `length_mm`, `torque_Nm`, `radial_N` and the `connection` object. For interference include `shaft_E_MPa`, `shaft_nu`, `hub_E_MPa` and `hub_nu`. Optional `eccentricity_mm` and `bending_Nmm` default to zero. A separate joint calculation provides no bearing or shaft-system assessment.

## Inspect the evidence

The files below are under `search/ID/PHASE/LOAD/ANALYSIS/`. Rejected cases retain available records. A blocked stage cannot supply downstream values.

| Records | Review |
| --- | --- |
| `drive_load_path.csv`, `drive_reactions.csv` | Applied vectors, shaft displacements, signed speed and torques, bearing reactions, simultaneous housing loads |
| `drive_mesh.csv` | Free and displaced centre distances, alignment, face extremes, pressure, contact ratio and backlash per block and station |
| `drive_shafts.csv`, `drive_sections.csv` | Bending speeds, refinement and governing checks. Use `cycle_ratio` for duty fatigue. The separate `fatigue_ratio` on individual section rows is the steady-torsion reference. |
| `drive_bearings.csv`, `drive_connections.csv` | Bearing duty totals and individual seat checks for each block |
| `drive_masses.csv`, `drive_limits.csv` | Variable cost, mass and signed decision context. The fixed term is in the input. A blank utilization indicates a geometric or contact failure without a valid ratio. |

Start with the `failed` and `guidance` fields in `output.json`. Check the actual failing row and change only a permitted design variable. Repeat the preflight, search and verification. The best candidate is conditional on the enumerated choices, material ratings, cost assumptions and selected operating model.

### Engineering references

- [SKF on rating life and equivalent bearing loads](https://www.skf.com/group/products/rolling-bearings/principles-of-rolling-bearing-selection/bearing-selection-process/bearing-size/size-selection-based-on-rating-life) and [NTN ball and roller bearing catalogue](https://www.ntnglobal.com/en/products/catalog/pdf/2203E.pdf#page=14)
- [Press and shrink fit theory](https://eis.hu.edu.jo/ACUploads/10526/CH%203.pdf#page=23) and [University of Michigan paper on the limits of the Lamé model](https://websites.umich.edu/jbarber/Paynter.pdf#page=2)
- [Key and spline load calculations](https://www.roymech.co.uk/Useful_Tables/Keyways/key_strength.html) and [factors affecting load distribution](https://www.roymech.co.uk/Useful_Tables/Keyways/Spline_Factors.html)
- [Involute geometry and gear strength references](spur.md#further-reading)
