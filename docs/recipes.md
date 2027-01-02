# Worked examples

Run from the repository root after [installation](installation.md). Keep separate output paths for each attempt. These exercises test methods with illustrative inputs. Replace assumptions and criteria for project work.

## Plan a cartridge replacement

A service tool needs space above a cartridge. Can the front stop stay on? Compare two ways out, then remove access to the preferred direction. Use the engineering profile and the [six-solid bay](../assets/cases/service_bay.py). Its illustrative dimensions isolate access from support and fastening design.

```bash
python assets/cases/service_bay.py runs/bay
python scripts/step_assembly.py runs/bay/job.json runs/bay/inspection
```

Keep the printed manifest digest. Open `runs/bay/inspection/report.html` and confirm the bed, both rails, the cartridge P004, the front stop P005 and the cover P006. Inspect the three static seats. The following command creates two source-pinned jobs using the occurrence names in this fixture.

```bash
python assets/cases/service_bay.py runs/bay --plan
python scripts/step_assembly.py runs/bay/service.json runs/bay/access
```

Open `runs/bay/access/report.html`. In **Routes** inspect R001. Pulling forward would require removal of the front stop. The tool also needs the cover off. Switch to **Disassembly**. The selected route lifts the cover, brings in the tool, withdraws it and lifts the cartridge 32 mm. The front stop stays fitted. **Installation** reverses the actions. Drag the slider to inspect each motion.

**Check the numbers.** The cartridge bottom starts 2 mm above the bed. It must pass the 32 mm rail tops by the 1 mm running clearance plus 1 mm extra travel. The final bottom is 34 mm and the lift is 32 mm. The lowest running bound is 2 mm, leaving 1 mm above the requested clearance before the numerical guard. The tool starts seated on the cartridge, so its opening segment against that surface is reported separately.

```bash
python scripts/step_assembly.py runs/bay/blocked.json runs/bay/hold
```

Expect exit 3 and `NO_SEQUENCE`. The only cover route now goes toward the right rail P003. Check R004 in **Routes**. No installation file should exist. Keep both blocked and successful evidence. Substitute each run's own recorded manifest digest below.

```bash
python scripts/step_assembly.py runs/bay/job.json runs/bay/inspection --verify INSPECTION_DIGEST
python scripts/step_assembly.py runs/bay/service.json runs/bay/access --verify ACCESS_DIGEST
python scripts/step_assembly.py runs/bay/blocked.json runs/bay/hold --verify HOLD_DIGEST
```

The last verification preserves exit 3 with `verified` true. See [service planning](../references/service-plan.md) for paths, conditions and model limits.

## Inspect an installed assembly

Two nominally identical pins locate a plate. Both enter their bores in the CAD model. Does the same clearance allowance work for both installed positions? This synthetic [four-part fixture](../assets/cases/locator_assembly.py) uses two locating pins, one guide bush and one plate. Use the engineering profile and start with an empty project output path.

```bash
python assets/cases/locator_assembly.py runs/offset
python scripts/step_assembly.py runs/offset/job.json runs/offset/inspection
```

Keep the printed manifest digest independently. Open `runs/offset/inspection/report.html`. Check the left and right pin IDs under **Parts**. Isolate each fit and shoulder. Use **Explode** to inspect the assembly layout. Confirm four occurrences, six pairs, three cylindrical fits and three planar seats. The four rounded exterior corners stay open for interpretation. Each pin shoulder projects an annulus of area π × (9² − 6²) mm² over the plate.

Only after reviewing the two Ø12 mm holes, bind their pin interfaces. In this fixture the right pin is 0.015 mm off the bore axis. The synthetic limits allow ±0.008 mm on each diameter and 0.005 mm of additional radial shift. All distances below use mm.

```bash
python scripts/step_assembly.py runs/offset/job.json runs/offset/inspection --verify DIGEST
python - <<'PY'
from pathlib import Path
import json
folder = Path('runs/offset')
record = json.loads((folder / 'inspection/result.json').read_text(encoding='utf-8'))
pins = [m for m in record['interfaces'] if m['kind'] == 'fit' and m['bore_mm'] == 12]
assert len(pins) == 2 and all(m['shaft_mm'] == 11.94 for m in pins)
checks = [dict(interface=m['id'], basis='Illustrative pin drawing A',
               clearance_mm=[0.03, 0.10], max_offset_mm=0.03, min_overlap_mm=13.9,
               variation=dict(shaft_pm_mm=0.008, bore_pm_mm=0.008, radial_shift_mm=0.005,
                              axial_shift_mm=0.05, min_radial_gap_mm=0.01))
          for m in pins]
job = dict(step='fixture.step', step_sha256=record['step_sha256'],
           register_sha256=record['register_sha256'], checks=checks)
(folder / 'limits.json').write_text(json.dumps(job), encoding='utf-8')
PY
python scripts/step_assembly.py runs/offset/limits.json runs/offset/bounded
```

Expect exit 3 and `LIMIT_MISMATCH`. Retain the new manifest digest. Repeat the final command with `--verify` and that digest. A successful replay still returns exit 3. Check `checks.csv` for both pins.

| Position | Nominal radial gap | Worst radial gap | Margin above 0.010 mm |
| --- | --- | --- | --- |
| Left | 0.030 mm | 0.017 mm | +0.007 mm |
| Right | 0.015 mm | 0.002 mm | −0.008 mm |

For the right pin, (12 − 11.94 − 0.008 − 0.008) / 2 − 0.015 − 0.005 = 0.002 mm. The remaining four interfaces have no supplied limits.

For a separate centered variant, run `python assets/cases/locator_assembly.py runs/centered --centered`. Repeat the inspection and comparison blocks using `runs/centered` throughout, starting from the inspection command and retaining new digests. Both worst gaps become 0.017 mm. The status stays `REVIEW_REQUIRED`. Before changing a real design, resolve the [remaining checks](../references/step-assembly.md) against actual locating datums, process evidence and drawing limits.

## Inspect a STEP part

Start with an exported part and a proposed drawing. This exercise checks the mounting pad in the [production study](../assets/cases/design-routing.json). It uses the engineering environment. Use a fresh `runs/pad` folder. The first block creates a 34 × 18 × 9 mm pad with two 5 mm through holes and then reopens the STEP file.

```bash
python scripts/machine.py doctor --profile engineering
python - <<'PY'
from pathlib import Path
import cadquery as cq
root = Path('runs/pad')
root.mkdir(parents=True)
pad = (cq.Workplane('XY').box(34, 18, 9).faces('>Z').workplane()
       .pushPoints([(-9, 0), (9, 0)]).hole(5))
pad.val().exportStep(str(root / 'part.step'))
(root / 'job.json').write_text('{"step":"part.step"}', encoding='utf-8')
PY
python scripts/step_features.py runs/pad/job.json runs/pad/inspection
```

Retain the printed manifest digest separately. Open `runs/pad/inspection/report.html`, select each hole, then choose **Planes** and check the top face. The openings remove 2 × π × 2.5² mm² from an area of 612 mm². Multiply the remaining area by 9 mm to check volume. Both holes should belong to the same drill group. In this exercise the STEP file represents the pad before tapping.

The next block reads the register and selects the single drill group, leaving the other stages open. It prepares both the original drawing and a deliberately wrong three-hole revision. Run this after checking the first report.

