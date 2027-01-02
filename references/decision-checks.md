# How the workbench accepts a candidate

A useful answer names the operating condition, the limiting measurement, the evidence for the limit and what still needs testing. A design can be feasible in a calculation and still need a different bearing, a larger pump or a physical test.

## Before a solve

Run from the installed workbench root.

```bash
python scripts/machine.py preflight assets/cases/design-force.json
```

`preflight` checks study structure and lists review questions without running the models. The workspace `plan` command provides the same `coverage` object. Neither command validates a full solver deck or confirms a physical design. Keep the plan with the input revision.

- `open_metrics` lists common demands without a recognized direct limit or capacity. The built-in prompts cover process ratings, upper temperatures, displacement peaks, solid stress and displacement, and servo force and final error.
- `no_direct_check` means the analysis has no recognized direct check or capacity. It may still supply a later analysis or enforce an internal limit. Trace that path. A metric used only to rank candidates is not a limit.
- `nominal_only` lists requirements without an explicit uncertainty allowance. An expression may already contain a worst-case bound. Check the basis before applying another allowance.
- A referenced metric can appear in an irrelevant expression, with the wrong sign or against the wrong value. A blank list cannot prove completeness. Resolve applicable ratings from the approved duty, supplier data or test specification. Leave missing information open and identify its effect on the recommendation.

## Read a requirement

Start with the requirement ID and ask which physical change should cause rejection. A larger clearance can be desirable, while a larger demand can exceed a rating. The workbench never guesses intent from variable names.

| Plan field | Interpretation |
| --- | --- |
| `coverage.holds` | Resolve each code, phase, ID and reason before solving. An empty list allows evaluation within the stated model. |
| `coverage.requirements` | Follow each expression to its sources. `directions` gives the implied minimum or maximum on each direct input while the other inputs stay fixed. `unresolved` requires interpretation. |
| `coverage.dependencies` | Direct edges from a named result to possible inputs. Expand them to trace definitions, catalogue fields, loads, assembly and earlier solver reads. Solver-level edges include every declared calculation in its case. |
| `referenced_metrics` and `requirement_metrics` | The first records direct mentions. The second lists paths with a recognized direction appropriate to the check. A formula can contain a metric without limiting it. |
| `minimum_metrics` and `indirect_metrics` | Floors and inputs to downstream analyses. Check the upper rating separately. |

A requirement on peak power illustrates the direction rule. With `power` in kW and `rating` in W, `power - rating <= 0` and `rating - power >= 0` both limit demand. A lone `power >= 0.7` sets a floor. It triggers `REVERSED_DEMAND` for a known upper demand unless there is a separate upper check or capacity. Signed servo final error has no assumed direction. For an actual signed limit, check whether both sides are required.

For a genuine minimum backed by a test instruction, include its intent on that requirement. This illustrative floor leaves the upper rating open.

```json
{
  "id": "minimumDraw",
  "expr": "power",
  "unit": "kW",
  "op": ">=",
  "limit": 0.7,
  "intent": {
    "input": "power",
    "direction": "minimum",
    "basis": "Exercise only. The load test requires at least 700 W during the test interval."
  }
}
```

The named input must occur directly in the formula. A `minimum` or `maximum` declaration requires a specific basis and a provable matching direction. `INTENT_MISMATCH` cannot be dismissed by a comment. Do not infer an approved requirement from this example.

| Finding | What to investigate |
| --- | --- |
| `CANCELLED_INPUT` or `NO_INPUT` | Check for identical channels, a quantity compared with itself, zero scale or a constant expression. Restore the independent comparison. |
| `UNBOUND_INPUT`, `DUPLICATE_INPUT` or `FORWARD_REFERENCE` | Check spelling and evaluation order. Global definitions run before the loads. Each phase starts fresh. Only earlier analyses can feed later ones. |
| `CIRCULAR_REFERENCE` | Remove the loop. A rating cannot be read from its own analysis. Supply independent evidence. |
| `CONFLICTING_LIMITS` | Compare effective upper and lower limits after unit conversion and one-sided allowances. Touching bounds are inclusive. Preserve both originals while resolving a conflict. |

The checks recognize identical expressions, simple aliases, literal scales, selected offsets and signs of fixed multipliers. Fixed magnitude capacities supply upper and lower bounds. Variable ratings are checked at runtime. Complex nonlinear relationships, catalogue field validity and physical equivalence across different solver runs need further checking. A named input can have an unrelated source or an inappropriate value. Check its provenance and meaning before relying on a result.

## Inspect a local response

Read `requirement-trace.csv` for formulas and sources. The response table `requirement-probes.csv` varies one direct formula input by ±0.1% of its magnitude, or ±0.000001 in its input unit at zero. Copies of a single measurement move together. Other variables, defined quantities and solver results stay fixed. This tests formula wiring only. For a physical sensitivity study change an independent input in a copy, recompute every affected model and compare the results.

A selected study uses its repeated screen and final validation. With no selection the table uses the first available screen and latest available validation per load. Read the candidate column. A load with no evaluated requirements has no rows. If no load reaches its requirements there is no probe file.

