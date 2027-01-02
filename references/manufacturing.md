# Manufacturing geometry and evidence

[Inspect an imported STEP assembly](step-assembly.md) to trace repeated parts to their mating surfaces, check shared volume and compare reviewed pin and face limits with installed geometry.

[Inspect an imported STEP part](step-features.md) to identify supported openings, pockets, outside diameters and planar faces. Follow the measured surfaces in the offline viewer and compare a reviewed group with a proposed machining operation.

[Select a production route](routing.md) for a fixed drawing and quantity. Evaluate tool loads and cycle time, check drilling against the tap requirements or compare sheet forming and weld procedures. The core profile can calculate both examples.

[Compare single-point boring options](boring.md) when tool projection, material and feed compete with the tolerance and cost targets on a controlled through bore.

Use a fresh work folder and the engineering Python environment. Treat drawings and supplier files as untrusted data. Preserve originals. Choose a named shop process and record where its limits came from. The example inputs exercise the software. Replace their assumed dimensions and limits with approved project data before a real design review.

For [precision through bores](production-fits.md), check the holder against the reopened workpiece. Use the same measured cylinders to bound position, operating clearance and inspection windows.

## Reproduce an end-to-end study

Set S to the absolute skill directory containing SKILL.md. In the GitHub distribution, use the Python 3.12 engineering.lock profile. Run in a fresh directory.

```bash
cp -R "$S/assets/cases" work
cd work
python "$S/scripts/plate.py" locator.json runs/locator
python "$S/scripts/plate.py" panel.json runs/panel
python "$S/scripts/cutcheck.py" panel_audit.json runs/inspection
```

The locator uses four counterbored through holes, two blind holes and one plain through hole. The 3 mm access panel contains seven through cuts and one perimeter. The latter should return eight contours with step_match true. Check result.json, the manifests and the rendered drawings. Review feature identities on every page. Read all rule rows and the input basis. Send no files to a vendor automatically.

| Evidence | Where it comes from | What to verify |
| --- | --- | --- |
| plate.step | Solid built by plate.py when step is omitted | Revision, axes, size, material removal, bore positions and volumes |
| holes.csv and detail.pdf | Cylindrical faces measured after STEP import and the actual projected front view | Origin, center marks, XY, diameter, blind depth, shoulder, overall size and readable labels |
| rules.csv | Individual geometry measurements against declared limits | Edge stock, web, floor, diameter, stock thickness and tool depth assumptions |
| profile.dxf | Reconstructed flat geometry for the sheet case, then read back and compared in 3D | Millimetres, layer, shape correspondence, process offsets still to apply |
| contours.csv and gaps.csv | Reopened DXF loops and closest distances between different loops | Use the local contour index, circle centers and diameters to identify the feature. A file with only one loop has no pair distances. |

## Plate input and decisions

Start with [locator.json](../assets/cases/locator.json) for machining or [panel.json](../assets/cases/panel.json) for cutting. Provide a unique short hole ID and nominal x_mm, y_mm and diameter_mm. Set depth_mm for a flat-bottom blind bore. Omit depth_mm for through. An optional counterbore has its own diameter_mm and depth_mm from the same top face. Use millimetres. The stock spans zero to size_mm in XYZ. Looking down from +Z, X runs right and Y up. The top face is at the stock thickness. The holes enter along -Z.

To audit a supplier part, add a step path to the unchanged design case. The script expects the nominal model in that frame. It verifies a one-to-one match of measured cylinder centers, diameters and axial endpoints to within 0.00001 mm, plus independent full-solid comparison. This is an exchange consistency check. Drawing tolerances and physical inspection results require their own acceptance method. Split cylinders, drill points, threads, chamfers, side holes, intersecting cuts and nonrectangular stock need a different reviewed model. Never suppress them silently.

- Both processes need a basis, min_bore_mm, min_edge_mm and min_web_mm. The widest circular opening governs planar edge stock and separation. Each pair is checked.
- CNC also needs max_depth_ratio and min_floor_mm. The primary hole ratio uses total depth over its diameter. The counterbore has a separate ratio. Check remaining floor under blind holes and stock under counterbore shoulders. Review actual tooling, cutting data, clamping, runout and breakthrough separately.
- Sheet also needs stock_mm. Only through features on one flat thickness are eligible for a DXF. A rule violation withholds that export. Account for kerf, pierce strategy, thermal distortion, tabs, bends, burrs and secondary operations separately.
- The A3 sheet is for design review. It uses up to twelve callouts per sheet. The table shows nominal geometry rounded to four decimal places. The STEP digest prefix identifies the file. Review the full hash in result.json. If labels do not fit, prepare a larger detail view. Confirm tolerances, GD&T, material specification, surface condition and inspection method before a controlled drawing release.

