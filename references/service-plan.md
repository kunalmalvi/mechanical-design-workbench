# Plan access to a STEP assembly

Start with an [installed assembly inspection](step-assembly.md) in the engineering profile. Confirm the STEP revision, coordinate system, solids, installed positions and occurrence IDs against the drawing. Retain the result, job and independent manifest digest. A tool envelope describes the space occupied by the tool during travel. Model the handle and holder where they affect access.

## Define the work

Choose one or more targets. Supply a separate route for each permitted exit or tooling option. Include routes for other parts that may come off. Every occurrence without a route stays fixed, including guards and site obstacles. Keep at least one fixed reference. Include fasteners, temporary supports and nearby obstructions in the model when they affect access. Record any omissions.

Make a new job using the same file and search distance as the inspection. Paste both digests from the reviewed register. This example uses the six-solid bay. P004 is the cartridge and P006 is its cover. Confirm every ID before reuse.

```json
{
  "step": "bay.step",
  "step_sha256": "STEP_DIGEST",
  "register_sha256": "REGISTER_DIGEST",
  "service": {
    "basis": "Illustrative bay A, overhead service procedure",
    "targets": ["P004"],
    "clearance_mm": 1,
    "routes": [
      {
        "part": "P004",
        "axis": "+Z",
        "tools": [
          {
            "envelope": {"shape": "cylinder", "at_mm": [0,0,16], "diameter_mm": 12, "length_mm": 4},
            "seats": ["P004"],
            "reach_mm": 0,
            "axis": "+Z"
          }
        ]
      },
      {"part": "P006", "axis": "+Z", "tools": []}
    ]
  }
}
```

- **Motion.** Use exactly one of `axis` or `path_mm` per part and per tool. A signed axis such as `-X` extends the trailing face outside the original assembly box by the requested clearance plus 1 mm. Use 2 to 33 XYZ offsets for a custom path, for example `[[0,0,0],[0,6,0],[20,6,0]]`. Offsets are cumulative from the working or installed pose in world millimetres. Each segment is a straight translation. Its length must exceed 0.00001 mm. The final box must clear the full original assembly along at least one axis.
- **Prerequisites.** Put IDs in the optional `after` list when a procedure requires those parts to be removed first. Apply the requirement to each relevant alternative. The planner adds geometric prerequisites. Specify every movable part as a target to plan full disassembly down to the fixed reference.
- **Tools.** Supply a list even when empty. Each tool approaches along the reversed path, works at zero offset and withdraws before the next tool or part moves. A cylinder starts at its base centre along +Z. A box starts at its low corner and uses `size_mm` for its three dimensions. Optional `rotate_deg` applies XYZ world rotations about the local origin in order, before translation to `at_mm`. The minimum tool-to-target distance at the working pose must be at most `reach_mm`. Check the exact engagement feature independently. The envelope must clear the target during travel too. An empty tool list assumes access needs no tool.
- **Starting seats.** List a contacting occurrence in `seats` only for an intentional release. To waive running clearance for the first segment against that occurrence, the initial distance must be within 0.00001 mm and both complete solid boxes must meet at a common world coordinate plane. Relative motion must open that plane strictly beyond the required clearance and numerical guard by the first waypoint. Separation then grows linearly from zero along the normal. The reverse exception applies on final seating. All other segments and pairs retain the clearance test. An unsupported touching pair stops the route. Check seated fit and tolerance independently.
- **Allowances.** Include the required running gap, placement uncertainty and handling allowance in `clearance_mm`. The planner adds 0.00001 mm for numerical comparisons. Equality with this guarded threshold fails. Limits from static interface checks stay separate.

## Run and interpret

```bash
python "$S/scripts/step_assembly.py" service.json access
python "$S/scripts/step_assembly.py" service.json access --verify MANIFEST_DIGEST
```

Replace the digest with the value from the first command. Verification reimports the source and reproduces the evidence in the same environment. Use a fresh folder for changes.