Check `requirement_probes.attention`. `FLAT_LOCAL` may indicate a saturated branch. `NON_MONOTONE_OR_BOUNDARY` includes a turning point or a one-sided plateau. `UNRESOLVED` indicates an unavailable perturbed value, for example a square root outside its domain. Missing sides remain blank. These diagnostic rows do not change candidate ranking. Inspect any unexpected `INCREASING` or `DECREASING` response too. Replay reconstructs both tables and the response counts from the recorded decision path.

## Check the physical response

Use [model integrity](model-integrity.md) to trace input connectivity, declare mandatory operating conditions and rerun affected analyses for the same candidate. Inspect any differences between expected and observed behavior before treating a nominal result as a recommendation.

## Decision order

1. For each executed load, validate the adapter's recorded verdict. A malformed or missing mandatory result interrupts the study. A measured failure rejects the trial. Processing stops before another solver can consume that failed result. Some final adapters also retain diagnostic requirement readings.
2. After the adapter passes, compare any declared capacities. A failed capacity blocks admission. If the adapter already failed, the workbench skips its capacity comparisons. A missing row is never a passing measurement.
3. Apply the requirements under every declared load and all included [physical variations](robust-design.md#combine-operating-and-manufacturing-variations). Rank passing candidates by the existing objective order. A good score cannot compensate for a failed check.
4. Try the assembly and validation stages in rank order. After a rejection continue to the next eligible candidate. Repeat the provisional screen. When objective bounds are declared, evaluate [potential rivals](model-integrity.md#check-the-ranking). Preserve all rejections. A [disputed comparison](model-integrity.md#check-rejections) requires review even if no nominal option qualifies.
5. Evaluate declared balances and references on all reached options and controlled changes on the provisional candidate. A failed model check withholds selection and preserves the evidence for review.
6. On [replay](operations.md#replay-a-decision), compare the saved checks with the regenerated decision path and an independently retained manifest digest. Review native results according to the evidence available for each method.

`solver-checks.csv` records one overall verdict per executed adapter and additional process and capacity rows. Filter by candidate, phase, load and analysis. The `repeat` column separates the final screening rerun. Formula-only studies without executed adapters omit this table. Inspect `search/ID/PHASE/LOAD/ANALYSIS/input.json` and `output.json` for the underlying evidence. Find the actual requirement evaluations in `search/ID/PHASE/checks.csv` when available. The selected screen is repeated in `search/ID/repeat/screen/checks.csv`. A review hold and an infeasible design have different meanings.

## Capacity and uncertainty

Put `capacities` alongside `solver`, `case` and `read`. Each key selects a scalar output by path. Numeric array indices start at zero. The adapter need not expose this metric in `read`.

```json
{
  "capacities": {
    "peak_pump_kW": {
      "limit": {"calc": "pumpRating", "unit": "kW"},
      "unit": "kW",
      "basis": "Example input rating at the stated duty",
      "uncertainty": {"bound": 0.02, "basis": "Example allowance for added demand"}
    }
  }
}
```

Supply a positive numeric limit or a dimensioned calculation from the inputs available before this analysis. The metric must have a recognized native unit. Declare that unit in both places. An 850 W input converted to kW gives a 0.85 kW rating. A demand of 0.84 kW with 0.02 kW uncertainty leaves −0.01 kW, so the trial fails. Ratings compare the **magnitude** of demand against a positive ceiling. Use ordinary requirements for signed limits, temperatures, minimum capacities and asymmetric limits. A peak magnitude covers only the extrema represented by the model.

The same optional `uncertainty` object applies to a requirement. Its positive bound is an absolute allowance in the declared unit. For temperature it is a temperature difference. Record the basis and the applicable conditions. The calculation subtracts the bound from nominal margin for either comparison direction. Exactly zero remaining margin passes an inclusive requirement. `checks.csv` and `requirements.csv` preserve nominal margin, allowance, basis, remaining margin and decision. This is a deterministic guard band. No probability distribution, confidence level or uncertainty propagation is inferred. Selection retains the declared objective order.

## Process calculations

- **Cylinder.** In each phase the active chamber produces pressure times area. Subtract opposing chamber pressure times its area, seal resistance and required force. A negative reserve fails, including on return and during a specified hold. Cross-check chamber volumes, cumulative position, pump work and net available work. `required_work_J` sums specified resisting force times travel. A dwell can require force while travel work is zero. Available work is a modeled capacity. The model omits fluid storage, bypass loss and transient loads.
- **Rolling.** A negative difference between the friction coefficient and tangent of the modeled bite angle fails the no-tension screen. Check moment from force and lever arm, then total power for two rolls. Actual traction and drive duty require plant data.
- **Drawing.** A pass fails when calculated draw stress exceeds declared exit flow stress. The check also reconciles volume flux and pull power at every die. Use a stricter project criterion for a required reserve.
- **Screw.** Check lead against travel speed, force against acceleration, steady output power and the change in kinetic energy of the moving load, screw and motor. `accelerating_motor_W` is instantaneous at the specified speed. Verify load direction, ratings, bearing support, duty cycle and braking separately.
- **Drive.** Check gear speed, torque times angular speed, efficiency in each power direction and the integral of power over time. `peak_abs_motor_W` includes regeneration. A real drive can have different motoring and braking ratings. Check both envelopes and the braking energy path.

Numerical identity checks use small tolerances for floating-point calculations. These tolerances do not relax physical limits. An inconsistent identity stops execution. A consistent identity can still describe the wrong load case.

## Adapter audit

The [admission policy](../scripts/acceptance.py) covers every study adapter. Native results rely on the recorded fields unless [verification](operations.md#replay-a-decision) explicitly recalculates them. The last column lists examples for the responsible reviewer.

| Adapter | Automatic evidence or rejection | Review separately |
| --- | --- | --- |
| `process` | Per-phase force, rolling bite, per-pass draw stress and process balances | Equipment ratings, real duty and transient loads |
| `stack` | Signed worst-case margin agrees with the limits verdict | Sensitivities, distributions and dependencies |
| `variation` | Bound failures and response status | Input ranges and dependencies |
| `component` | Component demand checks and failure list | Fatigue basis, environment and supplier applicability |
| [`boring`](boring.md) | Stock and cut bands, load, bar motion, finish, diameter budget, CAD access and cost per good workpiece | Actual stock and fixture, machine curves, runout, chatter, edge life, yield, rates and capability trials |
| [`routing`](routing.md) | Feature limits, cutting loads, drill and tap compatibility, grinding, flat size, bending force, heat input, shrinkage and yield-adjusted cost | Drawing and material applicability, cutter and fixture access, capability, machine ratings, qualified welding procedure, time studies and quotes |
| `route` | Process, access and yield rules | Rates, stock and measured yield |
| `transmission` | Recorded shaft, gear, bearing and support failures | Lubrication and actual load spectrum |
| `loadpath` | Interface and bolt utilization failures | Joint idealization, preload and support stiffness |
| `kinematics` | Station solution, stop and continuation failures | Between-station peaks and alternate branches |
| `articulation` | Binding and interpolated path failures | Unmodeled motion, contacts and joints |
| `sweep` | Every active interval must clear, including resolution checks | Excluded pairs and path representation |
| `service` | Removal sequence and clearance failures | Human access, tooling and lifting |
| `plate` | Recorded manufacturing rule violations | Process qualification and drawing approval |
| `wireline` | Feasible die schedule and failure count | Material history and interstand tension |
| `cam` | Issues, pressure angle, undercut, contact and requested export flag | Profile interpolation, wear and compliance |
| `joint` | Preload limits or contact reference and balance errors | Prying, fatigue and contact assumptions |
| [`drivetrain`](drivetrain.md) | Load transfer, displaced centres, shaft ratings, duty life, slopes, connections, retention, fits and estimated cost | Actual bearing mounting, free-part tolerances, thermal growth, transient response, local details and validation under load |
| [`spur`](spur.md) | Ratio error, backlash, tooth contact, interference, bending, pressure and optional STEP rolling measurements | Cutter generation, misalignment, bearing compliance, load sharing, fatigue life and lubrication |
| [`rotor`](rotor.md) | Combined strength, key transfer, bearing ratings, displacement, twist and first bending speed | Notch evidence, load spectrum, thrust, gyroscopic effects and bearing compliance |
| [`member`](member.md) | Factored stability, elastic domain, combined stress, requested fatigue and mesh comparisons | Clamp model, load sequence, notch data, shear fatigue and imperfections |
| `stepped_beam` | Mode change between the two resolutions | Shear, overhang and support compliance |
| `solid` | Force, moment, free residual and positive element volume | Stress limits, boundary choice and convergence |
| `modal` | Positive first mode, eigen residual and orthogonality | Excitation bands and damping |
| `convergence` | Trend, reference and boundary criteria | Whether the quantities and meshes are appropriate |
| `flow` | Momentum and continuity checks | Regime, wall resolution and allowable losses |
| `thermal` | Numerical energy checks and node peak bounds | Temperature limits, local hot spots and losses |
| `dynamics` | Integration, recorded balance diagnostic and displacement peaks | Resolution, allowable response and energy tolerance |
| `servo` | Pole stability and peak applied force | Settling, saturation, delays and disturbances |
| `plc` | Host compilation, completed scans, mismatch and mapped I/O checks | Unmapped signals, target timing and hardware behavior |
| `twin` | Scans, expected alarm and required cycle outcome | Physical limits and sensor response |
| `commission` | Each expected alarm, trip output state and pressure limit | Fault coverage and actual stopping performance |
| `robot` | Recorded model failures and tip-error limit | Collisions, joint limits and actuator torque |

For a worked comparison, run the [linear fixture](../assets/cases/design-force.json). The workspace example `force` also evaluates its minimum force reserve in SI units using pressure differences and a separate rod-area correction. This checks arithmetic against the resolved inputs. It cannot independently validate those inputs. No software outcome authorizes machine operation.
