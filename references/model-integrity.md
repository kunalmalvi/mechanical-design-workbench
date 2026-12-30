# Does the model respond to the real operating conditions?

A study can declare a hot room while a solver still uses a fixed room temperature. A successful numerical solve alone will miss this mistake. Follow a requirement from its source to the solver, then test how the same candidate responds to a controlled change.

## Before solving

Run `python scripts/machine.py preflight CASE`. The workspace plan exposes the same `coverage.integrity` object. Inspect `connections` for paths to analyses, capacities, assembly and requirements. Inspect `targets` for possible upstream inputs to each requirement. A solver path includes inputs to the solver as a whole. An individual output can still be insensitive to some of them.

| Finding | Decision |
| --- | --- |
| `DISCONNECTED_LOAD` | Stop. An input listed under `loads` has no effective path to a modeled duty check or analysis. Ranking alone cannot establish duty coverage. Inspect the resolved boundary or remove an irrelevant declaration after review. |
| `DISCONNECTED_PARAMETER` | Stop. A variable design axis has no active use. Check the assembly, definitions, limits and objectives. |
| `MISSING_LOAD` | Stop. Restore the missing condition from the approved load matrix. The planner can only enforce mandatory names supplied in `required_loads`. |
| `DISCONNECTED_CHALLENGE` | Stop. The intervention has no declared path to the targeted requirement. |
| `DEPENDENT_BALANCE` | Stop. The comparison cancels its own evidence. Use a separately derived relationship or an independent reference. |
| `DEPENDENT_REFERENCE` | Stop. The separate calculation cancels its target or depends on its analysis. Use an independently justified path. |
| `DUPLICATE_LOAD` | Review identical inputs. Preserve legitimate ties. Repeated labels with identical inputs provide no additional operating range. |
| `UNUSED_INPUT` or `OBJECTIVE_ONLY` | Review unused constants, fixed parameters and variables that affect ranking only. |

A genuinely fixed boundary can be given directly to its solver. A study without varying duties can use `"loads": {"nominal": {}}`. Preserve relevant duty data. Never delete a case merely to clear a hold. Review the original brief for missing startup, overload, service or other conditions the model cannot infer.

## Declare an independent check

Use the optional top-level `integrity` object. The full [coupled cooling example](../assets/cases/design-cooling.json) is runnable with the core profile. The following fragment is for [the existing enclosure example](../assets/cases/design-thermal.json). Add it to a copy of that case.

```json
{
  "integrity": {
    "required_loads": ["shop", "hot"],
    "challenges": [{
      "id": "hotterRoom",
      "load": "hot",
      "input": "ambient",
      "value": 43,
      "unit": "degC",
      "requirement": "hotspot",
      "expect": "reject",
      "min_delta": 0.999,
      "max_delta": 1.001,
      "basis": "The linear periodic model should translate by one kelvin. This test intentionally crosses the stated ceiling."
    }]
  }
}
```

The nominal winner has a calculated peak of 75.09 °C under the hot load. The intervention must take **that same option** above 76 °C. A new optimization at 43 °C may select a larger cooler and hide the original failure. Keep challenge conditions separate from the approved operating envelope. If a condition must be met during operation, add it as a real load and replan.

### Challenges

- Name one load and one requirement. Its ID determines the phase. Use a load input, parameter or constant. Specify the new absolute `value` and `unit`. Compatible units are converted before evaluation. The effective input must change. Adjustable redesign parameters must stay on their declared grid.
- State the expectation and its independent basis before solving. `increase` and `decrease` require strict movement of the raw requirement value. `unchanged` requires equality. `reject` requires a negative margin on **the named requirement** after its uncertainty allowance. An unrelated capacity failure, a failed geometry check or a stopped upstream solver cannot satisfy it.
- Optional `min_delta` and `max_delta` are inclusive bounds on changed minus baseline in the requirement's unit. Use temperature differences for a temperature response. Choose tolerances appropriate to the input resolution and numerical method. An increase alone does not establish the correct scale.
- One challenge changes one independent input at a time. The workbench recalculates definitions and walks the target phase in order. It compares resolved solver inputs with the original record for that candidate, phase and load. A changed analysis runs again. A later analysis can reuse its original result only when its inputs still match and the assembly was not rebuilt. A changed validation assembly is regenerated. No result is borrowed from a different study, candidate or load.
- A challenge evaluates the specified phase and its balances. It does not optimize again, recompute an entire service history or qualify operation under the changed condition. Repeat a complete study for new design decisions. Limit each study to 64 challenges and 64 balances. CAD, mesh and compiled-control runs may be expensive.

