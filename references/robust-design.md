# Designing for variation, life and production

Use this guide when a nominal calculation gives the wrong decision once loads, dimensions, production losses or test uncertainty are included. Start with the [general study workflow](general-design.md). Choose the smallest model that addresses the decision. Document each load, source, unit, limit, permitted change and missing check.

| Decision | Start here | Evidence to inspect |
| --- | --- | --- |
| Can the limits hold across an entire range? | [Spring](../assets/cases/design-spring.json) | `bounds.csv` and `sensitivity.csv` |
| Will a standard part actually substitute? | [Bearing](../assets/cases/design-bearing.json) and [catalogue](../assets/cases/bearing-catalog.json) | Each screen criterion, rejected options and original supplier records |
| What does one acceptable unit cost? | [Brace](../assets/cases/design-brace.json) | `capacity.csv` and `route.csv` |
| Does the numerical answer settle as the grid changes? | [Flow](../assets/cases/design-channel.json) or [solid bar](../assets/cases/bar.json) | `refinement.csv`, `trends.csv` and structural `boundary_drift.csv` |
| Does a correction work on unseen conditions? | [Measurement audit](general-design.md#change-control-and-test-evidence) | `residuals.csv`, `calibration.csv` and `holdout.csv` |

Use the core interpreter for the numerical examples. Structural meshing needs the engineering profile. For a standalone analysis, save the resolved inputs as JSON and run `python "$S/scripts/variation.py" case.json new-output`. Substitute `component.py` or `route.py` as needed. Inspect `result.json` and `verification_failures`. Inside a design study, use `solver`, `case` and `read` as in the examples. The design engine rejects a failed analysis even if the particular metric read by the caller meets its limit.

## Bounds and sampling

This standalone input asks whether the smallest gap meets 0.8 mm when dimensions come from drawings with different units.

```json
{
  "basis": "Drawing limits for a housing and insert at the same temperature",
  "inputs": {
    "housing": {"unit": "mm", "low": 2.8, "nominal": 2.9, "high": 3.0},
    "insert": {"unit": "um", "low": 1800, "nominal": 1900, "high": 2000}
  },
  "responses": [
    {"id": "gap", "expr": "housing-insert", "unit": "mm", "min": 0.8, "max": 1.2}
  ]
}
```

The interval is 0.8 to 1.2 mm. Both endpoints are inclusive and leave zero margin. Check form, position, thermal growth and measurement uncertainty before deciding whether this is adequate. Do not spend a tolerance twice if another model already includes the same variation.

- Give 1–32 named inputs, with `low ≤ nominal ≤ high`. Fix an input by setting all three equal. Use up to 32 responses. Supply at least one of `min` and `max` per response. Read `responses.gap.lower`, `responses.gap.upper` or `responses.gap.margin` in the declared output unit.
- Use multiplication, division, addition, subtraction, unary signs, `abs` and positive integer powers through eight. A denominator spanning zero stops the analysis. Use multiplicative units and explicit temperature differences. Supply physical constants as named inputs. Expressions cannot call arbitrary code.
- Arithmetic uses rational intervals after conversion of the parsed numbers and unit scales. Each operation encloses its result. Decimal display bounds round outward. Repeated variables can give wider enclosures than the attainable range. For example, `x-x` loses dependence. Simplify the expression or justify a tighter method. A failed enclosure means the model has not established compliance.
- Each sensitivity span varies one input over its allowed range with the others held nominal. Compare spans within a response. Interactions and dependent inputs require additional study.

To estimate yield, add this optional top-level field only when its process assumptions are supported.

```json
{
  "sampling": {"distribution": "independent_uniform", "samples": 8192, "seed": 7321, "confidence": 0.95}
}
```

Use 100–200000 independent trials and an unsigned 32-bit seed. PCG64 draws one vector per varying input in name order. All responses share the same trial vectors. `pass_ratio` counts draws meeting **every** response for this one analysis. `lower_pass_ratio` is the [one-sided exact binomial lower bound](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm). It quantifies sampling uncertainty under the assumed distribution. It does not cover uncertain distributions, dependence, measurement bias or physical reliability. Do not combine separate load percentages as independent events. Samples never override failed bounds.

## Component calculations

Set `kind`, `basis` and a design `factor` of at least 1. Use positive capacities and avoid applying the same allowance twice. The [component module](../scripts/component.py) reports demand divided by capacity. Every returned ratio must be at most one. For the column, the elastic range ratio is a model validity check. Apply documented material properties, process corrections and service derating before interpreting a pass.

| Kind | Inputs beyond common fields | Assumptions and checks |
| --- | --- | --- |
| `rotating_shaft` | `diameter_mm`, `bending_Nmm`, `torque_Nmm`, `Kt`, `Kf`, `Kts`, `endurance_MPa`, `yield_MPa`, `ultimate_MPa` | Fully reversed bending and steady torque on a solid round section. Use corrected endurance. Alternating stress is Kf × 32M/(πd³). Equivalent mean stress is √3 Kts × 16 abs(T)/(πd³). Check modified Goodman and peak elastic von Mises stress with Kt. Excludes variable histories and axial load. |
| `compression_spring` | `wire_mm`, `mean_diameter_mm`, `active_turns`, `G_MPa`, `free_mm`, `solid_mm`, `reserve_mm`, `force_N`, `allowable_MPa` | Guided close-coiled round wire. Rate is Gd⁴/(8D³n). With C = D/d the Wahl multiplier is (4C−1)/(4C−4) + 0.615/C. Compare corrected shear with the allowable and deflection with available travel. Verify ends, guide friction, fatigue, surge and manufacturable spring index separately. |
| `elastic_column` | `E_MPa`, `area_mm2`, `inertia_mm4`, `length_mm`, `effective_factor`, `compression_N`, `proportional_MPa` | Centric Euler capacity π²EI/(KL)² using the adverse axis and justified end restraint. Reject the model when critical stress exceeds the proportional limit. Check local modes, crookedness and eccentricity separately. |
| `fillet_weld` | `leg_mm`, `effective_length_mm`, `shear_N`, `allowable_MPa` | Equal legs at 90°, effective throat leg/√2, uniform direct shear. Check the weld group, base metal, fatigue, inspection and governing code separately. |
| `sliding_wear` | `coefficient`, `normal_N`, `sliding_m`, `hardness_MPa`, `area_mm2`, `allowance_mm` | Archard volume in mm³ equals dimensionless coefficient × normal load × sliding distance in mm / hardness. Average depth assumes uniform wear. Require data representative of the surface pair, environment and lubrication. |

Review [shaft loading](https://www.me.psu.edu/sommer/me360/n10_shafts.pdf), [elastic stability](https://ocw.mit.edu/courses/2-002-mechanics-and-materials-ii-spring-2004/9aebe9fc6669d928aa716a5033cc9c9f_lab_1_s04.pdf) and [wear models](https://recruitment.nitsri.ac.in/Department/Mechanical%20Engineering/WEAR.pdf) alongside the service conditions. These screens do not establish compliance with a product standard.

### Supplier substitutions

The [bearing study](../assets/cases/design-bearing.json) compares the specific NSK records linked from the catalogue. The nominal envelope, seal arrangement, clearance class, speed and load criteria are separate gates. Basic ball bearing rating life for constant radial load is (C/P)³ × 10⁶ / (60 × rpm) hours. The example evaluates each condition separately. For combined or changing loads, determine equivalent loads and duty from the manufacturer’s method. Check fit, thermal effects, operating clearance, lubrication, contamination, static events, installation and procurement revision before substitution. Keep supplier facts separate from project assumptions. Recheck the linked source and issue a new catalogue revision when data change.

## Manufacturing route

Specify `basis`, `currency` (INR, USD, EUR, GBP or JPY), `good_units`, `stock_cost` per initial start and an ordered `operations` list. Give each operation a unique `id`, `kind`, `basis`, `after` array of earlier IDs, `setup_cost`, `cycle_s`, `rate_per_h`, `consumables` per start and `yield_ratio` in (0, 1]. All costs use one currency. The sequence is linear. The dependency list checks precedence and does not schedule parallel lines.

| Kind | Physical check |
| --- | --- |
| `machine` | `stock_mm − finished_mm ≥ minimum_cleanup_mm` and `projection_mm ≤ usable_reach_mm` along the checked axis |
| `bend` | Total straight tangent length `tangent_mm` plus angle in radians × (`inner_mm` + `k_factor` × `thickness_mm`) within `max_blank_mm`. Require `inner_mm ≥ min_radius_mm` and `angle_deg` strictly between 0 and 180. Obtain the [K factor](https://help.solidworks.com/2024/english/SolidWorks/sldworks/c_K_Factor.htm) for the process. |
| `weld` | `before_mm` minus shrinkage from `shrink_min_mm` to `shrink_max_mm` must stay within `desired_min_mm` to `desired_max_mm` |
| `assemble` | Half of `opening_mm − tool_mm` must cover `clearance_mm` radially |
| `inspect` | Accounts for cost and yield. Define inspection method and acceptance evidence separately. |

Work backwards from the required good quantity. Divide demand by each stage yield to obtain its expected starts. Charge stock on initial starts, one setup per stage and (cycle seconds × hourly rate / 3600 + consumables) per start. Divide total cost by good quantity. Expected fractional starts support planning averages. For a batch commitment account for integer quantities, buffers, rework, correlated failures, supplier prices, taxes, tooling life and overhead. Check the actual tool path, stock and joints in the geometry.

## Mesh evidence

The [channel example](../assets/cases/design-channel.json) checks two successive changes and compares against the analytical velocity. Review all levels. For a constant refinement ratio r and three successive values a, b, c, let F = abs((b−a)/(c−b)). Only contracting monotone uniform flow results receive an observed order log(F)/log(r), an extrapolation c + (c−b)/(F−1) and an absolute estimated correction. Set `max_estimated_error` on a flow metric to require an available estimate within that metric’s units. A plateau, oscillation or noncontracting sequence cannot meet this additional criterion. Check the [asymptotic regime](https://www.grc.nasa.gov/www/wind/valid/tutorial/spatconv.html), domain, geometry representation and solution residuals. A three-grid estimate alone gives no guaranteed bound on model error.

For a structural convergence case, add `"boundary_limits": {"area_ratio": 0.001, "centroid_mm": 0.01}` at the level of `levels`, replacing both example limits with justified values. Compare each selected support and load to its first mesh. The table records absolute fractional area change and centroid displacement. Reopen the actual faces. Coincident centroids and similar areas cannot establish surface identity. Target element size alone cannot establish a grid ratio for unstructured meshes.

## Independent test conditions

For a [measurement audit](general-design.md#change-control-and-test-evidence), optionally add `"calibration": {"basis": "Fixed sensor offset hypothesis", "fit_loads": {"hotspot": ["shop"]}}`. Declare training loads for every observed metric before viewing the held-out results. Supply at least one distinct unseen load per metric. Use unique record IDs per metric, preserve the raw readings and keep repeat measurements on the same side of the split.

The fitted correction is the mean observed minus predicted value, giving each training observation equal weight. Its uncertainty allowance is the mean of their absolute uncertainty bounds. The holdout check adds absolute corrected error, the fitted allowance and that observation’s uncertainty. Compare raw and corrected root mean square error on the same held-out rows. Investigate differences across operating conditions. This estimate excludes model-form uncertainty and future drift. The audit always returns `REVIEW_REQUIRED` when fitting. It never alters the underlying model or constitutes physical sign-off.