```bash
python scripts/step_features.py runs/pad/job.json runs/pad/inspection --verify DIGEST
python - <<'PY'
from pathlib import Path
import hashlib, json
base = Path('runs/pad')
report = json.loads((base / 'inspection/result.json').read_text(encoding='utf-8'))
group, = [r for r in report['route_candidates'] if r['kind'] == 'drill']
assert group['spec'] == {'diameter_mm': 5, 'holes': 2, 'thickness_mm': 9}
original = Path('assets/cases/design-routing.json').read_bytes()
for name in ('drawing', 'challenge'):
    study = base / (name + '.json')
    if name == 'drawing':
        study.write_bytes(original)
    else:
        draft = json.loads(original)
        stages = draft['screen']['analyses'][0]['case']['stages']
        next(s for s in stages if s['id'] == 'Pilots')['spec']['holes'] = 3
        study.write_text(json.dumps(draft), encoding='utf-8')
    job = dict(step='part.step', step_sha256=report['step_sha256'],
               register_sha256=report['register_sha256'], file=study.name,
               file_sha256=hashlib.sha256(study.read_bytes()).hexdigest(),
               analysis='estimate', bindings={'Pilots': group['id']})
    (base / (name + '-job.json')).write_text(json.dumps(job), encoding='utf-8')
PY
python scripts/step_features.py runs/pad/drawing-job.json runs/pad/matched
python scripts/step_features.py runs/pad/challenge-job.json runs/pad/disputed
```

The matching case returns `REVIEW_REQUIRED`. The challenge returns exit 3 and `DIMENSION_MISMATCH`. Inspect `comparison.csv` for two holes on the part versus three on the proposed drawing. Verify each run by repeating its command with `--verify` and its own saved manifest digest. The mismatch remains on replay. The journal, face and tapping stages are unbound in both comparisons. Read the [inspection limits](../references/step-features.md) before applying this to a project.

## Choose a production route

A journal needs a finished diameter of 30 mm. Its mounting pad also needs a milled face and two tapped holes. A different exercise needs a formed angle welded to a backing plate. Compare complete routes at the required quantity. The [machining case](../assets/cases/design-routing.json) and [fabrication case](../assets/cases/design-fabrication.json) use synthetic dimensions, rates, error bounds and yields. Both run in the core profile.

```bash
python scripts/machine.py preflight assets/cases/design-routing.json
python scripts/machine.py run assets/cases/design-routing.json runs/machining --details
python scripts/machine.py verify assets/cases/design-routing.json runs/machining --sha256 DIGEST --details
```

Inspect preflight holds before running. Keep each manifest digest separately and replace `DIGEST` with the recorded value. Repeat with `design-fabrication.json` in a fresh output folder. Open `report.html` or read `routes.csv`. Follow the limits column to the actual failure. Trial IDs restart in each study.

**Why the price changes.** In a copy of each case change only `screen.analyses[0].case.good_units`. Replan and run in a different folder for each quantity. Inspect the corresponding setup charges and the expected starts for the first operation.

| Study | Good units | Selected trial and choices | INR per good unit | Seconds per good unit |
| --- | ---: | --- | ---: | ---: |
| Machining | 30 | No route meets all requirements | — | — |
| Machining | 120 | D0008 · FinishTurn, Wide, Controlled, SyncTap | 136.11 | 81.90 |
| Machining | 200 | D0012 · PlungeGrind, Wide, Controlled, SyncTap | 134.40 | 79.06 |
| Fabrication | 60 | D0005 · JobShop, Manual | 117.56 | 92.51 |
| Fabrication | 120 | D0006 · JobShop, Fixture | 114.59 | 81.22 |
| Fabrication | 300 | D0009 · AutoCell, Fixture | 110.69 | 66.12 |

**Check the machining decision.** At 120 units, D0004 costs less than D0008 but misses the diameter and surface requirements. The standard drill passes its own drawing limit and still misses the tapping requirement. Its 5.000 mm nominal diameter has 0.060 mm of process error plus 0.002 mm gauge allowance. The resulting 4.938–5.062 mm interval exceeds the 4.960–5.040 mm tap window. The controlled drill brings the interval to 4.978–5.022 mm. Confirm both ends in `routing_limits.csv`.

**Check the fabrication decision.** At 60 units, D0001 quotes INR 103.31 but needs 18.9 kN from a 16 kN press. Its weld also falls below the heat input floor. For D0005 the synthetic 21 V, 140 A, 80% efficiency and 240 mm/min give 0.588 kJ/mm. Its two 70 mm seams take 35 seconds of arc time. A 97.4% welding yield and 98% forming yield require about 62.86 prepaid kits for 60 good units. Compare `routing_process.csv` and `routing_operations.csv`.

**Check a failed search.** The machining batch of 30 returns exit 3. Check the 110-second requirement in `routes.csv`. The time includes setup and stage losses. A shorter nominal cycle alone cannot make the batch feasible. See the [calculation guide](../references/routing.md) for assumptions, exclusions and physical review.

## Compare machining cost and accuracy

Can a cheaper blank make the part more expensive? Try a case where the holder needs extra reach to clear a raised edge. Extra reach increases bar deflection. Changing the stock changes the load on the same bar.

The [receiver study](../assets/cases/design-boring.json) applies a single finish cut to each of two holes. It compares two materials, two nominal diameters, two bar projections and three feeds. All [stock data](../assets/cases/boring-stock.json), tooling, rates, limits and yields are synthetic. The price covers the receiver blank and the listed operation. It excludes initial machining and the mating pins.

Use the engineering profile. Inspect preflight before running and keep the returned manifest digest separately. Replace `DIGEST` below with that value.

```bash
python scripts/machine.py preflight assets/cases/design-boring.json
python scripts/machine.py run assets/cases/design-boring.json runs/receiver --details
python scripts/machine.py verify assets/cases/design-boring.json runs/receiver --sha256 DIGEST --details
```

Open `runs/receiver/report.html`. Twelve options pass the numerical screen. Seven of those fail CAD checks before the eighth, D0021, qualifies. Four later options remain screened only. Compare these trials at a common 10.08 mm bore and 0.055 mm/rev feed.

| Trial | Material | Projection | Predicted motion | Diameter reserve | INR per good receiver | Decision |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| D0016 | Carbon steel | 16 mm | 2.28 µm | +1.45 µm | 29.47 | Holder hits the raised edge |
| D0022 | Carbon steel | 21 mm | 4.48 µm | −2.95 µm | 29.47 | Diameter budget exceeded in the screen |
| D0021 | Light alloy | 21 mm | 2.12 µm | +1.76 µm | 33.60 | First option to meet every modeled limit |

**Check the cut.** Open `search/D0021/validation/installed/asDrawn/boring_passes.csv` under the run directory. The highest target diameter is 10.092 mm and the smallest incoming diameter is 9.45 mm. The maximum radial cut is half their difference, 0.321 mm. Multiply by 0.055 mm/rev and 900 N/mm² to get 15.8895 N tangential force. Deduct 1 µm of measurement uncertainty, 3 µm of residual error and twice 2.121 µm of motion from a 10 µm half band. Only 1.758 µm remains. Keep this margin separate from the assembled pin clearance.

**Check the price.** Two 15 mm travels at 176 mm/min take 10.23 seconds. Handling, indexing and expected edge changes bring the cycle to 23.57 seconds per start. For 200 good receivers at 98% yield, `boring_costs.csv` shows INR 5,124.49 in stock, 92.76 in edges and 1,502.46 in machine time including setup. The alternatives labeled `plan`, `assembly` and `parts` each estimate the same batch.

