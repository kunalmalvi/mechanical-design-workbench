# Manufacturing route selection

Use `routing` to compare **how to make the same workpiece**. Start with the [journal and tapped pad](../assets/cases/design-routing.json) or the [formed and welded angle](../assets/cases/design-fabrication.json). Both run with the core profile. In the [workspace](workspace.md) use `seed shaft routing` or `seed bracket fabrication`. The inputs in both examples are synthetic.

For a known station time and general stock, assembly or inspection steps, use `route`. For through boring with tool deflection and reopened STEP checks, use [boring](boring.md). The route selector works from specified feature dimensions. It does not extract features from a solid, select a supplier, issue machine code or establish capability.

Use the separate [STEP inspection](step-features.md#check-a-proposed-operation) for imported geometry. Bind measured through holes, outside diameters and rectangular faces to the corresponding stages before comparing costs. Keep the complete part and drawing review with the study.

## Define one comparison

1. Freeze the drawing revision, material condition, quantity, acceptable methods and shop evidence. Use a common unit and currency basis. Define every mandatory operation in `stages` in execution order. The operation sequence is an input.
2. Give each stage a unique `id`, `kind`, `basis`, `material`, `after`, `spec`, `pick` and `options`. Use `after` for required earlier stage IDs, even if unrelated stages intervene. Every stage is charged in series. A stage appears exactly once per kit and can include a group of repeated holes or seams.
3. Put drawing dimensions and required limits in `spec`. Each alternative has its own `id`, `method`, evidence `basis`, `shop` and process data. Carry material condition and tooling applicability into that evidence. The material name alone cannot establish cutting coefficients.
4. For one option use `"pick": 1`. For three options define a study parameter such as `"finish": ["1", 1, 2, 3]` and reference it with `"pick": {"calc": "finish", "unit": "1"}`. Use one axis per independent choice. A shared axis pairs matching option indices, which is appropriate only for a prescribed combination. The same route is evaluated at each required load. A choice cannot directly set the drawing, stock price or batch size, including through study definitions.
5. Use `solver: routing` in a screen analysis for automatic ranking. Set independent cost, time and yield requirements. Minimize `unit_cost` and use `seconds_per_good_s` as a secondary objective when price takes priority. The workbench evaluates every declared combination up to its study limit. A failed operation rejects that route even when the quote is low. Read `screen_rank` and `status` separately. More checks may follow screening.
6. Replan and verify a separate run when the required quantity changes. Retain the original manifest digest. A production decision also needs independent shop approval, a capability trial and inspection records.

The top-level analysis case requires `basis`, `currency`, `good_units`, `stock_cost` and `stages`. Use INR, USD, EUR, GBP or JPY. Stock is the purchased cost of one complete kit before the first operation. A kit is scrapped as a whole if any stage fails. For separately stocked streams or recovered components, build separate estimates and reconcile them outside this model.

## Read the process models

Lengths are millimetres, time fields use seconds, feeds use mm per tooth or revolution, and spindle speeds use rpm. A feed expression returns the advance in mm for one tooth or revolution. The JSON examples give the exact field names. Arrays are inclusive lower and upper limits. Use the operation or machine's qualified limits at the programmed conditions.

| Drawing kind | Method | Model and key checks |
| --- | --- | --- |
| `face` | `mill` | A rectangular face uses equal-width raster lanes and equal-depth levels. Round width divided by stepover and stock divided by maximum depth up separately. Check stepover against cutter diameter. Feed equals rpm × teeth × feed per tooth. Each pass travels the feature length plus cutter diameter and approach. Charge return after every pass. |
| `outside` | `turn` | Reduce one cylindrical section in equal radial passes. Each removes half the diameter change divided by pass count. Check maximum radial cut and surface speed at both diameter endpoints. Charge the length, approach and return for each pass. |
| `outside` | `grind` | Full-width cylindrical plunge grinding. Check wheel width, peripheral speed, peak removal rate, torque and drive power. Radial travel divided by infeed speed plus spark-out gives contact time. Peak volume rate is π × start diameter × ground length × radial infeed speed. Multiply by specific energy in J/mm³ for watts. Divide by wheel speed in m/s for tangential force. |
| `drill` | `drill` | Solid through-drilling. Add a conical point length of radius divided by tan(half point angle), plus breakthrough and approach. Check flute reach, forward feed and the supplied measured thrust bound. Include retract at the stated rapid rate. |
| `tap` | `tap` | Single-start through tapping. `pilot` must reference an earlier `drill` stage in `after` with the same material. Use that group's thickness, hole count and guarded drill diameter range. A group can be tapped once. Check both ends against `pilot_mm`. Include lead turns × pitch, breakthrough, approach, reversal dwell and pitch-synchronous travel both ways. Apply the supplied peak torque envelope at the faster speed. |
| `sheet` | `cut_bend` | Profile a rectangular flat, then make one air bend in a single costed cell. Add both straight tangent lengths to bend angle in radians × (inside radius + K × thickness). Cut the full perimeter, charge one pierce and one bend. Check thickness, blank envelope, minimum leg, inside radius, angle error and press force. |
| `fillet` | `weld` | Equal-leg, single-pass fillets under steady arc conditions. Total seam length divided by travel speed gives arc time. Charge one start per seam. Check current, net line energy, required deposited mass per hour and the guarded final dimension using the supplied whole-job shrink interval. |

For milling use lane width × depth × feed per second as removal rate Q in mm³/s. For drilling use hole area × axial feed per second. For turning use π × largest diameter × radial depth × feed per second as an upper estimate. Net kW equals `kc_MPa` × Q × `peak_factor` / 1,000,000. Supply a peak factor of at least one that covers engagement and transient loading. Divide net power by drive efficiency for input power. Compute spindle torque in N·m from net kW × 30,000 / (π × rpm). Equivalent force at the nominal radius does not resolve tooth loads or drill thrust.

For the sheet estimate, press kN equals `force_factor` × tensile strength in MPa × bend length × thickness² / (1,000 × die opening), using mm throughout. Use a calibrated factor for the material and tooling. Confirm the actual force chart, load distribution, tooling limits, flange support, springback, grain direction and cut allowances. This estimate excludes nesting, common edges, extra contours, coining and bottoming.

For the weld estimate, net kJ/mm equals 0.06 × volts × amperes × efficiency / travel speed in mm/min. The deposited section is half the square of the equal leg. Multiply volume in mm³ by density in kg/m³ and by 10⁻⁹ to obtain mass in kg. Divide by deposition efficiency for filler consumed. Use a qualified procedure and measured distortion limits. Pulsed waveforms, joint strength, penetration, weld sequencing, residual stress and inspection acceptance require separate evidence.

For machined features, `tolerance_mm` is the one-sided allowance around nominal. Compare the stated absolute error plus gauge uncertainty with that allowance. Compare the upper Ra estimate plus its gauge uncertainty with the drawing limit in µm. The tool data must support those bounds. The solver cannot infer achievable accuracy from feed alone. Check datum relationships, tool paths, rigidity, burrs, thread form and engagement, grinding temperature, wheel condition and guarding separately.

## Reconcile the batch

Each option supplies `shop.setup_s` once, `handling_s` per start, `rate_per_h`, `consumables` per start and `yield_ratio` in (0, 1]. Include all relevant labor and machine expenses once. Do not include the calculated filler or tool charge again. For rotating tools, expected tool consumption per start equals active seconds divided by usable tool life. Charge the proportional replacement price and change time. A continuous cut longer than the stated life fails the route. This long-run estimate assumes replacement between cuts. Reconcile whole tools, dressing, partial remaining life and inventory separately.

- Work backwards from `good_units`. Divide demand by the last stage yield, then carry those starts upstream. Only the first stage's starts determine stock purchases. Later losses consume earlier work.
- Stage seconds equal setup plus expected starts × cycle. Cycle includes active motion, modeled returns or other auxiliary motion, handling and expected tool changes. Multiply total stage seconds by the hourly rate divided by 3,600, then add consumables multiplied by starts.
- Add stock and every stage charge. Divide by good quantity. Batch time is serial machine occupation. Queueing, parallel machines, downtime, rework, inspection and unlisted work require explicit treatment.

Read `unit_cost`, `total_cost`, `material_cost` and `setup_cost` in the case currency. Use `overall_yield_ratio` for the product of stage yields, `cycle_s` for one pass through every stage without loss or setup, and `batch_s` or `seconds_per_good_s` for time including both. These eight fields are available to design requirements and objectives.

## Audit the decision

Open `report.html`, then `routes.csv` for every executed option, its decision and the path to its limits. The first 40 evaluations appear in the report. For selected options `details.routing` names the choices and totals by load. In each analysis folder inspect the following records.

| File | What to verify |
| --- | --- |
| `routing_operations.csv` | Ordered choices, setup, expected starts, yield, consumables and machine time by stage |
| `routing_process.csv` | Calculated motion, volume, load and operation-specific quantities. Empty cells belong to other methods. |
| `routing_limits.csv` | Actual, comparator, limit, units and signed margin. A negative margin rejects the route. |

A rejected route still has a complete hypothetical estimate. Treat downstream quantities after a failed operation as diagnostics only. Replay recalculates the records and compares the saved report, even for a failed search.

## Calculation references

- Sandvik Coromant provides metric definitions for [milling](https://cdn.sandvik.coromant.com/files/sitecollectiondocuments/services/metal-cutting-e-learning/formulas-and-definitions/formulas-and-deinitions-for-milling-metric-enu.pdf), [turning](https://cdn.sandvik.coromant.com/files/sitecollectiondocuments/services/metal-cutting-e-learning/formulas-and-definitions/formulas-and-deinitions-for-turning-metric-enu.pdf), [drilling](https://cdn.sandvik.coromant.com/files/sitecollectiondocuments/services/metal-cutting-e-learning/formulas-and-definitions/formulas-and-deinitions-for-drilling-metric-enu.pdf) and [tapping practice](https://www.sandvik.coromant.com/en-gb/knowledge/threading/tapping/operation-tips).
- [Grinding models](https://researchonline.ljmu.ac.uk/id/eprint/5860/1/445674.pdf#page=48) give the specific-energy basis. [SSAB](https://www.ssab.com/en/support/how-to-process/how-to-bend/how-to-press-brake/how-to-set-up-the-press-brake/press-force-for-press-brake-operation) describes the factors affecting press forces. [TWI](https://www.twi-global.com/technical-knowledge/faqs/faq-what-is-the-difference-between-heat-input-and-arc-energy) distinguishes arc energy from heat delivered to the workpiece.
- These references explain the engineering quantities. The fixtures supply independent synthetic numbers for testing. No vendor performance, certified procedure or machine rating is implied.
