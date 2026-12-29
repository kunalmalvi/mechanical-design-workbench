# Mechanisms, motion and controlled redesign

Start by identifying what is fixed, which body drives the motion, where the load acts, and which dimensions may change. Ask for the installed pose, cycle time, travel limits and minimum gap. Record missing values as open questions. A video or a single pose can suggest a mechanism but cannot establish loads or clearances.

| Engineering question | Method | Evidence to inspect |
| --- | --- | --- |
| How do the connected parts move? | [Linkage study](../assets/cases/design-linkage.json) with `kinematics` in the core profile | Joint travel, closure, conditioning, probe stroke, velocity and effort at each station |
| Will those parts clear the surrounding assembly? | [Swing study](../assets/cases/design-swing.json) with `articulation` in engineering | Reopened STEP files, fit axes, samples, bounds and 3D playback |
| Which permitted change resolves the failure? | Add `redesign` to a discrete design study | Baseline, ranked edit costs, failed checks, selected changes and remaining margin |
| Is the trajectory already known? | Use `sweep` with explicit poses, or `service` for ordered removals | Segment evidence, exclusions and uncovered intervals |

## Define the installed mechanism

Use millimetres, degrees and seconds. Define all moving bodies and joint points in the same installed XY coordinates. The reserved body `ground` is fixed. Each moving frame starts with zero translation and rotation relative to this pose. Positive angles follow the right hand rule about +Z. Use a meaningful `basis` and unique identifiers. This complete standalone input describes a pin-driven arm.

```json
{
  "basis": "Ideal lever with a 20 N load projected along the vertical",
  "moving": ["arm"],
  "joints": [
    {"id": "pivot", "kind": "pin", "a": "ground", "b": "arm", "point_mm": [0, 0], "limits_deg": [0, 90]}
  ],
  "drive": {"joint": "pivot", "travel_deg": 90, "duration_s": 1.5, "steps": 90},
  "probe": {"body": "arm", "point_mm": [50, 0], "direction": [0, 1], "force_N": 20}
}
```

Save as `lever.json` and use `python scripts/kinematics.py lever.json runs/lever` with an unused output directory. Expect 91 rows in `motion.csv`, 50 mm of projected stroke and 1 N·m peak effort. At zero angle the lever arm is 0.05 m. At 90 degrees the projected speed goes to zero. A positive resisting load is specified by magnitude. The reported effort is unsigned.

| Joint | Fields beyond `id`, `kind`, `a` and `b` | Meaning |
| --- | --- | --- |
| `pin` | `point_mm`, optional `limits_deg` | Coincident points. Relative rotation of b with respect to a |
| `slide` | `point_mm`, nonzero `direction`, optional `limits_mm` | Same rotation, translation of b along a guide carried by a |
| `fixed` | `point_mm` | Common point and locked relative rotation |
| `gear` | Nonzero `ratio` | Signed angular displacement of b divided by that of a. Both centres require ground pins. No tooth geometry or contact model |

Specify one driven pin with `travel_deg` or a slide with `travel_mm`. Use signed travel, a positive `duration_s` and 1–2,000 integer steps. Joint limits are [low, high] from the installed pose. The probe is attached to its body. Its projection direction stays fixed in world coordinates. With output displacement s, input angle θ in radians or input translation x, the ideal efforts are F |ds/dθ| / 1000 in N·m or F |ds/dx| in N. The speed assumes uniform input. Size real drives separately for acceleration, losses, gravity, restarts and load reversal.

### Interpreting a solve