**Challenge the result.** Restrict `choices[0].allow` to `["Carbon"]` in a copy beside its catalogue. Preserve every other limit and run into a new folder. Expect exit 3 and no selection. Inspect the failed cutting limits and the holder sweep before proposing a different setup. Use the [calculation and input guide](../references/boring.md) for multiple passes, evidence requirements and limits. No physical capability data is included.

## Check a production fit

Two pins locate a guide. Both bores are larger than the pins. Will they still slide together when the pins get hot and the guide gets cold? Can the boring bar reach the far face without running the holder into the raised edge?

![Section of the same guide with two tool lengths. A 16 mm projection brings the holder into the raised edge. With 21 mm the holder has a 2.90 mm gap.](media/boring.svg)

Use the engineering profile with the [machining case](../assets/cases/design-machining.json). Open the [input guide](../references/production-fits.md) before adapting the example. Keep the returned manifest digest independently and substitute it for `DIGEST`.

```bash
python scripts/machine.py preflight assets/cases/design-machining.json
python scripts/machine.py run assets/cases/design-machining.json runs/guide --details
python scripts/machine.py verify assets/cases/design-machining.json runs/guide --sha256 DIGEST --details
```

Read `runs/guide/report.html`. Compare trials D0004 to D0006. The search ranks eight combinations by bore, then tool projection. It stops at the first acceptable option. The final two reach only the initial screen.

| Trial | Basic bore | Tool projection | Worst radial gap | What decides it |
| --- | ---: | ---: | ---: | --- |
| D0004 | 10.06 mm | 21 mm | 2.984 µm | Below the 8 µm minimum |
| D0005 | 10.08 mm | 16 mm | 12.980 µm | The holder touches the raised edge at the left bore |
| D0006 | 10.08 mm | 21 mm | 12.980 µm | Both locations meet the modeled checks |

**Check the controlling corner by hand.** Under `search/D0006/assembly` open `fit_corners.csv`. For either pin, corner 16 combines the 10.006 mm pin at +50 K with the 10.092 mm bore at −20 K. The pin grows to 10.0120036 mm and the bore contracts to 10.0879632 mm. Half the difference is 37.9798 µm. Subtract 4 µm of measured offset, 2 µm of datum shift, 3 µm of pin position, 14 µm of bore position and 2 µm of combined form. This leaves **12.9798 µm** and a **4.9798 µm reserve**. The widest bore can govern because its position zone gains 20 µm of diametral bonus under MMC.

**Check the shop setup.** In `bore_access.csv` the 21 mm projection leaves 7.90 mm above the work face after allowing for 12 mm of bore, 1 mm of overtravel and 0.10 mm of axial setup error. The fence rises 5 mm, leaving 2.90 mm. Deduct 0.20 mm required clearance and 0.04 mm setup allowance for 2.66 mm of holder reserve. In a separate copy try the opposite cut direction `[0,0,1]` for both bores. Recheck the fixture and clamping before considering that alternative.

**Keep inspection open.** The example supplies synthetic limits and no physical readings. See `fit_limits.csv` for the allowable indicated size, position and Ra. The review holds for paired inspection data. Actual work also needs approved drawings, qualified process data, thermal and load evidence, machine access and a physical trial.

## Check a removable hub

The wheel can turn freely but a bearing on the neighboring shaft can still block its removal. This [eight-option search](../assets/cases/design-coupling.json) uses a removable key on the input shaft and eight parallel-sided ribs on the output shaft. The [interface guide](../references/couplings.md) describes the input contract and modeling limits.

![Cross-section of the exported key, splines, shafts and gears. The wheel can leave toward positive Z after removing the bearing and retaining ring.](media/coupling.svg)

Use the engineering profile. Review the input, preserve the returned manifest digest independently and substitute it for `DIGEST`.

```bash
python scripts/machine.py preflight assets/cases/design-coupling.json
python scripts/machine.py run assets/cases/design-coupling.json runs/seats --details
python scripts/machine.py verify assets/cases/design-coupling.json runs/seats --sha256 DIGEST --details
```

Open `runs/seats/report.html` and the 3D viewer. Inspect `search/D0006/assembly`. Both STEP representations should give the same service decision.

| Observation | Result to reproduce |
| --- | --- |
| Search | One configuration passes screening. It uses 20 mm pilots, a 72 mm support span and 16 mm faces. The governing model check is input shaft fatigue at about 97.37% of its limit. |
| Assembly | 13 solids. Two gears, two shafts, four bearing envelopes, four split rings and one key. The spline is integral with the shaft. |
| Load transfer | The 14.5 mm key loses 5 mm of straight engagement to the two rounded ends. At 12.1 N·m factored torque, 12,100 N·mm divided by 7.5 mm gives 1,613 N per key. Dividing by 9.5 × 2 mm² gives 84.91 MPa of contact pressure. |
| Free fit | The 6 to 12 µm reference interval becomes 2.4 to 19.2 µm across the specified independent temperature changes. Installed nominal diameters coincide in CAD. |
| Maintenance | `Driven` clears toward +Z after `DrivenFar` and `DrivenLockRight` come off. The opposite route collides with `DriverNear`. This assumes the input train stays in place. |

**Reproduce the failure.** In a new file change only the outside diameter of `DriverFarPart` from 34 to 40 mm. Keep the other illustrative data fixed to isolate geometry. Rerun in a fresh folder. Inspect the rejected wheel routes in `service_routes.csv`. Both directions now intersect the neighboring bearings and no candidate qualifies. For an actual change, update the bearing ratings, mass, housing, removal process and evidence together.

This exercise uses synthetic dimensions and limits. Audit the key end clearance, groove rating, ring tool and bearing pull before committing to hardware. A passing geometry check leaves the independent reference and physical qualification open.

## Follow a drive from torque to bearing loads

A gear can meet the tooth stress limit and still slip on its shaft. This [worked drive](../assets/cases/design-drivetrain.json) compares 32 combinations of shaft diameter, support spacing, face width and press-fit tolerance. It ranks feasible alternatives by estimated cost, mass and then span. See the [coupled drive model](../references/drivetrain.md) for geometry, force signs, duty weighting and limitations.

![A 643.8 N tooth force splits into 386.3 N and 257.5 N reactions. At 13 N·m the output connection uses 108.6 percent of capacity on a 12 mm face and 80.5 percent on a 16 mm face.](media/drive-loads.svg)

Use the engineering profile. Review the plan and keep the returned manifest digest independently. Replace `DIGEST` with that value.

```bash
python scripts/machine.py preflight assets/cases/design-drivetrain.json
python scripts/machine.py run assets/cases/design-drivetrain.json runs/drive-system --details
python scripts/machine.py verify assets/cases/design-drivetrain.json runs/drive-system --sha256 DIGEST --details
```

The cycle contains low-speed starting, running, overload and reverse blocks. The input pinion has 20 teeth and drives a 30-tooth wheel. The bearing centres are 120 or 160 mm apart. The gear force is applied 40% of the way along that span.

**Check a force by hand.** At 11 N·m, the 1.1 service multiplier gives 12.1 N·m at the driving port. Divide 12,100 N·mm by the base radius of 20 cos(20°) mm. The 643.8 N normal force gives 60% at the nearer bearing and 40% at the farther one. Check those values in `drive_reactions.csv`, then compare the signs in reverse. Check the 18.15 N·m output port torque at overload.

