# Size and verify an external spur pair

Use `spur` when the decision depends on actual tooth counts, backlash, pressure, or the installed geometry. The [gear study](../assets/cases/design-gear.json) ranks integer pairs and face widths, then repeats the calculations with the exported parts. To start a separate working copy, run `python scripts/workbench.py seed reducer gear`.

Use [drivetrain](drivetrain.md) for a two-shaft assembly with bending feedback, torque connections and duty-weighted support life. For nominal gear forces, shaft and bearing catalogues, use [transmission](functional-design.md#size-a-supported-drive). For detailed shaft bending, keyways, bearing life and first bending speed, use [rotor](rotor.md). Transfer the **same simultaneous forces and torques** at their physical locations. The peak tangential and separating forces below occur at different centre distances. Select one station at a time and resolve signs in the recipient coordinate frame.

## Choose the decision and inputs

Establish the actual space, speed tolerance, centre adjustment, torque spectrum, allowable play, materials and process first. Keep speed, torque, tooth count and module independent until a physical constraint connects them. Identify fixed centres explicitly. A search over variable centres cannot establish drop-in compatibility.

- **Core calculation.** Use a `spur` analysis with numeric `pinion` and `wheel` profiles, `center_mm` and signed `axial_offset_mm`. Zero offset aligns the starting faces. An unmounted pair is centred in its backlash. Run a fully resolved analysis with `python scripts/spur.py INPUT.json NEW_FOLDER`. A ranked study can omit assembly and validation for analytical screening.
- **Engineering calculation.** Give each gear its own complete part feature. In validation replace both profiles and both placement inputs with `"occurrences":["Pinion","Wheel"]`, using actual occurrence IDs in driving order. Keep the same operating limits, materials and duty in both phases. Use shared expressions for variable dimensions. Mounting data are derived from the assembly. Use a `roll` mate for a measured check, plus a `fit` for each journal.
- **Selection.** Set ordered objectives and reject any violation in any required load case. Inspect `candidates.csv`, including the closest rejected alternatives. The optimum is limited to the enumerated choices, criteria and model. The selected study must pass independent receipt verification.

### Gear feature

| Input | Meaning |
| --- | --- |
| `shape`, `teeth` | `"spur"`, whole count 8 through 200. The rack undercut screen further restricts accepted counts. Either member may be the driver. |
| `module_mm`, `pressure_deg` | Common transverse module strictly between 0.05 and 100 mm, common reference pressure angle strictly between 10 and 35 degrees. No profile shift or helix. |
| `thin_mm` | Nonnegative **total** reduction in tooth thickness at the reference pitch, shared equally between flanks. Specify separately on each member. |
| `fillet_mm` | Positive circular root blend radius smaller than the module. It must leave a root gap and a working flank. |
| `face_mm`, `bore_mm` | Positive axial width and through diameter. Bore must lie inside the root circle. No added cuts, hubs, shoulders, keys or web relief in this feature. |

The input bounds define the calculation domain. Check the actual cutter, available stock, precision and geometric resolution separately. Impossible profiles, missing evidence or incompatible modules and angles stop the calculation. A clear limit violation rejects the candidate.

### Pair and material inputs

| Input | Meaning |
| --- | --- |
| `basis`, `input_Nm`, `input_rpm` | Documented duty, positive input torque magnitude and positive speed. Output speed is negative for the counter-rotating wheel. Speed alone does not change the stress model. |
| `target_ratio`, `max_error_ratio` | Target driven teeth divided by driving teeth, and maximum relative deviation as a fraction in [0, 1). Zero requires an exact ratio. |
| `center_tolerance_mm`, `thickness_tolerance_mm` | Symmetric ± bounds on centre distance and on **each** gear's circular pitch tooth thickness. Both members may reach the same adverse thickness together. |
| `min_backlash_mm`, `max_backlash_mm` | Positive ordered limits on total circumferential play at the working pitch. These differ from the normal gap measured on one flank. |
| `min_land_mm`, `min_rim_mm`, `min_clearance_mm` | Positive minimum tip arc after thinning and tolerance, radial stock from bore to root, and opposing tip-to-root radial clearance. |
| `min_contact_ratio`, `load_factor` | Required transverse contact ratio strictly above one, and applied force multiplier at least one. |
| `pinion_material`, `wheel_material` | Each needs `basis`, elastic modulus `E_MPa`, Poisson's ratio `nu`, module-based `lewis_factor`, `bending_limit_MPa` and `contact_limit_MPa`. Cite the condition, duty, factor convention and allowable basis. Use a valid factor for each tooth count or justify a conservative bound over the entire grid. |

Keep material grades, heat treatment, hardness, finish, thickness reduction and root geometry consistent with the factors. Include required design margins in the supplied ratings or load factor and document where each is applied. Treat an unsupported factor as an open decision.

## Reproduce the calculations

Angles in the following equations are in radians. With module $m$, tooth count $z$, pressure angle $\alpha$ and total thinning $s$, the reference, base, tip and root radii are

$$
r=mz/2,\qquad r_b=r\cos\alpha,\qquad r_a=r+m,\qquad r_f=r-1.25m.
$$

Define $\operatorname{inv}(x)=\tan x-x$ and $C=\pi/(2z)-s/(2r)+\operatorname{inv}(\alpha)$. A flank at roll parameter $t$ has radius $r_b\sqrt{1+t^2}$ and angle $C-t+\arctan t$ about the tooth centre. The opposite flank mirrors this curve. A tangent circular root blend joins either the active involute or its radial extension below the base circle. This construction gives an explicit root shape. A generated cutter trochoid may differ. The unshifted rack screen requires $z\sin^2\alpha\ge 2$.

The CAD builder converts an order-13 expansion of the involute to a Bézier edge. It checks a truncation and endpoint bound below $10^{-7}$ mm and shifts a repeated base control point by $10^{-6}$ mm to define the tangent when necessary. These are construction limits before kernel and STEP roundoff. An independent boundary integral checks the extruded volume including root, fillets, flank, tip and bore. The nominal profile includes the specified thinning.

### Backlash and interference

For working centre distance $a$, reference centre distance $a_0=r_1+r_2$, base sum $B=r_{b1}+r_{b2}$ and working angle $\alpha_w=\arccos(B/a)$, total operating backlash is

$$
j=\frac{a}{a_0}(s_1+s_2)+2a\left[\operatorname{inv}(\alpha_w)-\operatorname{inv}(\alpha)\right].
$$

Apply both thickness extremes. For positive play, $j/a$ increases with centre distance, so the adverse limits are the tight and loose endpoints. Also check both sides of the installed phase at the tight condition. The phase check assumes that the direction between the centres stays fixed.

Let $D=\sqrt{a^2-B^2}$ and $q_i=\sqrt{r_{ai}^2-r_{bi}^2}$. The active interval along the line of action on the driver is $[D-q_2,q_1]$. Both members must reach the pitch point, with entry beyond each usable involute start. The minimum contact ratio occurs at the loose endpoint.

$$
\epsilon=\frac{q_1+q_2-D}{\pi m\cos\alpha}.
$$

The tight end controls radial clearance and active flank entry. An additional conservative exclusion requires the opposing tip envelope to stay outside the complete blend radius at every angular position. A failed `tip_blend_envelope` screen calls for more detailed geometry review. It does not prove a physical collision.

### Strength

With input torque $T$ in N·mm, normal force $F_n=T/r_{b1}$, working tangential force $F_t=F_n\cos\alpha_w$ and separating force $F_r=F_n\sin\alpha_w$, use the actual axial face overlap $b$. The Lewis estimate for each member uses the greater of reference and maximum working tangential force, the load factor $K$ and that member's module factor $Y_i$.

$$
\sigma_i=\frac{K\max(T/r_1,F_{t,\max})}{b m Y_i}.
$$

At a position $u$ on the active interval, the two radii of curvature are $u$ and $D-u$. Use elastic half-space line contact with the entire normal load on one pair of teeth.

$$
R^*=\frac{u(D-u)}{D},\qquad
\frac{1}{E^*}=\sum_i\frac{1-\nu_i^2}{E_i},\qquad
p_0=\sqrt{\frac{K F_n E^*}{\pi b R^*}}.
$$

The minimum equivalent radius occurs at an endpoint because the product is concave in $u$. At either endpoint the radius increases with $D$. Compare approach, pitch and recess at tight, nominal and loose centres. The peak screens against each material separately. Invalid contact geometry blocks stress credit. Full load at the contact endpoints is a screening assumption. Edge contact, elastic load sharing, misalignment, local yielding and lubrication can change the actual peak.

## Verify the mounted teeth

Each gear starts at its lower axial face and extrudes along global +Z. Its first tooth points along local +X. Translate either axis in XYZ and use only Z rotation within one turn. For a driver at zero phase and a wheel on +X, start the wheel at `180 − 180 / wheel_teeth` degrees. The phase residual wraps by a whole tooth pitch. A shifted pair must retain positive side clearance.

Add this mate to `assembly.mates` alongside the bearing or journal constraints. Choose project-specific values.

```json
{"id":"Mesh","kind":"roll","a":"Pinion","b":"Wheel","stations":16,"min_gap_mm":0.04,"min_overlap_mm":11}
```

The engineering run reopens the assembly and individual STEP files, checks shape by intersection, and measures every tip arc, root arc and bore on the lower end. For the rolling comparison it projects both constant outer sections onto one plane, rotates the driver by successive fractions of one pitch and the wheel by the corresponding negative fractions of its pitch. It checks 8 through 128 equally spaced stations, excluding the repeated end. Specify a positive overlap and a minimum normal gap above 0.00001 mm. The measured gap must agree within 0.00001 mm with an independent normal-space tooth-thickness calculation. This numerical comparison applies to nominal CAD. The separate `spur` calculation checks backlash at tolerance extremes.

These measurements sample the two unloaded gear contours. They cannot establish continuous clearance to a housing, side parts or shaft features. Verify loaded alignment, runout, retention and the physical torque path separately.

## Read the evidence

- `details.gears` separates preliminary and mounted results by analysis and load. Compare tooth counts, speed ratio, face overlap, min/max backlash, minimum contact ratio, `governing_contact`, `bending_ratio` and `surface_ratio`. A strength utilization above one fails.
- In `search/ID/PHASE/LOAD/ANALYSIS/` inspect `gear_geometry.csv`, `gear_mesh.csv`, `gear_contact.csv` and `gear_ratings.csv`. Unavailable stages are omitted. Review `output.json` for reasons before interpreting absent stress values.
- In `search/ID/assembly/` compare `mates.csv` and `part_mates.csv`. Inspect the actual arc and station measurements in `output.json`. Open `viewer.html` or the STEP files to check the physical arrangement. Keep the manifest digest independently. Core replay recalculates the decisions from stored evidence. Fresh geometric measurements require the engineering profile.

This model covers one external parallel-axis pair at steady load. It supplies no ISO or AGMA rating, manufacturing approval, fatigue life, scuffing, thermal growth, noise or dynamic transmission-error prediction. Before release obtain the cutter-specific profile and tolerances, verify material and duty allowables, review applicable standards, and validate fits, contact pattern, backlash and operation under load.

### Further reading

- [MIT OpenCourseWare on gear geometry](https://ocw.mit.edu/courses/2-611-marine-power-and-propulsion-fall-2006/0cf4f32cc8e19e5f2db132701f54e475_25gear_geometry.pdf#page=3) and [Fairfield University on involute gearing](https://faculty.fairfield.edu/wdornfeld/ME312/Gears.pdf#page=7)
- [MIT OpenCourseWare on tooth bending](https://ocw.mit.edu/courses/2-007-design-and-manufacturing-i-spring-2009/70bbaae86e99ba362eda5ab415f32ad8_MIT2_007s09_lec12.pdf#page=30)
- [Union College on gear contact stress](https://rbb.union.edu/courses/mer419/content/data/Lectures/MER419%20L21%20Spur%20Gear%20Contact%20Stress.pdf#page=4)
