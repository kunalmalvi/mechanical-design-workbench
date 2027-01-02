# Inspect a STEP part

Use this inspection when you have a solid and need to know what the geometry actually contains. It works without the original CAD history. For example, a circular wall could belong to a bore, a shoulder on a shaft, a boss or a rounded corner. Verify the surrounding faces before assigning an operation.

For multiple installed parts, use [assembly inspection](step-assembly.md) first. Keep the occurrence and placement when reviewing a separate part.

## Read the geometry

Use the engineering profile and a separate project folder. Set `S` to the absolute workbench directory. Preserve the original part. Export one solid at a time for assemblies, recording its occurrence and datum frame. Put `part.step` next to `job.json`.

```json
{"step": "part.step"}
```

```bash
python "$S/scripts/machine.py" doctor --profile engineering
python "$S/scripts/step_features.py" job.json inspection
python "$S/scripts/step_features.py" job.json inspection --verify DIGEST
```

Use a new directory for each inspection. Retain the printed `manifest_sha256` separately and substitute it for `DIGEST`. Verification reimports the source and rebuilds the results in a temporary directory. Keep the runtime, scripts and relative source locations with the run. A digest supplies an integrity check only if its origin is trusted.

- Open `report.html` locally. Drag to rotate, click the part or choose a record. **Isolate** displays the associated faces alone. Use the register to reach hidden surfaces. The arrows rotate a focused view, plus and minus zoom, and Home resets the camera. Mesh shading and edges are for navigation. Use the recorded measurements for comparisons.
- Read `result.json` for solid volume, bounds, feature coordinates, faces, unresolved items, operation candidates and outstanding review. Use `features.csv` for the combined feature and plane register. Arrays and objects in CSV cells use JSON.
- Check one dimension or volume independently. Confirm model units against a known drawing dimension, compare both ends of any bore, look for omitted features and reconcile part revision and orientation. Report every mismatch. IDs belong to a single inspection. A re-export may reorder them.
- Exit 0 means the report was produced or replayed and still needs review. Exit 3 records a dimension or quantity mismatch, including on successful replay. Exit 2 means inspection or verification failed. Read the error and any `FAILED.json`. Never continue from an incomplete folder.

## Interpret the register

Coordinates and lengths are millimetres in the STEP import frame. Normals point out of the solid. `axis` points from `start_mm` to `end_mm`. For a blind feature or counterbore the start is the opening or recess. Either end can be first on a through feature or external diameter. `length_axis` is an in-plane direction along a long edge. For a square either edge direction is possible.

| Record | Measurement | What still needs a decision |
| --- | --- | --- |
| `through_hole` | Diameter and full span between two planar openings | Confirm the starting stock, drill side, breakout, center positions, threads and gauge plan. A tube can have an existing bore. |
| `blind_hole` | Opening to a closed flat bottom | Check tip geometry and floor allowance. |
| `through_counterbore` or `blind_counterbore` | Small diameter, total span, recess diameter and depth | Straight small-bore length is total span less recess depth. Check shoulder finish and coaxiality. |
| `outside_cylinder` | Complete diameter and land length | Determine whether the surface is a journal, boss or another form. Check access, runout and shoulder relief. |
| `pocket` or `window` | Closed rectangle, rounded rectangle or straight slot with semicircular ends. Overall length, width, corner radius and depth or through span | Check cutter radius, internal relief, floor and approach. A sharp internal corner needs separate review. |
| `plane` | Net area, centroid, normal, inner-loop count and supported outer profile | The centroid can lie inside an opening. Confirm datum, actual machining boundary, fixturing and stock. |

`span_to_size` divides the span by diameter or short width. For a counterbore it uses total depth and the small diameter. This is a geometric ratio. Tool projection, stickout and holder clearance require separate checks.

## Check a proposed operation

First inspect the part and locate the intended `R` record under **Operation candidates**. Review all its member IDs, their positions and the physical setup. Use a second case with the original STEP digest, the first report's `register_sha256` and the SHA-256 of the exact [routing study](routing.md). Compute the study digest with `python -c "import hashlib, pathlib; print(hashlib.sha256(pathlib.Path('route.json').read_bytes()).hexdigest())"`. Replace the three placeholders below.

```json
{
  "step": "part.step",
  "step_sha256": "STEP_DIGEST",
  "register_sha256": "REGISTER_DIGEST",
  "file": "route.json",
  "file_sha256": "STUDY_DIGEST",
  "analysis": "estimate",
  "bindings": {"Pilots": "R0001"}
}
```

Run `step_features.py` with the second case and a fresh directory, then replay that run with its own digest. Bindings map stage IDs to distinct candidates within one `routing` screen analysis. Bind only literal drawing values. The comparison leaves the study unchanged and identifies unbound stages and candidates. Examine `comparison.csv` and `routing.comparisons`. Compare the dimensions recorded in the register with the literal study values. A difference of exactly 0.00001 mm is within the numerical allowance. A larger difference triggers a discrepancy. Compare counts exactly. This numerical allowance is independent of the drawing tolerance.

- `drill` groups complete through bores between the same pair of faces by diameter and span rounded to nine decimal places, the precision of the stored register. Compare group size, diameter and thickness. Confirm whether a modeled diameter actually represents a pilot.
- `outside` compares final diameter and length. Verify stock diameter and whether turning or grinding makes sense.
- `face` compares the outer rectangle with the longer side as length. Check the programmed feed direction and obstructions separately. A rectangle may have openings.
- Other forms stay in the inspection. Tapping, threads, pocket strategies, machining order, capability and cost need their own evidence. Preflight, solve and verify the route separately only after reconciling the drawing and the complete job.

## How recognition works

The importer requires one valid positive-volume solid with a single closed shell. It rejects extra imported faces, edges or vertices. The recognizer follows the edges of a planar loop into adjacent analytic walls. It checks edge lengths, rail direction, translated opposite edges, areas, oriented normals and the opposite loop. Matching circle segments can form one cylindrical wall. A complete concentric annular step joins two cylinders into a counterbore. For cuts the profile is swept along its axis through the part and beyond the open ends. An intersecting volume blocks recognition.

Matching uses a 0.00001 absolute threshold in mm or mm² with a relative term of 10⁻¹⁰ on scalar comparisons and a 10⁻⁸ direction residual. Use a separate method for features near these scales. Limits are 5,000 faces, 5,000 planar loops and 500,000 display triangles. Large parts and many holes can make solid intersections expensive.

Inspect `unresolved` for unmatched inner loops, nonstandard planar boundaries and unassigned curved faces. Interrupted bores, cones, open cuts, drafted walls, compound recesses, floor islands, threads and freeform surfaces require manual interpretation. A zero count says only that these checks raised no flags. STEP translation can omit metadata or geometry. The tool cannot establish complete feature coverage, drawing intent, PMI, material, tool access or manufacturing approval.