### Physical balances

A balance compares two expressions available at the end of a phase. Both must convert to the stated `unit`. The absolute difference must be at most `tolerance` in that unit. The workbench evaluates balances for each candidate and load that reaches the phase, including rejected and unselected alternatives, and for controlled changes in that phase. The repeat screen adds evidence only for a new disagreement. The `basis` should name the physical law, boundary, sign convention and reason for the tolerance.

For example, the cooling study compares `heat*period` from the thermal input rate and hydraulic cycle time against `energy-useful` from the actuator in joules. If another component absorbs some of that energy, include the additional term or change the system boundary. Matching transfers can expose unit, scaling and connection errors. Shared assumptions can still bias both sides. Use independent measurements for physical validation.

For thermal analyses the admission check also sums prescribed heat over the phase durations, reconciles cycle duration and mean power, and checks total heat against heat transferred to ambient plus storage change. The thermal solver separately checks its node balances. These numerical consistency checks have no supplier or safety approval meaning.

## Check rejections

Apply checks where the relevant physics is available. Each optional list under `integrity` takes 1–64 checks with distinct IDs across all lists. Describe the evidence in `basis`. Do not use a value obtained by fitting the candidate result to itself.

- `domains` defines the model's range of applicability. Specify `phase`, an input `expr`, `unit` and at least one inclusive `min` or `max`. Use parameters, constants, defined quantities, catalogue inputs or load values available before phase analyses. A value outside the declared range stops that load before its analyses and raises `OUTSIDE_DOMAIN`. It also blocks comparisons for that load. Validation domains are checked after any assembly work. A model range error cannot establish that a design is physically infeasible.
- `references` gives a separate `expr` for a named `requirement`. The requirement determines the phase and unit. The reference can read upstream outputs. Preflight checks direct cancellation, renamed outputs and paths through the target analysis. It cannot establish that the methods are physically independent. Review assumptions shared by both calculations.
- Set `tolerance` in the requirement's unit. Both values use the same comparator, limit and one-sided allowance. Zero margin passes. A sign change across the pass boundary triggers `FALSE_ACCEPTANCE` or `FALSE_REJECTION` even inside tolerance. These labels describe a disagreement **relative to the reference**. A difference larger than tolerance without a verdict change triggers `VALUE_MISMATCH`. Review both methods before choosing which to correct.

