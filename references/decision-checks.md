# How the workbench accepts a candidate

A useful answer names the operating condition, the limiting measurement, the evidence for the limit and what still needs testing. A design can be feasible in a calculation and still need a different bearing, a larger pump or a physical test.

## Before a solve

Run from the installed workbench root.

```bash
python scripts/machine.py preflight assets/cases/design-force.json
```

`preflight` checks study structure and lists review questions without running the models. The workspace `plan` command provides the same `coverage` object. Neither command validates a full solver deck or confirms a physical design. Keep the plan with the input revision.

- `open_metrics` lists common demands with no direct reference in a requirement or capacity. The built-in prompts cover process ratings, upper temperatures, displacement peaks, solid stress and displacement, and servo force and final error.
- `no_direct_check` means the analysis has no directly referenced measurement or capacity. It may still supply a later analysis or enforce an internal limit. Trace that path. A metric used only to rank candidates is not a limit.
- `nominal_only` lists requirements without an explicit uncertainty allowance. An expression may already contain a worst-case bound. Check the basis before applying another allowance.
- A referenced metric can appear in an irrelevant expression, with the wrong sign or against the wrong value. A blank list cannot prove completeness. Resolve applicable ratings from the approved duty, supplier data or test specification. Leave missing information open and identify its effect on the recommendation.

## Decision order

1. For each executed load, validate the adapter's recorded verdict. A malformed or missing mandatory result interrupts the study. A measured failure rejects the trial. Processing stops before another solver can consume that failed result. Some final adapters also retain diagnostic requirement readings.
2. After the adapter passes, compare any declared capacities. A failed capacity blocks admission. If the adapter already failed, the workbench skips its capacity comparisons. A missing row is never a passing measurement.
3. Apply the requirements under every declared load. Rank passing candidates by the existing objective order. A good score cannot compensate for a failed check.
4. Try the assembly and validation stages in rank order. After a rejection continue to the next eligible candidate. Repeat the selected screen. Preserve all rejections and report `NO_FEASIBLE_OPTION` when nothing qualifies.
5. On [replay](operations.md#replay-a-decision), compare the saved checks with the regenerated decision path and an independently retained manifest digest. Review native results according to the evidence available for each method.

`solver-checks.csv` records one overall verdict per executed adapter and additional process and capacity rows. Filter by candidate, phase, load and analysis. The `repeat` column separates the final screening rerun. Formula-only studies without executed adapters omit this table. Inspect `search/ID/PHASE/LOAD/ANALYSIS/input.json` and `output.json` for the underlying evidence. A review hold and an infeasible design have different meanings.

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
