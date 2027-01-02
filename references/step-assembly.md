# Inspect a STEP assembly

Use the engineering profile for a self-contained, rigid STEP assembly with at least two solids. Start from a separate project folder. Keep the drawing, revision and units alongside the original STEP. Use [single-part inspection](step-features.md) for one solid. Use [assembly design](general-design.md) when defining geometry and declaring its mates in advance.

## Discover occurrences and interfaces

Set `S` to the workbench directory. Put this job in `job.json` beside the assembly.

```json
{"step":"assembly.step","search_mm":0.5}
```

```bash
python "$S/scripts/machine.py" doctor --profile engineering
python "$S/scripts/step_assembly.py" job.json inspection
python "$S/scripts/step_assembly.py" job.json inspection --verify MANIFEST_DIGEST
```

Substitute the separate `manifest_sha256` value from the first run. Replay imports the original STEP and regenerates every output. Keep the same Python environment, source files, locations and software version. Use new output directories after each change.

1. **Count the parts.** Reconcile `parts.csv` with the drawing and BOM. A `P` record is one placed solid. The numeric path distinguishes instances, even if STEP labels repeat. A multi-solid product may contribute several entries. Coincident solids still need investigation. Volume sums count each occurrence independently.
2. **Review the pairs.** Read every row in `pairs.csv`. A pair with positive shared solid volume is an interference, including a nested solid or a modeled press fit. Investigate the purpose of the overlap. A zero minimum distance alone does not prove useful contact. Review `unmatched_nearby_pairs` and all missing expected interfaces.
3. **Inspect the proposed mates.** Open `report.html` offline. Choose Interfaces to see both surfaces, Parts to identify repeated components, or Pairs to examine a possible collision. Select **Isolate** for the selected faces. **Explode** shifts components for viewing only. It can leave concentric parts superimposed and has no relation to an installation path. Measurements always use the assembled positions.
4. **Follow the IDs.** `P002.F0003` means face F0003 on occurrence P002. Match `interfaces.csv` to the local IDs under that occurrence in `features.csv`. Review `result.json` for all features, corresponding surfaces, unresolved items, operation candidates and the original STEP digest. Use the [production route](routing.md) workflow separately to evaluate machining options.

## Plan removal and installation

Use the same register and search distance to [plan service access](service-plan.md). Choose permitted exits, tool envelopes and clearance requirements from the maintenance procedure. Static fit checks and service checks can share a job. Review each result independently.

## Apply drawing limits

After verifying the intended surfaces, use a second job in a fresh run. Keep the exact part file and search distance. Copy the original `step_sha256` and `register_sha256`. Each `interface` must identify a different measured candidate. Substitute actual drawing references and reviewed values. The example numbers below are illustrative.

```json
{
  "step":"assembly.step",
  "step_sha256":"STEP_DIGEST",
  "register_sha256":"REGISTER_DIGEST",
  "search_mm":0.5,
  "checks":[
    {"interface":"M0001","basis":"Illustrative locating pin drawing A",
     "clearance_mm":[0.03,0.10],"max_offset_mm":0.03,"min_overlap_mm":13.9,
     "variation":{"shaft_pm_mm":0.008,"bore_pm_mm":0.008,
                  "radial_shift_mm":0.005,"axial_shift_mm":0.05,
                  "min_radial_gap_mm":0.01}},
    {"interface":"M0002","basis":"Illustrative shoulder gap B",
     "min_mm":0,"max_mm":0.03,
     "variation":{"closing_mm":0,"opening_mm":0.02}}
  ]
}
```

Use the same CLI with the second job and its own digest. Check `checks.csv` and `checks` in the JSON result. Review the governing margin in mm, all failed criteria and the complete `unbound` list. The comparison uses the existing [fit and gap budget](general-design.md#fit-and-gap-checks). Unknown variation must remain open. A zero is an explicit engineering assumption.

- **Cylindrical fit.** The first part supplies the outside diameter d, the second the bore D. The diametral range is D − d plus or minus the sum of the two diameter half-widths. The smallest radial clearance is half the lower diametral limit minus the measured axis offset and extra radial shift. Compare this with `min_radial_gap_mm`. Check both diametral limits and worst offset separately. Compute engagement as the common length of the two finite axial intervals. The smaller overlap after shifting the bore by either extreme of the axial allowance governs.
- **Opposed planes.** Subtract the closing allowance from the measured gap and add the opening allowance to it. Compare both extremes with the gap limits. The projected area is geometric evidence only. It excludes holes and does not predict actual contact pressure or seating. A blocked projection cannot be bound.
- **Disposition.** Exit 0 means `REVIEW_REQUIRED`, even if all supplied budgets pass. Exit 3 preserves `LIMIT_MISMATCH` or `INTERFERENCE` on replay. Interference takes precedence in the headline. Read both `failed` and `interferences`. Exit 2 means invalid input, an execution error or failed verification. Never rely on a partial folder.

## Detection limits

Lengths use imported millimetres. `search_mm` defaults to 0.5 mm. It screens pair proximity, maximum cylindrical axis offset, absolute radius difference and separation of opposed planar faces. It never sets a drawing limit. Verify the selected search distance against the expected interfaces. IDs can change on re-export. A changed input or search requires a new inspection and fresh binding review.

The reader traverses the located STEP product structure and preserves repeated instances. It rejects non-solid leaves, solids with sealed internal voids and linked STEP document files. Check the transferred count and positions independently because translation can omit unsupported source entities. Limits are 64 solids, 32 nesting levels, 4,000 faces, 100,000 nearby surface comparisons, 5,000 interface candidates and 500,000 display triangles. Large intersections can still be expensive.

Fit discovery requires [recognized complete cylindrical lands](step-features.md#how-recognition-works), axis sine at most 10⁻⁹ and engagement above 0.00001 mm. Counterbore steps are separate lands. Plane discovery requires opposed parallel normals and a shared trimmed projection above 0.00001 mm². Gaps below zero by at most 0.0000001 mm are treated as coincident. For gaps above 0.00001 mm the projected patch is swept across the gap to flag intervening material. Smaller gaps require independent obstruction review. The fit and gap solver uses a 10⁻⁹ mm numerical margin allowance.

Check every flagged surface and every expected mate that was missed. Skew axes, interrupted surfaces, threads, floating patterns, deformable contacts, thermal changes, access and motion require separate models. Use [production fits](production-fits.md) for datum and inspection budgets. Confirm the manufacturing process and physical assembly before release.