The solver scales translations by a characteristic length and checks the unactuated constraint rank. It requires one independent degree of freedom, no redundant rows and an invertible driven system. A tangent prediction and Newton correction enforce closure. Inspect `joints.csv`, `motion.csv` and `result.json` (or `output.json` in a study). The smallest to largest singular value ratio is a numerical conditioning measure and depends on scaling. The default threshold is 1e-8. See [Modern Robotics on singularities](https://modernrobotics.northwestern.edu/nu-gm-book-resource/5-3-singularities/).

- Review unexpected mobility, redundant constraints and singular input choices before refining the grid. A crank-driven slider can be solvable where a slider drive is singular.
- A determinant sign reversal, a scaled pose increment above 0.35, a stop violation or failure to close withholds the completed stroke. Reduce the interval and inspect branches. Do not lower the conditioning threshold to force a pass.
- Repeat with finer steps and compare governing values. Extrema, changes of branch and stop crossings can fall between samples. Use a separate dynamic or spatial model for flexible bodies, contact, multiple independent drives or spatial motion.
- The inline slider-crank benchmark checks each station against x = r cos θ + √(L² − r² sin² θ) for a rod of length L and crank radius r. Use an independent relation or measured trace appropriate to your mechanism.

## Connect motion to STEP

In `validation` provide an `articulation` case containing the motion input under `motion`, a `fixed` list, `clearance_mm` and `max_joint_error_mm`. Every occurrence must appear once in the moving or fixed lists. To derive a pin, set `joint_axis` to true on a cylindrical fit and replace a motion joint with `{"id":"pivot","fit":"hinge"}`. Optional `limits_deg` remain valid. The fit orders shaft then bore. Fixed endpoints become ground. The shaft and bore must be concentric and parallel to Z in both exports. Check retention, axial freedom, fit and lubrication separately.

Every pair involving a moving body is active except explicit `exclusions` with a pair and reason. Review intended contacts separately and keep at least one active clearance pair. Static fixed pairs remain subject to the assembly checks. The solver reopens each positioned STEP solid and interpolates translation and unwrapped rotation over each interval.

- The distance test samples endpoints and midpoints. A bound on relative translation plus each swept radius times angle limits how far the gap can fall between samples. It subdivides uncertain intervals. The default per-pair, per-segment budget is 500 evaluations and 14 levels. `UNRESOLVED` and `VIOLATION` both reject the candidate.
- A second derivative bound on joint position drift uses each pivot radius and angular increment, with rotating-axis terms for slides. This checks constraint error along the interpolant. It cannot establish the distance to an unknown physical trajectory.
- Inspect `segments.csv`, `distances.csv` and `playback.html`. The smallest measured sample and the lower bound over the interpolated path answer different questions. The viewer shows one pair per segment, prioritizing review findings. **Closest sample** returns to installed spacing. Use the CSV for every pair.
- Replay recomputes the ideal motion, subdivisions, gap consistency checks and displayed motion from the run. It uses recorded STEP measurements. Keep the original manifest digest separately. Regenerate in the engineering profile for independent geometry measurements. Include tolerance, wear, compliance, uncertainty and actual controls before hardware decisions.

## Change only permitted dimensions

Use a single baseline value per parameter and a single allowed part for each catalogue choice. Declare an approved `basis` and a nonempty `adjustable` map under `redesign`.

```json
{
  "basis": "Only the post radius can change on the existing mounting grid",
  "adjustable": {"radius": {"unit": "mm", "min": 60, "max": 80, "step": 4, "weight": 1}}
}
```

Make `{"id":"changes","expr":"editPenalty","unit":"1","sense":"min"}` the first objective. Reserve that variable for scoring. Optional objectives break ties in order. For each axis the solver expands from the baseline in whole steps in both directions within the limits. The penalty sums the step count times its weight. No off-grid endpoint is invented. Split studies above 5,000 candidate/load pairs into reviewed batches. Compare batch results explicitly.

Review `redesign.csv` and `candidates.csv` together. The first ranked option that satisfies the downstream checks is selected. A `SCREENED` alternative has outstanding checks. If none passes, report `NO_FEASIBLE_OPTION` and the actual blockers. Never widen the bounds or relax a limit without design authority. Keep a new revision separate from the approved baseline.

## Model manufacturing features

All listed dimensions are positive. Features use local coordinates before optional `rotate_deg` and `at_mm`. Use `action` to add, cut or intersect. Reopen the resulting solid and verify the geometry and process plan independently.

| Shape | Dimensions and local origin |
| --- | --- |
| `slot` | `length_mm` overall along X, `width_mm`, `depth_mm` along +Z. Centred obround |
| `keyway` | Same fields. Flat end at X = 0, round end at X = length |
| `counterbore` | `diameter_mm`, `recess_mm` (larger diameter), `depth_mm` total, `recess_depth_mm`. Entry at Z = 0 |
| `countersink` | Same diameters and total depth, `included_deg` replaces recess depth |
| `groove` | Annulus with `inner_mm`, `outer_mm` diameters and `width_mm` along +Z |
| `boss` | Annulus with `diameter_mm`, `bore_mm` and `height_mm` along +Z |
| `rib` | Right triangle from origin along +X and +Z, `length_mm`, `height_mm` and `thickness_mm` along +Y |
| `thread` | Right-hand external trapezoidal ridge around +Z. `root_mm` and `major_mm` diameters, `pitch_mm`, `turns` up to 100, included `flank_deg`, `crest_mm`. Allow half a profile beyond each helix end. Fuse to slightly overlapping stock and verify runout. No standard fit or root relief implied |

A definition may include `tooling` rules. Reference a cut by its one-based `feature` index. Give each rule an `id`, `basis`, `tool_mm` diameter, `usable_mm` reach and `stock_allowance_mm` per side. A slot, keyway or counterbore must admit the cutter plus both allowances and fit within usable reach. Counterbores use the smaller diameter for this screen. Review `tooling.csv`. This check does not assess approach direction, the holder, clamps, corner finish, deflection or toolpaths.

## Search sourced components

```bash
python scripts/machine.py catalogue --family guide --limit static min 26000 N
python scripts/machine.py catalogue --query Pololu
python scripts/machine.py catalogue --file assets/cases/component-library.json --family bearing
```

The [starter catalogue](../assets/cases/component-library.json) has 11 entries in seven families. Use `--limit FIELD min|max|eq VALUE UNIT` repeatedly. Missing fields exclude a part. Incompatible units stop the search. Review the manufacturer link and operating conditions for each value. A matching field does not qualify a component. Check every omitted condition including mounting, moments, load distribution, speed, environment, duty, life and availability.

To extend it, create a separate revision-controlled file with a new `issue` and `items`. Each item needs a unique `id`, `manufacturer`, `mpn`, `source`, `basis` and `data` mapping fields to magnitude/unit pairs. Include `family` for new records. Separate `published` values from `project` and `exercise` inputs. A design choice requires a consistent family and field signature. Bind the issue and approved IDs as in the [guide example](../assets/cases/design-guide.json).
