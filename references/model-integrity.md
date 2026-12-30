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

A balance compares two expressions available at the end of a phase. Both must convert to the stated `unit`. The absolute difference must be at most `tolerance` in that unit. A balance applies to every nominal load of the provisional candidate and each completed intervention in that phase. The `basis` should name the physical law, boundary, sign convention and reason for the tolerance.

For example, the cooling study compares `heat*period` from the thermal input rate and hydraulic cycle time against `energy-useful` from the actuator in joules. If another component absorbs some of that energy, include the additional term or change the system boundary. Matching transfers can expose unit, scaling and connection errors. Shared assumptions can still bias both sides. Use independent measurements for physical validation.

For thermal analyses the admission check also sums prescribed heat over the phase durations, reconciles cycle duration and mean power, and checks total heat against heat transferred to ambient plus storage change. The thermal solver separately checks its node balances. These numerical consistency checks have no supplier or safety approval meaning.

## Read the evidence

| Top-level result | Meaning and next action |
| --- | --- |
| `REVIEW_REQUIRED`, exit 6 | Preflight stopped the request. Resolve `coverage.holds`. The machine CLI and workspace create no study for this request. |
| `MODEL_REVIEW_REQUIRED`, exit 6 | A completed model check failed. Keep the receipt and `model-checks.csv`. The provisional trial is `HELD` and `selected` is null. Resolve the discrepancy before ranking a replacement. |
| `NO_FEASIBLE_OPTION`, exit 3 | No option passed the nominal study. Challenges have state `NOT_EVALUATED`. |
| `CHECKED_WITHIN_MODEL`, exit 0 | The candidate met its stated gates. Read `integrity.state`. `NO_CHECKS_DECLARED` means no project balance or challenge was supplied. `CHECKS_PASSED` covers only the listed tests. |

A malformed input, failed execution or failed verification is a separate error. Never count a solver crash as an expected rejection. Keep the original runs, evidence receipts and assumptions. With the workspace CLI read `review.integrity` and `details.integrity`. Check `review.holds` for independent handoff findings.

Inspect `identical_solver_inputs` when varying upstream loads produce identical solver inputs across the entire load set. Check `unchanged_across_loads` when requirement values coincide across all loads. These are advisory observations. Saturation, constant limits and decoupled physics can produce legitimate ties. For a suspected problem supply a targeted challenge with a physically justified expectation.

`model-checks.csv` is written when checks run. For a balance, `baseline` is the right side and `actual` is the left side. For a challenge they are the original and changed requirement values. `rerun` and `reused` list solver IDs. The recorded scenario identifies the changed input. Follow `search/ID/challenges/CHECK_ID/analyses/` for new solver evidence. Reused records remain under `search/ID/repeat/screen/LOAD/` or `search/ID/validation/LOAD/`.

Run [read-only verification](operations.md#replay-a-decision) with the independently retained manifest receipt. Replay rebuilds the decision, interventions, reuse choices, comparisons and report using each adapter's existing evidence checks. A fresh native solve remains necessary to reproduce the complete CAD or simulation. The [local formula response](decision-checks.md#inspect-a-local-response) is a separate diagnostic with other results held fixed.