**Inspect the selected assembly.** Six candidates reach ranking. D0018 has 18 mm shafts, 120 mm bearing span, 12 mm faces and 0.010 to 0.015 mm effective diametral interference. Hub stress on the input shaft uses 96.28% of its limit. Under nominal-centre overload, bending increases centre distance from 50 to 50.01385 mm. Across the study the maximum calculated backlash is 0.16896 mm.

Open `runs/drive-system/search/D0018/assembly/viewer.html` and compare `mates.csv` and `part_mates.csv` for all six fits and the tooth roll. Compare the nine drive tables in `screen/normal/sizing` and `validation/normal/installed` under the same candidate. The installed analysis binds the physical interfaces to the selected profiles. The bearing rings represent outside dimensions and mass only.

### Change one condition at a time

Copy the case, keep the input ratings unchanged and use fresh output folders. In `screen.analyses[0].case.duty` edit only the block named `Overload` for the first two variants.

| Change from the original | Candidates reaching ranking | Result |
| --- | ---: | --- |
| 13 N·m overload | 3 of 32 | D0020 keeps the same diameter and span, with a 16 mm face |
| 18 N·m overload | 0 of 32 | No feasible option |
| Keep 11 N·m, set `parameters.upperFit` to `["mm",0.021]` | 0 of 16 | The broader press-fit range overstresses the input hub |

At 13 N·m, D0018 still meets the tooth checks. Its output fit needs 3,577 N of friction and has about 3,294 N available under the model. A 16 mm face increases the fitted area. The selected D0020 uses 80.5% of available friction at the output, with 0.00831 mm alignment demand against the illustrative 0.016 mm limit.

Exit 3 for either infeasible search is expected. Preserve the digest and verify the rejection record. Do not export a previously selected assembly as the solution to an infeasible case. Catalogue ratings, friction, effective interference, costs and operating data here are synthetic. Confirm them independently before drawing release.

## Choose a spur pair

Can a compact drive carry 50% more torque while keeping its output speed? The [gear study](../assets/cases/design-gear.json) compares 50 combinations of tooth counts and face width. It minimizes ratio error first, centre distance second and width third. The [model guide](../references/spur.md) explains the inputs and verification limits.

![Two selected nominal spur pairs at the same scale, with tooth counts, centre distances and predicted contact pressure](media/gear-pairs.svg)

Use the engineering profile. Keep each manifest digest separately and substitute it for `DIGEST` when verifying the corresponding run.

```bash
python scripts/machine.py preflight assets/cases/design-gear.json
python scripts/machine.py run assets/cases/design-gear.json runs/gears --details
python scripts/machine.py verify assets/cases/design-gear.json runs/gears --sha256 DIGEST --details
```

At 8 N·m and 1,500 rpm, 41 combinations fail screening. Of the nine that reach ranking, the leading pair passes the assembly and mounted checks. The 18-tooth driver turns the 27-tooth wheel at 1,000 rpm in the opposite direction.

| Candidate | Face width | Centre distance | Peak pressure at 8 N·m | Decision |
| --- | ---: | ---: | ---: | --- |
| D0001 | 12 mm | 45 mm | 1,302 MPa | Exceeds the example limit of 1,200 MPa |
| D0002 | 16 mm | 45 mm | 1,128 MPa | Selected |

Open `runs/gears/search/D0002/assembly/viewer.html`. Both gears and the two journals have individual STEP files. The journal fits check alignment and diametral clearance. Retention, bearings and torque connections need separate design.

Compare two measurements that are easy to confuse.

- **Total backlash** ranges from 0.08179 to 0.15832 mm with centre distance varying by ±0.025 mm and each tooth thickness by ±0.01 mm. The minimum contact ratio is 1.567.
- **One-sided normal gap** at the nominal, centred position is approximately 0.05638 mm. This is half the nominal circumferential play multiplied by the cosine of 20 degrees. Compare the 16 readings for each STEP representation in `assembly/output.json` with the `Mesh` row of `mates.csv` and `part_mates.csv`.

Copy the JSON to a new file and change only `loads.running.drive` to `[12,"Nm"]`. Preflight, run and verify in a fresh folder. D0002 now reaches 1,381 MPa. The new leader D0026 uses 20 and 30 teeth at 50 mm centres with the same 16 mm face. It predicts 1,093 MPa. **The second pair needs 5 mm more housing space between shafts.** If the existing centres are fixed, restrict the study to those centres and check feasibility again.

Inspect `details.gears` for both passes. The governing site here is approach at the tight centre limit. The material ratings and duty are illustrative. Obtain real tooth factors, profile tolerances, lubrication data and independent load and durability evidence before release.

## Size a keyed shaft

How much does a small load change matter when a shaft already passes its static strength check? This [study](../assets/cases/design-rotor.json) compares five body diameters on the same 20 mm bearing seats. It minimizes circular stock area. See the [shaft model](../references/rotor.md) for assumptions, equations and input fields.

![Shaft profile and the change in keyway fatigue utilization under an increased side force](media/shaft-duty.svg)

Use the engineering profile. Replace `DIGEST` with the manifest SHA-256 from the run.

```bash
python scripts/machine.py preflight assets/cases/design-rotor.json
python scripts/machine.py run assets/cases/design-rotor.json runs/shaft --details
python scripts/machine.py verify assets/cases/design-rotor.json runs/shaft --sha256 DIGEST --details
```

The input transmits 45 N·m at 6,000 rpm. The keyed hub carries 1,200 N in X and −450 N in Y. A further −320 N in Y acts beyond the right bearing. Keep these loads simultaneous. The required first bending speed is 7,800 rpm. Maximum radial travel is 0.26 mm.

| Body | Fatigue utilization | Peak travel | First bending speed | Result |
| --- | ---: | ---: | ---: | --- |
| 24 mm | 155.66% | 0.498 mm | 7,144 rpm | Fails fatigue, travel and speed separation |
| 26 mm | 122.43% | 0.341 mm | 8,539 rpm | Fails fatigue and travel |
| 28 mm | 98.02% | 0.242 mm | 10,010 rpm | First passing section, `D0003` |

The 30 and 32 mm alternatives passed the stock screen. The nominal search stops at the first passing section, so neither larger shaft was validated in this run.

Follow `details.rotors` to the governing section. At Z = 200 mm, the left side of the hub transfer carries 45,000 N·mm of torque. The right side carries zero. Both see the same bending moment of about 104,243 N·mm. The left side sets the fatigue limit. For an independent check, the reaction components at the right bearing are −600 N and +572.15 N. Their resultant of 829.07 N gives about 6,488 h of basic rating life under the example assumptions.

Open `runs/shaft/report.html` and `search/D0003/assembly/viewer.html` inside the run. Compare `rotor_sections.csv` and `rotor_spans.csv` under `search/D0003/validation/running/rotation/`. Confirm which width and depth the slot actually removes in `assembly/parts/Shaft.step`.

**Try a second duty.** Copy the case and change only `loads.running.side` to `[1260,"N"]`. Use a new output directory and receipt. The 28 mm option still meets travel at 0.253 mm but reaches 101.95% fatigue utilization. The first passing body is then 30 mm, at 82.89%. Use project-specific material, bearing and notch data before relying on a sizing decision.

## Check a member through its full duty

A part can survive a single push and still wear out under repeated changes of direction. Which of five stock sections meets both requirements? The [study](../assets/cases/design-member.json) holds span and width fixed and minimizes volume. Its 50,000 repeats represent a finite, illustrative sequence. Read the [model and assumptions](../references/member.md) and use the engineering profile with CalculiX.