1. Open **report.html**. Select **Disassembly** or **Installation** and move the travel slider for each step. Already removed parts disappear. **Routes** shows candidate motions in the original assembly, including rejected trials. Orange marks obstructions or unresolved checks for the selected motion. The display interpolates the path independently of the measured clearances.
2. Review **routes.csv** for explicit predecessors, measured blockers, unresolved pairs, fixed blockers and failed conditions. The route ID applies to all its tools and its part. A blocker may be absent by the time the step runs. Confirm the assembly remains supported.
3. Review **segments.csv**. Read `in_sequence` to identify the pairs still present during the selected plan. A row covers one straight segment against one other solid. Travel `at_mm` and unresolved intervals are measured from that segment's start. Checks against a given part stop at the first failed or unresolved segment for that motion. A sample is an observed distance. A lower bound covers the full interval.
4. Read **sequence.csv** and **installation.csv** together. These files exist only for a complete sequence. All offsets use the same installed frame. Approach and withdrawal are separate actions. The reverse sequence reverses operation order and all waypoints while preserving the surrounding parts. Move removed items completely out of the work area between operations.
5. In **result.json**, inspect `service.additional_removals`, `remaining`, `governing_segment` and `seat_releases`. The lowest running bound excludes released seats and parts already out. A null governing segment means no ordinary running pair was active. Check drawing mismatches, unbound mates and interpretation holds separately.

## Evidence and limits

The first bound uses the swept box for each straight motion. An axis separating the swept and stationary boxes gives a conservative lower distance. Otherwise the [motion bound](../scripts/sweep.py) measures solid distances at endpoints and midpoint. On an interval of length L every point lies within L/4 of a sample. Rigid translation can reduce separation by at most that travel. Subtract L/4 from the smallest of those distances and subdivide if the bound is insufficient. A sample at or below the guarded limit stops that pair. Positive initial shared volume in the assembly prevents any sequence. A tool occupying another part at its working pose requires that part out first. It can never pass through the part being serviced.

The search visits sets of removed occurrences in breadth-first order, using input order to break ties. Reaching the same removed set leaves identical obstacles because tools and removed parts leave the work area. The first complete result uses the fewest removals among the routes whose active checks are bounded. Unresolved pairs require the obstacle removed before a route can be used. An unresolved pair against a fixed body cannot be used. Time, cost, tool changes and unmodeled routes may favor a different procedure.

| Service result | Interpretation |
|---|---|
| `SEQUENCE_FOUND` | Review the reversible sequence for the declared envelopes and allowances. The top-level result remains at least `REVIEW_REQUIRED`. |
| `NO_SEQUENCE` | No complete order among the declared alternatives. Inspect prerequisites, reach, exit distances and fixed blockers. |
| `UNRESOLVED` | No verified order and at least one relevant comparison remains unresolved. Review the interval evidence. |
| `SEARCH_LIMIT` | The state budget stopped the search. No partial installation is issued. |
| `INTERFERENCE` | Resolve installed volume overlap before planning reversible motion. |

The CLI returns 0 for review, 3 for a negative or incomplete result, and 2 for invalid input, failed execution or replay mismatch. A drawing mismatch or installed interference takes headline precedence. Read both statuses when supplying static checks and service routes together.

Limits per inspection include 128 routes, eight tools per route, 128 tools total and 30,000 segment records. `max_states` defaults to 10,000 and can range from 1 to 50,000. `max_evaluations` per adaptive segment defaults to 1,500 and can range from 3 to 10,000. Maximum subdivision depth is 20 with 100,000 adaptive samples across the job. Review scale, pose and tolerances before relying on CAD distances.

This model assumes one rigid translation at a time, fixed surrounding poses and reversible operations. It does not evaluate thread turns, tool actuation, load support, flexible parts, regripping, human reach, simultaneous motions, hazards or space beyond the exit. Confirm these in an independent engineering review and a controlled physical trial.
