# Selecting through bolts for a reversing load

A support can carry an external load and still lose clamp force. For a joint that must stay closed and resist slip, compare the **whole range of installed preload** with the interval allowed by each bolt. Use this screen when the same physical connection cycles between two known force states.

Start with the [worked case](../assets/cases/design-fastener.json) and [exercise catalogue](../assets/cases/fastener-kits.json). Use the engineering profile for geometry. The core profile can verify the recorded evidence. For a single centered tensile load without CAD see the [axial joint calculator](machine-studies.md).

## Establish the model

1. Define a [through-bolted interface](functional-design.md#generate-a-through-bolted-interface). Select a matched bolt and nut pair with common size, thread form, hand, pitch, fit and strength evidence. Preserve exact part numbers and revisions. A smooth STEP envelope alone cannot establish compatibility.
2. Add `joint` to each mount requiring these checks. Put the full first state in `loads` and full second state in `return_loads` of **every** validation `loadpath` case. Both are absolute applied loads on the same node tree, including persistent gravity or pressure in both states. Use an explicit zero vector for an unloaded state. A positive site normal tends to open the interface. Confirm that the modeled side and direction agree with the load tree.
3. Supply each repeated pair as one named study condition, for example `workingCycle`. Repeat for other duties, temperatures and credible transitions. Separate conditions do not form a fatigue cycle with one another. The applied pair must bound the critical cycle. Include other extrema explicitly if the actual path is nonlinear.
4. Check preflight `coverage.mounts`. The `paired_cycle` list identifies assessed mount IDs. The `support_limits_only` list identifies groups with only the existing site load ratings. A mount must receive an applied load path in both states. Each resolved configuration uses its own hardware, support plane and STEP-linked sites.
5. Read `peak_bolt_ratio` for the worst support utilization over both states. Set a separate study requirement on `minimum_preload_reserve_N` for any additional installation reserve. Both endpoints must meet the existing support limits. Failed joint gates reject a candidate even when the study requirements omit a particular mechanism.

Keep load splits and stiffness assumptions explicit. The model uses one slip plane, centered linear axial springs, rigid support plates and equal site stiffness within a group. It assumes the interface remains closed and that friction transmits the shear. With an optional calibration it also checks whether tightening can deliver the assumed installed range.

## Required evidence

Provide a specific `joint.basis` and `joint.thread.basis`. The exercise numbers serve as regression inputs only. For an actual connection, trace each value to a qualified source, tested process or reviewed analysis of the selected assembly.

| Input in `joint` | Meaning |
| --- | --- |
| `preload_range_N` | Positive lower and upper **installed** force per bolt, including tightening scatter. Include credible maximum service preload increases in the upper bound. |
| `loss_N` | Nonnegative maximum loss from the lower bound. Include embedment, relaxation and differential thermal effects as applicable. Avoid counting a loss twice. |
| `bolt_stiffness_N_mm`, `member_stiffness_N_mm` | Effective axial spring rates for the selected bolt and clamped stack. Reassess both after changing grip, construction or contact. |
| `friction_min` | Lower-bound coefficient for the mating interface in its operating condition. Thread and under-head friction govern a different process. |
| `tensile_area_mm2`, `proof_MPa` | Effective stress area and allowable proof stress. The model compares peak tensile demand against their product. |
| `endurance_MPa`, `ultimate_MPa`, `fatigue_factor` | Corrected fully reversed endurance on the same nominal stress basis, tensile ultimate strength and required fatigue factor of at least one. Include thread-root, process, surface, size, environment and reliability effects in the corrected data. |

| Input in `joint.thread` | Meaning |
| --- | --- |
| `pitch_mm`, `min_turns` | Matched thread pitch and minimum positive integer number of complete engaged pitches |
| `start_mm`, `tip_loss_mm` | Maximum distance under the head to the first full thread and maximum unusable length from the tip |
| `entry_mm`, `exit_mm` | Maximum unusable lengths from the seating and free faces of the nut |
| `bolt_strip_N_mm`, `nut_strip_N_mm` | Separate allowable axial loads per effective mm of engagement for external and internal threads. Use only where these derated bounds hold throughout the proposed engagement range. |

## Calculate the bounds

**Threads.** Measure axial positions from the underside of the head. The two plate thicknesses sum to grip G. Let L be under-head length and H nut height. Intersect the interval from `start_mm` to `L − tip_loss_mm` with the interval from `G + entry_mm` to `G + H − exit_mm`. Subtract `stack_pm_mm` from the overlap and clip at zero. For this calculation the stack budget must bound the **sum of absolute** length, grip and nut height errors. A smaller net projection budget can miss an engagement failure. Require the full thread start to be no later than `G − stack_pm_mm`. The minimum length divided by pitch, rounded down, must cover `min_turns`. The two stripping capacities equal their separate allowable rates times the guaranteed overlap.

**Lower bound.** Let C equal bolt stiffness divided by the sum of bolt and member stiffnesses. At one endpoint use signed normal P, nonnegative shear V, minimum friction coefficient μ and retained preload F. The closed model gives bolt force `F + C P` and clamp `F − (1 − C) P`. Require both to remain positive. For slip, credit no extra contact force from compression. Each installed preload must exceed the maximum of these quantities over both endpoints, plus the loss allowance.

- `−C P` for bolt unloading
- `(1 − C) max(P, 0)` for separation
- `(1 − C) max(P, 0) + V/μ` for slip when shear is present

**Upper bound.** Use the smaller of proof load and the two thread capacities. Subtract `C max(P₁, P₂, 0)`. Including zero preserves the installation check when both service endpoints compress the joint.

**Fatigue.** Pair the two forces by node, site and occurrence. Use one fixed preload per cycle. For stress area A and installed upper bound U, the alternating stress is `C |P₁ − P₂| / (2A)` and the mean stress is `[U + C (P₁ + P₂)/2] / A`. The modified Goodman utilization is the fatigue factor times the sum of alternating stress divided by corrected endurance and mean stress divided by ultimate strength. Require utilization below one. Solving this inequality for U supplies another upper bound. The report withholds fatigue stresses and utilization for a site if its elastic, no-slip prerequisites fail. In that case the calculated bounds are hypothetical constraints for redesign.

**Installation decision.** Take the highest lower bound and the lowest upper bound over all sites in each group. Both limits are exclusive. Installed endpoints must clear the respective limits by more than 10⁻⁹ N to avoid rounding a boundary into acceptance. A nonpositive width leaves no preload choice under these assumptions. With positive width, the specified band can still be too wide or misplaced. The reported minimum reserve is the smallest signed distance of either installed endpoint from its corresponding limit across all groups. Never turn an interval into a torque instruction without a qualified installation process.

## Check tightening scatter

Use `joint.tightening` only with an independently established process for the selected bolt, nut, lubrication, surface finish and reuse condition. For example, the following synthetic calibration exercises the calculation.

```json
{
  "basis": "Exercise calibration with independent torque and friction bounds",
  "target_Nm": 6,
  "error_ratio": 0.05,
  "nut_factor": [0.18, 0.21],
  "prevailing_Nm": [0.1, 0.2]
}
```

Use the [nut factor approximation](https://ntrs.nasa.gov/api/citations/20170003491/downloads/20170003491.pdf#page=9) on the torque remaining after prevailing drag. With shank diameter d in metres, target T in N·m, relative error e and drag P, the lower force is `max(0, T(1−e)−Pmax)/(Kmax d)` and the upper force is `max(0, T(1+e)−Pmin)/(Kmin d)`. K must exclude any drag subtracted separately. Do not use a default friction coefficient as K.

Every possible predicted force must fit inside `preload_range_N`. The inverse target interval is `(Fmin Kmax d + Pmax)/(1−e)` through `(Fmax Kmin d + Pmin)/(1+e)`. An inverted interval means that no target covers the stated scatter. The example with an 8 mm shank gives about 3,274 to 4,306 N. Check `tightening_passed`, `target_min_Nm`, `target_max_Nm` and `torque_reserve_Nm` separately from the elastic force window. A failed tightening check rejects the joint and blocks the closed-contact fatigue claim. Verify real preload by an approved method.

## Inspect and verify

| Evidence | Review |
| --- | --- |
| `assembly/mount_checks.csv` | Guaranteed engagement, whole turns, runout, grip and projection before load analysis |
| `interfaces.csv` and `return_interfaces.csv` | Transferred resultants at the two absolute load states |
| `bolt_sites.csv` and `return_bolt_sites.csv` | Matched sign, location, occurrence and support utilization |
| `joint_checks.csv` | Per-site clamp and bolt minima, opening, slack, slip, proof and stripping checks, fatigue status, signed bounds and failures |
| `preload_windows.csv` | Governing lower and upper bolt IDs, mechanism, width and installed reserves by node |

The last four groups of files are under `search/CANDIDATE/validation/CONDITION/ANALYSIS/`. Inspect rejected alternatives alongside the selected option. Use the pinned manifest to verify the entire search. Replay checks the paired inputs, recomputes both equilibrium solutions, rebuilds the bounds and checks the tables. Regenerate with the engineering profile for fresh geometric measurements.

An actual joint review must address local bearing and contact pressure, unequal load sharing, prying, bending, tightening torsion, thread geometry, local yielding, vibration loosening, coatings, slip redistribution and installation control. Use a separate fatigue assessment for variable-amplitude histories, changing preload within a cycle, multiaxial stress or finite life. No cycle count, compliance determination or hardware authorization follows from this screen.

## Method references

- The [FE Reference Handbook, mechanical engineering section](https://web.cecs.pdx.edu/~far/me493/public_fe_reference_handbook.pdf#page=239) gives the centered preload, separation and tensile fatigue relations. The [modified Goodman criterion](https://people.sunypoly.edu/~barans/classes/ctc475/pdf/fe-handbook-10-1.pdf#page=453) supplies the mean-stress interaction.
- [NASA-STD-5020B](https://standards.nasa.gov/standard/NASA/NASA-STD-5020) discusses the evidence needed for preload, separation and slip in its own application domain. See its joint-slip guidance for context. This workbench uses a simplified local force model and project inputs. It implements no standard-specific compliance procedure.
