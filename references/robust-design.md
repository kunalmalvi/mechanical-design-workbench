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

## Refine a continuous range

Use `variation` to enclose a supported equation over a continuous input box. This complements the discrete design grid. Add `refinement` to the solver case when a broad interval may obscure the decision.

```json
{
  "basis": "Fractional input between zero and one",
  "inputs": {"x": {"unit": "1", "nominal": 0.1, "low": 0, "high": 1}},
  "responses": [{"id": "response", "expr": "x*(1-x)", "unit": "1", "max": 0.26}],
  "refinement": {"max_boxes": 255}
}
```

The expression peaks at 0.25 inside the interval. A single interval evaluation gives an upper bound of 1 because the two occurrences of x are treated independently. The solver bisects only ambiguous boxes along a widest remaining normalized dimension. Read `classification` and `boxes` in `bounds.csv`.

| Classification | Meaning |
| --- | --- |
| `BOUNDED` | All accepted leaves together cover the input box. Each enclosure fits the limits. |
| `VIOLATION` | A checked input actually violates a limit. `witness` records exact fractions in the declared input and response units. |
| `UNRESOLVED` | At least one enclosure still overlaps a limit. The design study withholds selection. |

Change the limit to 0.249 to see a violating midpoint. Keep 0.26 and set `max_boxes` to 3 to exhaust the budget. The budget counts the root and both children per split, from 1 through 8191 per response, default 255 with an empty refinement object. The total requested budget cannot exceed 65,536. Omit the object to retain single-box screening. Sampling estimates remain separate. No inference extends to unmodeled correlations or arbitrary solver outputs.

## Combine operating and manufacturing variations

Use a `robustness` study to answer a physical question such as “What if a warmer room coincides with degraded cooling?” Start with the [complete cooling case](../assets/cases/design-robust.json). Keep your base duties under `loads`. Add justified changes to the independent quantities that drive the model. The workbench includes the original inputs and every combination of the listed levels across factors and base loads. It applies all changes for a point before recalculating definitions, solver inputs, measured demands, ratings and objectives.

```json
{
  "robustness": {
    "budget": 40,
    "factors": [
      {
        "id": "room",
        "basis": "Exercise room rise across both duties",
        "levels": {"warmer": {"ambient": {"add": [0.6, "K"]}}}
      },
      {
        "id": "cooler",
        "basis": "Illustrative conductance loss",
        "levels": {"reduced": {"conductance": {"scale": 0.98}}}
      }
    ]
  }
}
```

Run `python scripts/machine.py preflight assets/cases/design-robust.json`. Here five designs × two duties × two room states × two cooler states give **40** candidate and condition pairs. Expect `coverage.robustness.loads` to be 8. Review `specification`, units, sources and any exclusions before approving the digest. A study with no `robustness` field uses its original loads.

### Define the physical changes

- Give each factor an ID, a specific `basis` and 1–32 named alternatives. Each factor has an automatic `nominal` level. A level can change one or more declared parameters, constants or load variables. All other inputs stay at baseline for that factor. Use a single factor for variables that move together. Alternative levels within it are mutually exclusive. Independent factors combine. Each input belongs to at most one factor.
- `add` is a signed difference with a compatible unit, for example `{"add": [-100, "um"]}` on a dimension in millimetres. For Celsius temperatures supply differences in K. `scale` is a dimensionless multiplier relative to the original quantity. Scaling absolute °C is invalid. Choose a physically meaningful temperature origin. Resolve any model range restrictions before applying a change.
- To vary a catalogue property, multiply it by a named independent factor in a definition and vary that input. Keep part identities and the purchased rating evidence intact. A manufacturing deviation affects the delivered dimension. The nominal parameter and the redesign edit penalty still identify the proposed drawing. For a fixed nominal price or order quantity, use a separate input that the deviation leaves unchanged.
- Optional `subdivisions` from 1 to 32 inserts equally spaced points from nominal toward **each** level. With 2, a shift of 0.6 K is checked at 0, 0.3 and 0.6 K. Linked changes share the same fraction. The ledger names intermediate levels such as `warmer@1/2`. Repeat at finer resolution and compare the actual limiting values and locations when a response may turn inside the range.
- Use up to 12 factors. The grid may have at most 5,000 conditions before exclusions. The default `budget` allows up to 5,000 included candidate and condition pairs. Lower this to bound screening work. It counts pairs, excluding repeat passes and extra analyses inside a pair. `ROBUST_BUDGET` holds the plan. Review a smaller grid or split into documented batches and reconcile every candidate across all required batches. Never treat a batch winner as a global decision.

For example, these two quantities share one moving condition. Each stays nominal or both move as specified. This example describes deterministic dependence. A covariance matrix or production distribution requires separate evidence.

```json
{
  "id": "toolSetting",
  "basis": "Exercise only. Both cuts share the same signed tool offset.",
  "levels": {
    "high": {"bore": {"add": [10, "um"]}, "slot": {"add": [10, "um"]}},
    "low": {"bore": {"add": [-10, "um"]}, "slot": {"add": [-10, "um"]}}
  }
}
```

