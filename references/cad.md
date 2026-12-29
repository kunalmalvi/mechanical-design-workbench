# CAD and mechanism workflow

For plate details, measured hole schedules, DXF to STEP inspection and printable-mesh checks see [Manufacturing geometry](manufacturing.md). The slider rod now passes through cutcheck.py on every export. Read rod_profile in result.json. A requested STL export also checks each raw binary shell and includes stl_checks. Use STEP alone for solids with nested shells until those shells can be assessed separately.

For pin and slide constraints, signed gear relations, assembly motion and machining features follow [Mechanisms and redesign](mechanisms.md). Use the [swing input](../assets/cases/design-swing.json) for an example that derives the hinge from the exported geometry.

## Generate the right geometry

Use the user's target system if available. Confirm the actual kernel, native license and export capabilities. CadQuery with OpenCascade is a portable route to editable Python and B-rep solids. STEP transfers geometry. The parametric history stays in the script. Supply native features or a macro only when targeting that system and identify which regeneration checks ran.

1. Establish part origins, axis conventions, stock, scales and interface control dimensions. Define independent parameters in a single validated input. Derive hole patterns, offsets, fastener sizes, bearing seats and limits of travel. Reject negative walls, impossible patterns, missing thread engagement and out-of-range configurations.
2. Build each manufactured part in local coordinates. Position separate occurrences using explicit transforms and stable IDs. Preserve purchased envelopes and source part numbers. Identify suppressed threads, seals, rolling elements, lubricant paths and hardware. Check assembly order, fastener access, tool approach, service removal, fastener retention, fits and tolerance extremes.
3. Calculate positions from joint closure or a constraint solver. Check DOF, branch continuity, transmission angle, singular positions, stops and speed/torque limits. Check minimum clearance and collisions at extrema and through travel, refining near possible contact. Distinguish intentional contact, interference fits, clearances and actual clashes. Sampling can miss intermediate events.
4. Rebuild the nominal and bounding configurations. Reimport STEP, compare counts, known datums, volumes, diameters and bounding boxes. Check STL watertightness, orientation, tessellation error and units separately. Inspect DXF units, closures and repeated contours. Use a drawing generator for dimensions, cutting planes, centerlines, finish, projection, fits and revision. Treat a projection or flat contour as a geometry aid only.

## Use cad.py for a new machine

The exporter indexes centers and bounds to shortlist possible STEP matches. Every accepted match must still pass the volume and Boolean shape tests, with one imported solid per original. The collision search sweeps the least crowded bounding-box axis before intersecting candidate solids. Dense overlaps can still require many Boolean operations. For positioned assemblies, define [fit and gap checks](general-design.md#fit-and-gap-checks) to measure both exported representations.

Set PYTHONPATH to include the installed scripts folder. Import CadQuery and cad.export in the new project script. Each dictionary value must be a positioned CadQuery shape with one solid. Pass unique ASCII occurrence names and an existing clean output directory. Supply material labels only with evidence. For example, build a two-hole mounting foot from measured inputs and retain the code.

```python
import cadquery as cq
from cad import export
from caseio import run, fields, scalar, check

def build(c, out, base):
    fields(c, "length_mm width_mm thick_mm pitch_mm bore_mm")
    L,W,t,p,d = [scalar(c[k],0) for k in
                 "length_mm width_mm thick_mm pitch_mm bore_mm".split()]
    check(p>d and L>p+d and W>d, "holes outside stock or overlapping")
    foot = (cq.Workplane("XY").box(L,W,t).faces(">Z").workplane()
            .pushPoints([(-p/2,0),(p/2,0)]).hole(d).val())
    return export({"Foot_01":foot},out,stl=True)

if __name__ == "__main__": run(build)
```

For imported geometry run cad.py with `{"step":"assembly.step"}`. Read indexed solid volumes, volume centroids, bounds and overlap volumes. Pairwise checks can be expensive for large assemblies. Work in subassemblies if necessary. Confirm ordering separately from BOM names. An invalid shape, missing surface-only part or failed boolean requires investigation.

## Run the slider-crank family with slider.py

```json
{"radius_mm":25,"rod_mm":110,"diametral_gap_mm":0.08,"rpm":120,"slider_kg":0.5,"drag_N":25,"pose_deg":45,"checks":24,"stl":true}
```

Use CadQuery 2.7, ezdxf and NumPy 2 or compatible equivalents. Check radius above 16 mm, rod center distance greater than twice the radius plus 32 mm, gap between 0 and 1 mm exclusive, and positive translating mass and speed. These bounds belong to this geometry only. The family models a frame with integral guides, rotating crankshaft, collar, two shoulder pins, rod and crosshead. It uses a common nominal gap for the guide, shaft and eyes. Detail individual fits, retention, lubrication, shaft coupling, mounting, material, guards and stops for the actual duty before any build decision.

Read assembly.step, parts, bom.csv, projection.svg, flat rod.dxf, rod_local.step, interference.json and motion.csv. Occurrence STEP files use assembly coordinates. The local rod starts at z=0 with bores on the X axis. Check the exported pose and the separate sampled sweep. Inspect the DXF in the receiving program before CAM. A 1:1 contour does not include kerf compensation.

Set angle zero at outer dead center. For the positive square-root branch use x = r cos θ + √(L² − r² sin² θ). Verify stroke 2r and rod length at each station. Use time derivatives for slider velocity and acceleration. With prescribed speed, lumped translating mass and constant opposing load, evaluate generalized drive torque using axial effort times dx/dθ. Compare work per revolution to resisting force times 4r in metres. Include rotary inertia, rod dynamics, friction, losses, acceleration ramps and duty independently when selecting the drive. Never use default test values as project requirements.

## Generate a general arrangement with sheet.py

Use CadQuery/OCP, ReportLab, PyMuPDF and cad.py. Supply a STEP in mm, short printable ASCII fields and optional hidden as a boolean. Example input:

```json
{"step":"assembly.step","title":"Drive assembly","drawing":"GA-001","revision":"A","hidden":true}
```

Inspect arrangement.pdf at print size. The A3 third-angle sheet projects top (+Z), front (−Y) and right (+X) views plus a separate isometric. Only the orthographic views share the indicated scale. Verify the envelope against independent CAD bounds. Inspect overlapping lines, line styles, orientation, readability and title block. Use separate detail and section sheets for manufacturing features. Include hole charts, datums, tolerances, interfaces, finish, material, controlled notes and inspection features. Do not infer missing dimensions from the general arrangement.

For failed geometry, isolate the first invalid operation. Check face selection, slivers, self-intersection and shared boundaries. Extend cutters beyond intended through faces only. Revisit fillet feasibility and stress concentration before changing a functional radius. Log fit or thread exceptions by pair and expected engagement. Recheck all affected configurations and the neutral file after each change.

See [Machine studies](machine-studies.md) for integrated cases and [Evidence identity](evidence-identity.md) for revision-controlled project results.