```bash
python scripts/machine.py preflight assets/cases/design-member.json
python scripts/machine.py run assets/cases/design-member.json runs/member --details
python scripts/machine.py verify assets/cases/design-member.json runs/member --sha256 DIGEST --details
```

Replace `DIGEST` with the saved manifest SHA-256 from the run. Open `report.html` in the output directory. Follow `candidates.csv` to the analysis under `search/ID/validation/duty/dutyCheck/`.

| Depth | Peak calculated damage | What decided the outcome |
| --- | ---: | --- |
| 9 mm | Blocked | Factored buckling, rotation, elastic stress and yield checks failed. |
| 10 mm | 2.753 | Yield margin and fatigue both failed. |
| 11 mm | 0.939 | Fatigue exceeded the specified 0.32 limit. |
| 12 mm | 0.409 | Static checks passed. Damage still exceeded the limit. |
| 13 mm | 0.183 | First passing section on this grid, `D0005`. |

Trace `YmZp` in `corner_damage.csv` and `member_cycles.csv`. Its nominal stress ranges from −66.98 to +58.43 MPa. Two other corners each have one residual half cycle below the first curve point. The example charges those cycles at 5 MPa. A project needs evidence for that assumption.

At the selected depth the analytical model predicts 4.389 mm of lateral travel and 4,517 N of elastic buckling load. The 24-element CalculiX results differed by about 0.66% in the signed displacement vector and 0.37% in buckling load. The changes from 12 to 24 elements were 0.78% and 0.49%, respectively. Read both rows in `member_fea.csv`. Agreement there does not verify fatigue life or a local notch stress.

**Try a stricter comparison.** In a separate exercise copy set `fea.max_change_ratio` to 0.001 and run in a new directory. Inspect `model-checks.csv` for unresolved comparisons. Investigate restraint, element type and further refinement before using that result. Keep the original comparison for reference.

## Choose a fastener for a reversing load

Four kits fit the hole pattern. Will any keep the plates clamped through a repeated 1,500 N pull and a 1,000 N push? Use the engineering profile with the [study](../assets/cases/design-fastener.json) and [synthetic catalogue](../assets/cases/fastener-kits.json). Review the plan and keep the manifest digest from the run.

```bash
python scripts/machine.py preflight assets/cases/design-fastener.json
python scripts/machine.py run assets/cases/design-fastener.json runs/fastener --details
python scripts/machine.py verify assets/cases/design-fastener.json runs/fastener --sha256 DIGEST --details
```

Read `runs/fastener/report.html` and `candidates.csv`. The cheapest option is checked first.

| Kit | Decision | What to inspect |
| --- | --- | --- |
| LateThread | Rejected before force analysis | The start of full threads is 1.5 mm beyond the worst-case seat. |
| LowClamp | Rejected on slip | The pull requires 375 N of shear at each site. Two sites have only 326 N of friction capacity. Their fatigue results are blocked. |
| LowEndurance | Rejected on fatigue | The 2,345 N lower bound exceeds the 985 N upper bound. Adjusting the preload alone cannot close that gap. |
| Wide | Selected within the model | The 3,000–4,200 N installed band lies strictly inside 2,345–7,410 N. The nearest limit is 655 N away. |

Check the selected bolt independently. The 24 mm offset gives a 36,000 N·mm moment on pull. With two bolts on each side separated by 50 mm, the site normal magnitude is 360 N. On return the same bolt sees 240 N in the opposite direction. At the opening side, 200 N loss and a load fraction of 0.25 leave `3000 − 200 − 0.75 × 360 = 2530 N` of clamp. Friction at 0.20 supplies 506 N against 375 N of shear. The maximum axial increment is 90 N. Five usable millimetres of thread at the illustrative 1,500 N/mm limit give `7500 − 90 = 7410 N`.

Try changing `friction_min` to 0.14 in a new copy with the catalogue alongside it. Replan in a fresh directory. Check why even the fourth kit fails now. Review the [method and limits](../references/preloaded-joints.md) before adapting the inputs. These values do not specify a real fastener or tightening process.

## Fit the tool and carry the load

Can you tighten all the bolts after installing the surrounding hardware? The [mounting study](../assets/cases/design-mount.json) compares two spacings and two [illustrative kits](../assets/cases/mount-kits.json). Use the engineering profile. Inspect the plan before running and retain the returned manifest digest for verification.

```bash
python scripts/machine.py preflight assets/cases/design-mount.json
python scripts/machine.py run assets/cases/design-mount.json runs/mount --details
python scripts/machine.py verify assets/cases/design-mount.json runs/mount --sha256 DIGEST --details
```

Open `runs/mount/report.html`. Follow a bolt ID from the parts list to the tool clearance and the two sets of site forces.

| Candidate | Spacing in X | Kit | What happened |
| --- | --- | --- | --- |
| D0001 and D0002 | 30 mm | Both | The installed solids clear. The fixed crossbar blocks the socket from above. Load validation is skipped. |
| D0003 | 50 mm | Light | The socket fits. Demand reaches 1.45 times the illustrative combined limit. |
| D0004 | 50 mm | Heavy | The largest demand ratio is about 0.756. The selected assembly has 11 solids. |

Check the result by hand. From the 25 mm bolt coordinate subtract 6 mm of crossbar half width and 10.6 mm of inflated socket radius. That leaves **8.4 mm**. Under the 1,000 N pull, direct shear is 250 N per site. The 20 mm lever arm gives a 20,000 N·mm moment. With two sites on each side, each takes 200 N of signed normal demand in magnitude. The heavier kit gives `250/450 + 200/1000`.