An optional `exclude` list under `robustness` takes up to 64 rules. Each `when` matches at least two named non-nominal factor levels simultaneously. Other factors can take any state. A rule matches exact level names, including subdivision labels, and applies to every base duty. Preserve the physical basis and evidence. Exclude a combination only when it cannot occur. A rare or undesirable event can still be a required load. An example rule for separate factors called `mode` and `drive` follows.

```json
{
  "when": {"mode": "transport", "drive": "coupled"},
  "basis": "Exercise fixture physically removes the drive before entering transport mode."
}
```

### Read the results

| Evidence | How to use it |
| --- | --- |
| `conditions.csv` | Map each load ID to a base duty, levels and any exclusion. Original load IDs remain unchanged. Generated IDs depend on the case order. Compare physical conditions across revisions. |
| `scenarios.csv` | Inspect effective varied inputs, solver reuse and the assembly path relative to the candidate. `BLOCKED` indicates that calculations stopped before reaching all checks. `NOT_RUN` identifies later stages the search never tried. |
| `robustness.csv` | Compare `original_duty_margin` on the base loads with `worst_margin` under the included conditions. Both margins include the same requirement allowance. Read `complete` and assessment counts before relying on a margin. `combined_only` means the worst result failed while the original and all isolated changes passed for that requirement at the governing duty. |
| `sensitivity.csv` | For one factor, hold the duty and other factors fixed and compare the available levels. The maximum high minus low across matched groups gives `span`. Use the two load IDs to inspect the actual inputs. Empty spans indicate no pair. Review missing samples. A span is specific to this response, range and grid. |
| `candidates.csv` | Compare `nominal_screen_rank` and `nominal_objective_ID` with `screen_rank` and `objective_ID`. Both order passing options by the worst load per objective, in priority order. `FIRST_ACROSS_CONDITIONS` marks the first option to pass the required stages before any model or ranking hold. Check `selected` for the final outcome. |
| `integrity.robustness` | Read first-place screen IDs, attempts, blocked conditions, downstream omissions, reuse counts and the number of new variant assemblies. Use the final `selected` field for the outcome. |

All required conditions must pass. A robust screen rejection can eliminate a candidate that would pass every original duty. Expensive CAD and validation run for candidates reached by the search. When the resolved assembly changes, inspect `search/ID/variants/LOAD/assembly/`. Identical models within the candidate reuse geometry. The selected assembly link points to the nominal drawing configuration. The tested variants remain in the record.

For supported deterministic numerical adapters the engine can reuse equal resolved inputs for the same analysis within one candidate and phase pass. Each load gets its own result files and fresh capacity, requirement and objective comparisons. The selected screen runs again with a fresh cache. Declared model checks run on every reached condition. Controlled challenges start from an original load. Replaying a study reconstructs scenario coverage, comparisons and the decision from the recorded evidence. Independent handoff checks need a result at every included load, including generated labels.

### Limits of the evidence

The guarantee covers only the named levels and sampled intermediate points under the declared models. An interior peak, unmodeled interaction, different tolerance or excluded combination can change the result. Use [interval enclosures](#bounds-and-sampling) when the equations permit them. Validate the controlling condition against a separate calculation, a refined model or a physical test. Keep `uncertainty` on requirements and objectives for separate justified allowances. Avoid counting the same physical variation twice. Do not infer yield, probability of failure or continuous certification from a finite grid.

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

For each final metric `trends.csv` reports a numerical allowance equal to the largest of the final absolute change, available extrapolation correction, supplied reference discrepancy and applicable analytical channel discrepancy. The flow grids must preserve fluid area. Use `"require_contraction": true` to accept only contracting monotone or exactly flat final triples after the ordinary checks. Strict structural studies also require explicit `boundary_limits`. This is a sensitivity estimate. Check residuals and the actual support and load selections independently. A failed mesh study triggers [numerical review](analysis.md#protect-a-decision) before selecting an alternative.

## Independent test conditions

For a [measurement audit](general-design.md#change-control-and-test-evidence), optionally add `"calibration": {"basis": "Fixed sensor offset hypothesis", "fit_loads": {"hotspot": ["shop"]}}`. Declare training loads for every observed metric before viewing the held-out results. Supply at least one distinct unseen load per metric. Use unique record IDs per metric, preserve the raw readings and keep repeat measurements on the same side of the split.

The fitted correction is the mean observed minus predicted value, giving each training observation equal weight. Its uncertainty allowance is the mean of their absolute uncertainty bounds. The holdout check adds absolute corrected error, the fitted allowance and that observation’s uncertainty. Compare raw and corrected root mean square error on the same held-out rows. Investigate differences across operating conditions. This estimate excludes model-form uncertainty and future drift. The audit always returns `REVIEW_REQUIRED` when fitting. It never alters the underlying model or constitutes physical sign-off.
