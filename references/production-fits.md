# Production fits and bore access

Use this check for straight, complete cylindrical features at a specified assembly pose. Each `fit` mate pairs an external cylinder on occurrence `a` with an internal cylinder on `b`. Use one mate for every critical location. The [two-pin fixture](../assets/cases/design-machining.json) also illustrates a repeated diameter and a nearby wall. Run `seed STUDY machining` in the [workspace](workspace.md). Use the engineering profile for CAD and either profile to replay a preserved study.

To compare machining options, add the [single-point boring analysis](boring.md). Its cut bands and error budget use the same bore specifications. The process check also considers the incoming opening before each cut.

## Choose the right model

- Use [ordinary fits](general-design.md#fit-and-gap-checks) for nominal checks and simple symmetric budgets. Use [machined connections](couplings.md) for interrupted key or spline seats. Those seats require different measurement and retention models.
- Use `manufacturing` on a `fit` mate for a clearance fit with through boring, fixed parallel axes and independent bounds. Omit `variation` and `thermal` on that mate to avoid applying size or temperature twice. Preserve approved clearance, axis offset and engagement limits. The assembled STEP represents the basic reference dimensions. Do not substitute a free interference fit.
- Establish the common fixture pose and datum transformation outside this calculation. Use `shaft_axis_mm` and `bore_axis_mm` points on the respective finite axes in assembly coordinates to select repeated features. The engine locates each cylinder in both exports, checks its surface sense and measures its diameter, centreline and axial extent.
- Obtain position callouts and datum precedence from the controlled drawing. Only a single cylindrical position zone per feature at RFS or MMC is supported. Use specialist review for composite frames, datum feature mobility, projected zones, tilt, pattern float, envelope rules, material deformation or interacting datum constraints. This is a functional calculation for the declared pose. It cannot certify a drawing to ASME Y14.5 or ISO GPS.

## Input contract

Put `basis`, `shaft`, `bore`, `datum_shift_mm`, `axial_shift_mm`, `min_radial_gap_mm` and `boring` inside `manufacturing`. Give the sources and reference temperature in `basis`. Bound residual relative transverse displacement by a disc of radius `datum_shift_mm`. Include pitch changes and registration error there. Bound relative axial translation in either direction by `axial_shift_mm`. Account separately for changes in engagement length. Retain nonnegative lower and upper diametral limits in the mate's `clearance_mm`.

Supply these controls for **each** side. All length fields use mm except surface texture in µm. Use `um`, `ppm/K` and `K` for expressions targeting roughness, expansion and temperature difference.

| Input | Meaning |
| --- | --- |
| `process`, `datum_frame`, `inspection` | Named manufacturing route, ordered datum frame and inspection method. Record the reference, gauge, filtering and sampling conditions in the method. |
| `deviation_mm` | Lower and upper **signed diameter** deviations from measured STEP size at the reference temperature. Include plating or finish stock exactly once. |
| `condition`, `position_diameter_mm` | `RFS` for a fixed diametral zone or `MMC` for a zone that increases with departure from maximum material. State the base zone diameter. |
| `form_radial_mm` | Independent adverse radial envelope allowance across all states. Exclude effects already included in size and position. |
| `ppm_K`, `delta_K` | Signed linear expansion coefficient in ppm/K and ordered temperature changes relative to the reference. |
| `ra_limit_um`, `ra_process_max_um`, `ra_uncertainty_um` | Specified Ra ceiling, upper indicated roughness for the proposed process and one-sided measurement bound. Source the process maximum independently. |
| `size_uncertainty_mm`, `position_uncertainty_mm` | Nonnegative half-widths on indicated diameter and indicated diametral position error. |
| `reading` | Optional paired records for a fixed design. Supply both sides together for a feature. Keep revision, individual part and instrument traceability. |

For a physical check, freeze the trial parameters first. Attach the matching record on each side. Do not apply a measured part to a search across different geometries. Example of a **synthetic** bore reading for the 10.08 mm option follows.

```json
{"trace":"Example bore L, synthetic 01","size_mm":10.080,"position_diameter_mm":0.011,"ra_um":0.60}
```

## Bound assembly clearance

For diameter `d` on the shaft and `D` in the bore, the maximum material sizes are the largest shaft and smallest bore. A position zone of diameter `t` consumes a radial budget of `t/2`. Under MMC add the feature's departure from its own maximum material size to `t`. Under RFS leave `t` fixed. The table records the external size plus its base zone and the internal size minus its base zone at maximum material. These are simplified geometric boundaries before independent form, pose and thermal terms.

For each pair of permitted reference sizes, calculate the service diameters with `size × (1 + ppm_K × 10⁻⁶ × delta_K)`. Position zones are evaluated at reference size. Bound any temperature effects on positioning in the datum budget. Compute

```text
offset = measured offset + datum shift + (shaft zone + bore zone) / 2
radial gap = (service bore − service shaft) / 2 − offset − shaft form − bore form
radial reserve = radial gap − required radial gap
```

Check the four size combinations at reference and all sixteen independent size and temperature corners. Keep coincident endpoints for traceability. Each expression is affine in any one variable with the others held fixed, so successive endpoint choices bound the entire box. Keep the MMC bonus tied to **the same size** as the thermal calculation. Combining minimum diametral gap and maximum offset from different rows can falsely reject a fit. Check offset, diametral bounds and radial clearance separately. Translate the measured bore interval to both axial limits and use the smaller overlap.

## Inspect the process and tool

Intersect the indicated size window with the specification narrowed at both ends by the size uncertainty. Require a usable base position window after position uncertainty. For a reading under MMC, credit only the departure guaranteed over the entire indicated size interval. Add position uncertainty to the indicated diametral error. Add Ra uncertainty to both the process bound and the individual reading. Inspect size, position and finish independently. Ra describes an average and cannot supply a peak-height allowance. See [maximum material condition](https://app.gdandtbasics.com/symbol/maximum-material-condition) and [surface texture parameters](https://www.mitutoyo.com/webfoo/wp-content/uploads/Surface_Roughness_Measurement.pdf#page=4) for terminology. Verify applicable drawing and inspection standards separately.

The `boring` record defines a coaxial through finishing operation on the **isolated finished workpiece**. Specify these inputs.

| Field | Use |
| --- | --- |
| `direction` | Unit XYZ vector pointing from the entry into the bore in assembly coordinates. Reverse it to inspect the other setup. |
| `bar_diameter_mm`, `holder_diameter_mm` | Swept diameters of noncutting bar and holder. The holder must be at least as large as the bar. |
| `usable_mm`, `overtravel_mm` | Axial distance from tip to holder face and travel beyond the measured outlet. |
| `setup_axial_mm`, `setup_radial_mm` | Additional adverse travel and bounded sideways error. Include alignment, radial runout and surrounding feature variation in the latter. |
| `min_gap_mm` | Positive residual tool clearance after setup error. |

Check the shortest distance from the extended measured axis to material through the entire workpiece. Reject a floor or tighter throat. Check the bar against both this passage and the smallest reference bore with form allowance. Sweep the holder from outside the workpiece to its deepest position including axial setup error. Require sufficient reach and separation for both bar and holder. Examine clamps, raw stock, cutting edges, deflection, tool life, cutting data, machine limits and chip removal separately. This is a clearance check only. Never use it as machine control code.

## Read the evidence

- Open `report.html` to compare the measured candidates. A negative reserve rejects the relevant trial. A screened candidate may never reach CAD.
- Under `search/ID/assembly` inspect `mates.csv` and `part_mates.csv`. Match `id`, `source` and `governing_corner` to `fit_corners.csv`. Use `radial_margin_mm` for functional clearance. The overall `margin_mm` compares signed checks in mm, including Ra margins converted from µm.
- Use `fit_limits.csv` for the indicated inspection windows, readings and per-side checks. `has_reading=false` identifies a plan only. The workspace holds that review for paired readings. Passing readings leave process qualification and independent checks open.
- Use `bore_access.csv` for direction, entry, reach and measured clearances. Check both sources. Replay recomputes the decision from recorded facts and compares every evidence row, including rejected trials. Keep the original manifest digest independently. A fresh CAD rebuild is needed to remeasure geometry.