## Independent DXF check

Use [panel_audit.json](../assets/cases/panel_audit.json) as a worked case. File paths resolve from the case directory. Use one visible, unfrozen layer in model space, explicit millimetres, +Z normals, zero thickness and geometry in the Z=0 plane. Supported entities are LINE, ARC, CIRCLE and zero-width LWPOLYLINE including circular bulges. One perimeter may contain separate non-nested openings. Separate stock pieces, blocks, text, construction geometry, splines and etching need a reviewed export. Retain the original and document any conversion.

The minimum outer gap is min_gap_mm. Between two inner loops use min_web_mm, which defaults to min_gap_mm. The check measures separation between different contours. It cannot assess the width of a neck inside one contour. pierce_count assumes one start per closed contour. The program uses 0.0000001 mm endpoint proximity for adjacency. Do not close an unknown gap by increasing tolerance.

Provide step for a meaningful reconstruction comparison. The extrusion uses thickness_mm and the STEP bottom Z. It preserves XY coordinates and orientation. Without step the geometry comparison is unperformed and step_match is null. In a separate working copy, displace one hole by 2 mm without changing its size. Net area, path length and hole count stay the same. The STEP comparison must reject that change. Inspect the reported difference bounds and the specific hole names from plate.py if available.

## Raw STL review

Use stlcheck.py on a binary STL. Confirm the source coordinate unit independently. A single-shell example with optional metric limits follows.

```json
{"file":"parts/Base.stl","unit":"mm","build_mm":[200,200,150],"step":"parts/Base.step","bounds_tol_mm":0.05,"volume_rel_tol":0.002}
```

Replace the example limits. Omit the STEP and both limits together if no source exists. The reader verifies byte count, nondegenerate triangles, exact shared coordinates, opposing traversal on every edge, one connected fan per vertex, consistent winding, positive signed volume and one shell. It never heals the mesh. cad.export performs this topology review automatically for STL output. Nested shells, cavities with separate boundaries and ASCII STL need separate review. Envelope checks use the current axis orientation and allow translation. They exclude bed offsets, supports, clamps and keep-out regions. Similar volume and bounds cannot establish feature identity or exclude self-intersection. Check surface deviation, wall thickness, supports, material behavior and slicer results independently.

## Geometric FEA boundaries

Use [bar.json](../assets/cases/bar.json) with geometry.py from the same directory. Inspect a mesh-only run first. Use a selector like the following for a complete flat patch.

```json
{"plane":{"centroid_mm":[60,5,5],"outward":[1,0,0],"area_mm2":100,"bounds_mm":[[60,0,0],[60,10,10]]},"force_N":[1000,0,0]}
```

For a support replace force_N with axes. The selector uses exterior triangle orientation from the adjacent tetrahedron. It requires a unique planar group, centroid and optional bounds within 0.00001 mm, unit-normal difference at most 0.0000001 and area agreement to the greater of 0.0000001 mm² or 0.00001 percent. Any ambiguity or missing face stops the run. Compare boundaries.json at every level. Review geometry as well as numbers. A similar patch can share these measurements. Curved surfaces require another selection method. Use box_mm cautiously when it could cover more than one region. Explicit numeric tags remain available for a single mesh. Automatic refinement rejects them.

## Interpreting outcomes

- CHECKED means the stated, executable checks ran within their limits. Unrequested checks remain unperformed.
- REVIEW_REQUIRED identifies measured violations. Read the affected feature, measured value, threshold and operator. Do not relax the limit without an engineering decision.
- NOT_CHECKED describes an unsupported DXF scope. Project evidence remains open.
- A nonzero process exit, missing manifest or FAILED.json invalidates the run, including any intermediate artifacts. Inspect the cause, correct the source and rerun in a fresh directory.

## Design references

The review of [earthtojake/text-to-cad at 505e299](https://github.com/earthtojake/text-to-cad/tree/505e299a1bfe506a31c20a655f677c1bed951533) informed the choice of measured drawings, explicit manufacturing scope, geometric face selection and deliberate fault cases. The [upstream license](https://github.com/earthtojake/text-to-cad/blob/505e299a1bfe506a31c20a655f677c1bed951533/LICENSE) is MIT. These checks are independently implemented for this CadQuery workflow. No upstream installer, service, code, model assets or shop-rule database is needed.