In a copy, move the crossbar under the base by setting the `Stop` occurrence’s `at_mm` to `[-6, -40, -50]`. Replan and use a fresh folder. Identify which side now blocks access. See the [joint assumptions and limits](../references/functional-design.md#generate-a-through-bolted-interface) before adapting this study.

## Catch a transcription error

The [brief](../assets/briefs/sled.txt) specifies two spring rates in N/mm and release speed in mm/s. The solver works in N/m and m/s. Can a reviewer see exactly which numbers reached the calculation?

```bash
python scripts/workbench.py --workspace PROJECT seed sled sled
python scripts/workbench.py --workspace PROJECT plan sled
python scripts/workbench.py --workspace PROJECT solve sled INPUT_SHA256
python scripts/workbench.py --workspace PROJECT verify sled RUN_ID RECORD_SHA256
```

Use an existing external directory for `PROJECT`. Substitute the reviewed digest and the two identifiers from the solve. Open the resulting review record. Eight mapped numbers include both spring rates, the duration and the requested chart resolution. The 18 N/mm option reaches 4.743416 mm, above the 4.4 mm limit. The 32 N/mm option reaches 3.557562 mm. Conservation of energy provides the independent check for the selected spring.

Try changing `samples` in the working case from 11 to 31 and run `plan sled` again. Expect `BRIEF_VALUE_MISMATCH`. Run `python scripts/workbench.py --workspace PROJECT draft sled` and inspect the proposed `case`. The working file still says 31. Review and reconcile the discrepancy, then replan. The archived run remains verifiable. See [mapping instructions](../references/workspace.md#check-a-brief-against-a-study) for additional fields and limitations.

## Catch a hidden peak

A chart can put every displayed point inside a limit while the mechanism exceeds it. Run the [free vibration exercise](../assets/cases/design-peak.json) with the core interpreter.

```bash
python scripts/machine.py preflight assets/cases/design-peak.json
python scripts/machine.py run assets/cases/design-peak.json runs/peak --details
python scripts/machine.py verify assets/cases/design-peak.json runs/peak --sha256 MANIFEST_SHA256 --details
```

Substitute the saved digest for `MANIFEST_SHA256`. In `search/D0001/screen/release/transient/peaks.csv` the largest sampled displacement is about 5.967 mm. The actual model peak is 6 mm, above the 5.98 mm limit. For this free oscillator, equate initial kinetic energy to elastic energy at the turning point. With mass 1 kg, release speed 0.6 m/s and stiffness 10,000 N/m, the peak is 0.6 × √(1/10000) m. D0002 has four times the stiffness, reaches 3 mm and qualifies.

Try 601 samples in a separate case. The chart now catches the first peak. The selected option stays the same. Then set the travel limit to exactly 6 mm. Inspect `model-checks.csv` for `NUMERICAL_LIMIT_OVERLAP` and retain the review receipt. See [simulation accuracy](../references/analysis.md#simulation-accuracy) for the scope of the estimate.

## When two small changes coincide

A 2 W/K cooler keeps the example motor within its 76 °C ceiling at the original duties. Would a warmer room or a slight reduction in heat rejection change the choice? The [combined study](../assets/cases/design-robust.json) checks both, individually and together, across five options.

```bash
python scripts/machine.py preflight assets/cases/design-robust.json
python scripts/machine.py run assets/cases/design-robust.json runs/combined --details
python scripts/machine.py verify assets/cases/design-robust.json runs/combined --sha256 MANIFEST_SHA256 --details
```

Replace `MANIFEST_SHA256` with the saved digest. Read the hot-duty rows for D0003 in `conditions.csv` and `search/D0003/screen/checks.csv`.

| Hot duty at 2 W/K nominal | Predicted peak | Reserve |
| --- | ---: | ---: |
| Original conditions | 75.09 °C | +0.91 K |
| Room warms by 0.6 K | 75.69 °C | +0.31 K |
| Delivered conductance falls 2% | 75.67 °C | +0.33 K |
| Both changes together | 76.27 °C | −0.27 K |

The first screening choice moves from D0003 to D0004. At 3 W/K nominal the combined hot duty predicts 66.37 °C, leaving 9.63 K. In `robustness.csv` check `combined_only` and the governing load. In `sensitivity.csv` inspect matched spans. Run the `robust` example in the [workspace](../references/workspace.md) for an independent periodic calculation on the selected design at all eight points.

For a hand check let G be delivered conductance in W/K and C = 240 J/K. Let a = exp(−180 G/C) and b = exp(−90 G/C). The cycle repeats when the temperature after the 75 W heating phase equals its value one period later. The peak above ambient is [75(1−a) + 8a(1−b)] / [G(1−ab)]. For D0003 in the combined condition use G = 1.96 W/K and ambient 42.6 °C.

Both variations are illustrative assumptions. The [variation guide](../references/robust-design.md#combine-operating-and-manufacturing-variations) covers linked inputs, grid refinement, exclusions, changed geometry and limitations.

## Check force and pump capacity

A linear fixture must advance against 5,000 N. Each stroke covers 100 mm in one second. The supply varies from 5 to 5.2 MPa. An additional 150 N covers the assumed range of resistance. Which bore meets the force, pump input and flow limits at both pressures?

```bash
python scripts/machine.py preflight assets/cases/design-force.json
python scripts/machine.py run assets/cases/design-force.json runs/force --details
python scripts/machine.py verify assets/cases/design-force.json runs/force --sha256 MANIFEST_SHA256 --details
```

Replace `MANIFEST_SHA256` with the independently retained digest. Inspect [the input](../assets/cases/design-force.json), `solver-checks.csv` for every executed phase and `requirements.csv` for the selected load cases. To run the independent SI cross-check, seed a workspace with the [force example](../references/workspace.md) and solve against its reviewed digest.

| Bore | Advance reserve at 5 MPa | What decided the outcome |
| --- | ---: | --- |
| 32 mm | −978.76 N | Insufficient force. The built-in check rejects this even without a separate force requirement. |
| 36 mm | +89.38 N | The 150 N allowance leaves −60.62 N. |
| 40 mm | +1,283.19 N | The remaining reserve is +1,133.19 N and both pressure cases meet the capacity limits. |
| 44 mm | +2,602.65 N | Peak input reaches 0.930 kW at 5.2 MPa, above the 0.85 kW pump rating. Flow also exceeds 8 L/min. |

For a hand check of the 40 mm option, multiply pressure by the full piston area. At 5 N/mm² the extension force is 6,283.19 N. Subtract the required 5,000 N and then the additional 150 N. Check retraction separately on the annular area. High pressure governs pump input while low pressure governs force reserve.

This exercise assumes zero back pressure and seal losses, a 12 mm rod, constant chamber pressure and 85% pump efficiency. Actual duty, rod buckling, pressure peaks, load support and physical acceptance remain open. The [adapter audit](../references/decision-checks.md#adapter-audit) explains the scope.

## Challenge a requirement

Run a negative control in a temporary directory. This exercise deliberately reverses a temperature ceiling. It checks the plan without running the thermal solver or changing the original study.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

case = json.loads(Path("assets/cases/design-thermal.json").read_text(encoding="utf-8"))
with TemporaryDirectory() as work:
    source = Path(work) / "reversed.json"
    case["screen"]["requirements"][0]["op"] = ">="
    source.write_text(json.dumps(case), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "scripts/machine.py", "preflight", source],
        text=True, capture_output=True,
    )
    review = json.loads(result.stdout)
    assert result.returncode == 6 and review["status"] == "REVIEW_REQUIRED"
    assert review["coverage"]["holds"][0]["code"] == "REVERSED_DEMAND"
    print(review["coverage"]["holds"])
```

Next run the unmodified [thermal example](../README.md#quick-start). Inspect the `hotspot` rows in `requirement-probes.csv`. Raising `peak` should raise the reported temperature. To test the actual heat model, change the ambient temperature in a separate copy, rerun in a new folder and compare the same candidate under the same load. Keep the approved ceiling fixed. In this example, raising the hot ambient from 42 to 43 °C takes the 2 W/K option from 75.09 to 76.09 °C. The 76 °C ceiling rules it out and the study selects 3 W/K. Check `search/D0003/screen/checks.csv` in both runs to see why.

## Test two connected solvers

[Hydraulic cooling](../assets/cases/design-cooling.json) connects a cylinder cycle to a thermal network. The actuator supplies the average loss rate and cycle time. A balance compares heat input over one cycle with pump input energy minus available work. The example assumes all losses enter one node. Real oil temperature, leakage, cooling curves, pressure surges and transient duty require separate evidence.

```bash
python scripts/machine.py preflight assets/cases/design-cooling.json
python scripts/machine.py run assets/cases/design-cooling.json runs/cooling --details
python scripts/machine.py verify assets/cases/design-cooling.json runs/cooling --sha256 MANIFEST_SHA256 --details
```

Substitute the saved receipt in the last command. Check `model-checks.csv`. The first acceptable conductance is 4 W/K. At 5.2 MPa the modeled losses are about 220.25 J per two-second cycle. Divide 110.13 W by 4 W/K and add the 40 °C room temperature. The result is about 67.53 °C.

| Controlled change on D0003 | Calculated temperature | Expected decision |
| --- | ---: | --- |
| Raise room temperature to 46 °C | 73.53 °C | The 72 °C ceiling rejects this condition. Only the thermal analysis runs again. |
| Increase pressure to 5.3 MPa at 40 °C | 68.06 °C | The temperature rises about 0.53 K. Both analyses run again. |

The nominal loads remain unchanged. Expect ten balance rows (four candidates at two loads plus two controlled changes) and two successful challenge rows. To test the hold, copy the input, change only the `hotRoom` challenge value from 46 to 41 and use a new output folder. The expected rejection no longer occurs. Confirm `MODEL_REVIEW_REQUIRED` and no selected option. Retain that receipt too. See [response checks](../references/model-integrity.md#challenges).

## Challenge a rejection

Try this in a fresh directory under the repository root using the core or engineering interpreter. A small cooler may look inadequate when a model accidentally scales heat by the cooler size. The test below changes only the thermal input formula between the two files. The original example stays intact.

```bash
python - <<'PYTHON'
from pathlib import Path
import json
root = Path("runs/rejection")
root.mkdir(parents=True)
case = json.loads(Path("assets/cases/design-cooling.json").read_text())
case["parameters"]["conductance"] = ["W/K", 2, 3, 3.95, 4, 5]
case["constants"]["reference"] = [4, "W/K"]
case["screen"]["requirements"][0]["limit"] = 68
for load in case["loads"].values():
    load["ambient"] = [load["ambient"][0] + 273.15, "K"]
checks = case["integrity"]
del checks["challenges"]
checks["references"] = [{
    "id": "steady", "requirement": "hotspot",
    "expr": "ambient + (energy-useful)/(period*conductance)",
    "tolerance": 1e-6, "basis": "Steady periodic temperature under constant heat. Numerical allowance only."
}]
(root / "clean.json").write_text(json.dumps(case))
thermal = case["screen"]["analyses"][1]["case"]
thermal["phases"][0]["heat_W"][0]["calc"] = "loss * reference / conductance"
(root / "fault.json").write_text(json.dumps(case))
PYTHON
python scripts/machine.py run runs/rejection/clean.json runs/rejection/a --details
python scripts/machine.py run runs/rejection/fault.json runs/rejection/b --details
```

The first run chooses D0003 at 3.95 W/K. The second should exit 6 with `MODEL_REVIEW_REQUIRED`. D0004 at 4 W/K happens to satisfy both formulas because the extra factor is exactly one. Open `b/model-checks.csv` and filter to D0003, hot, steady. The faulty calculation gives 68.23 °C. The separate heat calculation gives 67.88 °C. Their signed margins disagree, so `FALSE_REJECTION` appears. The energy balance also disagrees by about 2.788 J per cycle. Resolve the thermal input before using the ranking.

The reference uses absolute kelvin for addition and reports the result in the requirement's °C. It checks the thermal transfer using upstream energy, so a shared error in the hydraulic model could still affect both predictions. Keep both manifest receipts and [verify](../references/operations.md#replay-a-decision) each case against its own receipt.

## Find the smallest allowed change

[Play the original and revised assemblies](https://kunalmalvi.github.io/mechanical-design-workbench/#motion). Each view uses geometry and motion exported by the analysis. Select **Closest sample** and **Top** to see the relationship between the moving arm and the fixed post.

Run the first three commands in either profile. Generating the swing study requires the engineering environment. Either profile can verify its records. Save each receipt separately and use the corresponding digest in place of `MANIFEST_SHA256`.

```bash
python scripts/machine.py catalogue --family guide --limit static min 26000 N
python scripts/machine.py run assets/cases/design-guide.json runs/guide --details
python scripts/machine.py run assets/cases/design-linkage.json runs/linkage --details
python scripts/machine.py run assets/cases/design-swing.json runs/swing --details
python scripts/machine.py verify assets/cases/design-swing.json runs/swing --details --sha256 MANIFEST_SHA256
```

| Study | What to check |
| --- | --- |
| Guide | Only HGW20CB passes the static rating filter among the two guide records. The study also checks width against a 65 mm envelope. Check the manufacturer's moment, life and mounting requirements separately. |
| Linkage | Read `runs/linkage/redesign.csv`. The 15 mm crank falls short of the stroke target. The 20 mm option yields 40 mm stroke and approximately 3.091 N·m sampled peak ideal effort under the larger load. |
| Swing | Open `runs/swing/report.html`. The 60 mm and 64 mm post radii produce contact. At 68 mm the interpolated path has a conservative gap bound above 2.149 mm for a 1.5 mm requirement. The measured sample minimum is about 3.470 mm. Inspect the separately checked pivot fit and the slot cutter margins. |

Each study uses illustrative requirements. For a new job define the actual load, geometry and approved edit range in your [own workspace](../references/workspace.md). See [model assumptions and conventions](../references/mechanisms.md).

## What changes when parts vary?

[Move the sliders](https://kunalmalvi.github.io/mechanical-design-workbench/#lab) in **Spring** or reproduce the full selection locally. These three studies use the core profile.

```bash
mkdir -p runs
python scripts/machine.py run assets/cases/design-spring.json runs/return --details
python scripts/machine.py run assets/cases/design-brace.json runs/brace --details
python scripts/machine.py run assets/cases/design-bearing.json runs/bearing --details
```

Retain each `manifest_sha256` separately. Verify each result with its own value, for example `python scripts/machine.py verify assets/cases/design-spring.json runs/return --sha256 DIGEST --details`. Keep the [bearing records](../assets/cases/bearing-catalog.json) beside the input file.

| Question | Where to look | Reproduction check |
| --- | --- | --- |
| What if the dimensions vary? | `runs/return/search/D0001/validation/full/scatter/bounds.csv` | At 45 N the 1.8 mm wire gives 6.001 mm nominal travel. The predicted upper bound of 6.675 mm exceeds 6.3 mm. The 2 mm wire has an upper bound of 4.355 mm. |
| Can we make and assemble the part at this cost? | `runs/brace/search/D0004/screen/peak/operations/route.csv` | The 12 mm section with an 18 mm opening leaves 1 mm radial clearance. The assumed stage yields give 92.169% overall yield and about INR 209.04 per good unit. |
| Will a nominally similar part work? | `runs/bearing/candidates.csv` | The selection is 6204VVC3. The same-size 6204DDUCM fails the example’s seal, clearance class and rated speed criteria. Verify the current supplier record before ordering. |

Use the [method guide](../references/robust-design.md) to check the assumptions behind each decision. File paths above apply to the original inputs. After an edit, find the selected ID and earlier rejections in the new record. For a workspace run, `seed` also copies independent comparison values. Update those from a separate calculation whenever the basis changes.

## Choose components for a drive

Run the [drive study](../assets/cases/design-drive.json) in either profile. Keep the [catalogue](../assets/cases/stage-catalog.json) beside the case. This teaching dataset uses illustrative matched sets and prices. It contains no vendor recommendation.

```bash
mkdir -p runs
python scripts/machine.py run assets/cases/design-drive.json runs/drive --details
python scripts/machine.py verify assets/cases/design-drive.json runs/drive --sha256 MANIFEST_SHA256 --details
```

Replace `MANIFEST_SHA256` with the saved digest from the run. Open `runs/drive/report.html`. The study tests 18 combinations at two operating points. It minimizes the quoted sets' cost first, then gear width. The selected combination `D0010` uses `Set20`, `Mount600` and a 12 mm face width.

Under the heavier load, 18 N·m acting at a 20 mm pitch radius gives 900 N tangential force. The two shafts deliver equal and opposite transverse loads to the frame. Their combined mounting couple is 72 N·m. Each site in the symmetric pattern carries about 322 N, exceeding the 280 N option. Inspect the bearing, shaft, interface and bolt tables under `search/D0010/screen/heavy/stage`. See [calculation assumptions and limits](../references/functional-design.md#size-a-supported-drive).

## Design for service access

Run this [editable study](../assets/cases/design-access.json) in the engineering profile. The example compares twelve thickness and opening combinations. A simple strip calculation screens bending and deflection. The exported STEP then goes through process and tool-path checks.

```bash
mkdir -p runs
python scripts/machine.py run assets/cases/design-access.json runs/access --details
python scripts/machine.py verify assets/cases/design-access.json runs/access --sha256 MANIFEST_SHA256 --details
```

Use the independent digest of this run in place of `MANIFEST_SHA256`. Open `runs/access/report.html`.

Read `details.search` in the verified result. Four options fail screening. Of the eight ranked options, the first two fail validation. The third, `D0007`, passes the required checks. Five remaining alternatives are still screened only. Inspect the first two failures under `search/D0005/validation/working/process` and `search/D0006/validation/working/withdraw`.

| Candidate | What the reviewer learns |
| --- | --- |
| 4 mm stock | The assumed edge strip exceeds the stress and deflection limits. |
| 6 mm stock, 19 mm opening | The bore falls below the 20 mm process minimum. |
| 6 mm stock, 20 mm opening | The tool touches the opening. The required clearance is 0.5 mm. |
| 6 mm stock, 22 mm opening | Both withdrawals and the tool insertion clear. The conservative lower bound is about 0.609 mm. |

Review `search/D0007/validation/working/process/detail.pdf` for the part and `withdraw/segments.csv` in the same working folder for clearance evidence. The lid moves clear before the tool enters. The cartridge comes out last and goes back first. The [route model](../references/functional-design.md#ordered-access) assumes rigid translation after release of fasteners. Seating, retention and operator access remain open.

To capture either example as a recorded project use `workbench.py seed gearbox drive` or `workbench.py seed servicejob access` in the [workspace procedure](../references/workspace.md). The handoff includes independent checks. Revisit those references when inputs change.

## Will the parts still fit?

A hole can be larger than its pin and still leave too little room on one side. Use the [two-pin fixture](../assets/cases/design-pattern.json) in the engineering environment to compare three hole sizes. The study checks both pins in the assembly STEP and again in the individual part exports.

```bash
mkdir -p runs
python scripts/machine.py run assets/cases/design-pattern.json runs/pattern --details
python scripts/machine.py verify assets/cases/design-pattern.json runs/pattern --sha256 MANIFEST_SHA256 --details
```

Replace `MANIFEST_SHA256` with the independently retained `manifest_sha256` from the run. Open `runs/pattern/report.html`. Inspect `candidates.csv` and the selected `search/D0002/assembly/mates.csv` and `part_mates.csv`. All values below are in millimetres.

| Bore | Diametral range | Least one-sided gap | Decision |
| ---: | ---: | ---: | --- |
| 10.04 | 0.024 to 0.056 | 0.001 | Below the 0.008 working gap |
| 10.06 | 0.044 to 0.076 | 0.011 | Selected with 0.003 to spare |
| 10.10 | 0.084 to 0.116 | — | Rejected before CAD at the 0.080 upper limit |

Check the selected result by hand. Take half the minimum diametral clearance of 0.044, then subtract the 0.004 modeled offset and the additional 0.007 position allowance. Both pins retain 0.011. The shaft projects 1 mm past each end of the 12 mm bore, so shifting by 0.5 mm either way still leaves 12 mm engaged.

For a recorded workspace, use `workbench.py seed fixture pattern` in the [workspace procedure](../references/workspace.md). Its [independent checks](../assets/handoffs/pattern.json) cover the diameter extremes. Check radial clearance and engagement separately as above. Replace the illustrative dimensions, requirements and bounds with your own. Review [what the model covers](../references/general-design.md#fit-and-gap-checks) and measure actual parts before relying on the predicted fit.

## Explore the mill design study

Use the engineering environment. The example evaluates six catalogue combinations, retains the reasons for rejection, generates the selected roll and bearing geometry and verifies the installed gap. It uses illustrative loads and prices. Run these commands from a fresh checkout.

```bash
mkdir -p runs
python scripts/mill.py assets/cases/mill.json runs/mill
python scripts/wireline.py assets/cases/wireline.json runs/wireline
```

Open runs/mill/viewer.html locally in a WebGL 2 browser. Inspect the exploded view, hide parts and compare the fitted assembly with assembly.step. Read alternatives.csv to understand why an option was rejected. The roll bodies and ring envelopes represent a subsystem. Detailed bearings, chocks, frames, drives and safeguards require further engineering.

The [machine studies guide](../references/machine-studies.md) includes tested input files for swept clearance, MuJoCo, CalculiX contact, bolt preload, an offline PLC fault matrix, stock removal, forming and gyroid sections. It also documents Blender rendering, engineering change review and measured vibration analysis.

## Check a machined plate and a flat panel

Use the engineering environment. The examples are editable inputs. Run the following once from a fresh checkout, choosing a new directory for subsequent runs.

```bash
S="$PWD"
cp -R assets/cases runs-plate
(
  cd runs-plate
  python "$S/scripts/plate.py" locator.json runs/locator
  python "$S/scripts/plate.py" panel.json runs/panel
  python "$S/scripts/cutcheck.py" panel_audit.json runs/inspection
)
```

Open the generated detail.pdf and holes.csv in each part folder. Check the numeric rule results and basis. The CNC example exercises blind holes and counterbores. The flat panel produces a DXF, which the checker reads back as exact curves, extrudes and compares against STEP. A displaced bore can pass area and count checks while breaking an assembly interface. The [manufacturing guide](../references/manufacturing.md) covers supported geometry, process limits and diagnostic examples.

When evaluating a supplier change, keep the approved case fixed and point step at the proposed part. Compare its actual cut file to the original reference independently. A failure requires review. A completed calculation does not grant manufacturing approval.

## Run a mesh refinement study

```bash
mkdir -p runs
python scripts/convergence.py assets/cases/flow.json runs/flow-01
cat runs/flow-01/result.json
```

This core example solves a fully developed channel flow at three grid resolutions and compares bulk velocity against 0.0125 m/s. Check each change and the final reference error in the history. A successful process exit alone does not mean the model met its limits. See the [verification guide](../references/verification.md) for additional cases, expected failures, optional tools and the limits of each method.

## Try a tolerance stack

The example uses dimensions in millimetres. It checks the worst-case **diametral clearance** of a bore and pin.

```bash
mkdir -p runs
cat > runs/fit.json <<'JSON'
{
  "terms": [
    {"name":"bore","coefficient":1,"nominal_mm":10.08,"lower_mm":10.06,"upper_mm":10.10},
    {"name":"pin","coefficient":-1,"nominal_mm":10,"lower_mm":9.99,"upper_mm":10.01}
  ],
  "limits_mm":[0.04,0.12]
}
JSON
python scripts/stack.py runs/fit.json runs/fit-01
cat runs/fit-01/result.json
```

Expect 0.08 mm nominal clearance and 0.05–0.11 mm worst-case clearance. Choose a fresh output directory for every run. The runners preserve the input, result and checksums. Inspect the engineering criteria and warnings before accepting a result.