For example, this fragment checks an illustrative range on the [enclosure grid](../assets/cases/design-thermal.json). Use actual calibration or source data in a project. The [thermal reference exercise](https://github.com/kunalmalvi/mechanical-design-workbench/blob/v6.12.0/docs/recipes.md#challenge-a-rejection) gives a complete second calculation.

```json
{
  "integrity": {
    "domains": [{
      "id": "coolerRange", "phase": "screen", "expr": "conductance",
      "unit": "W/K", "min": 1, "max": 5,
      "basis": "Illustrative input range for this exercise only"
    }]
  }
}
```

If an upstream veto leaves a required output unavailable, `NOT_REACHED` records the cause and leaves `passed` blank. Comparisons using available quantities can still run after a solver veto. See `integrity.unreached` and `PARTIAL`. A valid upstream rejection still counts. A model conflict anywhere in the evaluated search withholds selection. Stages the search never enters have no measured result.

## Check the ranking

For an uncertain objective supply an absolute, symmetric `uncertainty.bound` in its unit and a `basis`. For example, replace the objective list in the coupled cooling study with the following fragment to check a tie at the endpoints. Use this only as a ranking exercise. Any uncertainty that changes the physics must also be propagated into the analyses and constraints.

```json
{
  "objectives": [{
    "id": "smallest", "expr": "conductance", "unit": "W/K", "sense": "min",
    "uncertainty": {"bound": 0.5, "basis": "Exercise only. Half a grid step on the ranking value."}
  }]
}
```

The 4 W/K option can rank as high as 4.5 W/K and the 5 W/K option as low as 4.5 W/K. Both pass the nominal gates. Expect `POSSIBLE_TIE` on D0004, `AMBIGUOUS_RANKING` in the failed checks and no selected design.

1. Rank nominal worst loads in the stated priority order. Preserve the ID tie-break for deterministic nominal selection.
2. Compare the provisional option's worst allowed objective values with each later rival's best. Minimize or maximize as specified. At equality, compare the next objective. No sums across different units are involved.
3. Skip additional work for separated options. For possible ties or reversals run the rival's required assembly and validation checks. A rejected rival gets `OVERLAP_REJECTED` and its failure reason. A remaining `POSSIBLE_TIE` or `CAN_OVERTAKE` withholds selection. Controlled changes stay on the provisional candidate.

Inspect `integrity.ranking.state` and `rivals`. `NOT_DECLARED` means nominal order only. `NO_SELECTION` means no provisional option. `NO_RIVAL` means no later option remained for comparison. `SEPARATED` means no surviving rival can tie or win under these assumptions. `AMBIGUOUS` identifies unresolved competition. Inspect `candidates.csv` for `comparison`, `lower_ID`, `upper_ID`, `model_checks` and `model_findings`. A `SCREENED` option lacks a final selection and may have skipped later checks.

This is a conservative comparison of independently varying objective intervals. Undeclared objectives stay fixed. It does not infer distributions, covariance or systematic errors. Evaluate shared physical causes explicitly. Report the disputed alternatives, the measurements needed to narrow the bounds and any limits on the search grid.

## Read the evidence

| Top-level result | Meaning and next action |
| --- | --- |
| `REVIEW_REQUIRED`, exit 6 | Preflight stopped the request. Resolve `coverage.holds`. The machine CLI and workspace create no study for this request. |
| `MODEL_REVIEW_REQUIRED`, exit 6 | A completed check failed or the ranking is ambiguous. Keep the receipt, `candidates.csv` and `model-checks.csv` when present. Any provisional trial is `HELD` and `selected` is null. Resolve the discrepancy before ranking a replacement. |
| `NO_FEASIBLE_OPTION`, exit 3 | No option passed the nominal study. Challenges do not run. Inspect any completed checks and unreached comparisons. |
| `CHECKED_WITHIN_MODEL`, exit 0 | The candidate met its stated gates. Read `integrity.state`. `NO_CHECKS_DECLARED` means no project model check ran. Check ranking separately. `CHECKS_PASSED` covers only the listed tests. |

A malformed input, failed execution or failed verification is a separate error. Never count a solver crash as an expected rejection. Keep the original runs, evidence receipts and assumptions. With the workspace CLI read `review.integrity` and `details.integrity`. Check `review.holds` for independent handoff findings.

Inspect `identical_solver_inputs` when varying upstream loads produce identical solver inputs across the entire load set. Check `unchanged_across_loads` when requirement values coincide across all loads. These are advisory observations. Saturation, constant limits and decoupled physics can produce legitimate ties. For a suspected problem supply a targeted challenge with a physically justified expectation.

`model-checks.csv` is written when checks run. For a reference, `actual` is the original calculation and `baseline` the separate estimate. Compare `margin` and `reference_margin`. For a balance, `baseline` is the right side and `actual` is the left side. For a challenge they are the original and changed requirement values. `rerun` and `reused` list solver IDs. The recorded scenario identifies the changed input. Follow `search/ID/challenges/CHECK_ID/analyses/` for new solver evidence. Reused records remain under `search/ID/repeat/screen/LOAD/` or `search/ID/validation/LOAD/`.

Run [read-only verification](operations.md#replay-a-decision) with the independently retained manifest receipt. Replay rebuilds the decision, interventions, reuse choices, comparisons and report using each adapter's existing evidence checks. A fresh native solve remains necessary to reproduce the complete CAD or simulation. The [local formula response](decision-checks.md#inspect-a-local-response) is a separate diagnostic with other results held fixed.
