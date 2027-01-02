# Single-point through boring

Use this study when stock choice, bar projection or feed might change whether a straight through bore can meet its drawing limits. Start with the [study](../assets/cases/design-boring.json) and its [two synthetic catalogue entries](../assets/cases/boring-stock.json). Keep them together. In a [workspace](workspace.md), `seed job boring` copies both. Use the engineering profile to generate the CAD. The core profile can replay the archived calculations and compare the recorded evidence.

For competing machining and fabrication methods see [route selection](routing.md). Keep unrelated process costs separate from the boring estimate.

## Decide what the estimate covers

Estimate **one workpiece** with one setup direction, one bar and one fixed-speed pass schedule applied to every listed bore. Each pass has its own speed. The bar rotates relative to the workpiece. Use the [production fit](production-fits.md) checks for isolated part access, inspection and assembly clearance. For wider routing, use `route` and reconcile the stock, setup, time, tooling and yield accounts to avoid charging an item twice.

Obtain the drawing and datum scheme, actual starting bore bands, material condition, qualified cutting data, machine curves, tool assembly, fixture evidence and cost basis. Record who supplied each value, units, revision and applicability. Keep unsupported assumptions open. A grade that machines cheaply still requires separate duty, compatibility and strength checks.

## Connect the study

1. Put the `boring` analysis in `screen.analyses`. Identify the occurrence by `workpiece`, provide `basis` and populate the groups below. Give `stock`, `tool` and `machine` their own evidence basis.
2. Name each controlled through bore on that occurrence once in `bores`. Use the `fit` mate ID, `depth_mm` for actual wall length and `prebore_mm` for the full incoming diameter interval. The direction, bar diameter, holder diameter and projection must agree across sites. Use distinct physical axes. The workpiece must be the bore side of each mate.
3. Drive the drawing, inspection and costing from the same inputs. The material, density and expansion must match the occurrence and its bore controls. A material may be a fixed string or an object with `grades` and a one-based `grade_index`. Supply a dimensionless integer, including one resolved from the reviewed catalogue. Keep the index and names together when revising that catalogue.
4. Pair each analysis with one `boring` validation. Its entire `case` is `{"from_screen":"estimate"}` for a screen named `estimate`. The study supplies the assembly and measured records. A caller cannot replace them. Reference the returned decision quantities in requirements or objectives.
5. Run preflight and resolve holds. After solving, compare the reopened assembly STEP and individual STEP records. Each has to agree with the planned feature, diameter, depth and tooling. The solver reruns the cuts on both measured sets. A mismatched plan needs correction and a fresh run.

| Group | Required inputs and interpretation |
| --- | --- |
| `stock` | `material`, `density_kg_m3`, `ppm_K`, purchased solid `blank_volume_mm3`, upper specific cutting force `kc_MPa`, nonnegative `radial_ratio` and `axial_ratio` relative to tangential force, and `speed_m_min` as a closed interval. Cover the actual grade, hardness, chip thickness, insert and wear state. |
| `tool` | Effective solid round `section_mm`, `E_MPa`, derated `allowable_MPa`, nose radius `nose_mm`, `max_projection_ratio`, qualified intervals `feed_mm_rev` and `radial_cut_mm`, lateral compliance `fixture_um_N`, one-sided `residual_diameter_mm` and `extra_ra_um` allowances, usable `edge_life_s`. Bound runout, wear, temperature and setup effects separately from modeled bending. |
| `machine` | Conservative available `max_rpm`, `efficiency` in (0, 1], spindle drive `max_input_kW`, spindle `max_torque_Nm`, `max_thrust_N` and `max_feed_mm_min`. Use limits available over the programmed range. |
| `passes` | One to 20 cuts, each with `rpm`, `feed_mm_rev` and `approach_mm`. In formulas feed is mm of advance for one revolution. Every cut except the last also needs positive `leave_mm` radial stock and `diameter_pm_mm` symmetric diameter variation. The last cut inherits the bore tolerances. |
| `batch` | `currency` from INR, USD, EUR, GBP or JPY, integer `good_units`, `yield_ratio` in (0, 1], `setup_s` once per batch, `handling_s` per start, `index_s` per cut including reposition and retract, `edge_change_s` per edge, `price_per_kg`, `rate_per_h` and `edge_price`. Use one currency throughout. |

A roughing pass with 0.16 mm radial stock left on a 10.08 mm nominal bore targets 9.76 mm. If `diameter_pm_mm` is 0.015, the next cut sees 9.745 to 9.775 mm. Finish targets the midpoint of the signed diameter limits, which may differ from basic size.

## Reproduce a pass

Write the incoming interval as [A, B] and the target interval as [C, D], all in mm. Evaluate the radial cut from (C − B)/2 through (D − A)/2. A vanishing or reversed cut fails the lower limit. Use the upper depth a for loading. The per-pass removed volume is an upper estimate. Adjacent extremes need not occur together, so do not add those volumes to price the stock.

- For feed f and speed n, traverse is fn in mm/min. Surface speed spans πCn/1000 to πDn/1000 m/min. Tangential force Ft = kc a f in N. Multiply by the two ratios to obtain radial Fr and axial Fz. Spindle torque is Ft D/2000 in N·m. Drive input is torque × πn/(30000 × efficiency) in kW. See the [metric cutting definitions](https://cdn.sandvik.coromant.com/files/sitecollectiondocuments/services/metal-cutting-e-learning/formulas-and-definitions/formulas-and-deinitions-for-turning-metric-enu.pdf) for the underlying units.
- Use projection L, effective diameter d, second moment I = πd⁴/64, transverse force F = √(Ft² + Fr²) and end moment M = Fz D/2 in N·mm. Add FL³/(3EI), ML²/(2EI) and F times the lateral compliance divided by 1000. The result δ is a conservative static tip displacement in mm for these loads and this beam model.
- Root normal stress is 32(FL + M)/(πd³) + 4Fz/(πd²). Torsional shear is 16T/(πd³) for T in N·mm. Compare √(normal² + 3 shear²) with the stated allowable. Check projection divided by effective section. The section cannot exceed the physical bar diameter.
- The incoming radial gap is (A − bar diameter)/2 less δ and radial setup allowance. Check it against the required minimum. Separately inspect the holder sweep against the finished workpiece in both CAD exports.
- Deduct twice δ and the residual diameter allowance from half the target band. On the finish pass also deduct measurement uncertainty. A negative remainder rejects the cut. This is a centered diameter budget. Position, form and service clearance remain separate checks.
- For circular nose radius r, ideal scallop height is r − √(r² − f²/4). Half this range bounds mean absolute deviation about the mean of the ideal profile. Convert to µm and add the supplied texture allowance. Test both process and guarded drawing limits. When f exceeds 2r the finish model is invalid and the option fails. Surface metrology still requires the specified evaluation method.

## Reproduce the estimate

Use a full feed traverse of wall length plus approach and overtravel. Multiply by 60 and divide by fn to get seconds. Sum all bores and passes in sequence. Each continuous cut must fit within usable edge life. Blank volume must cover the finished solid and nominal material removed from the smallest incoming bores. This necessary volume check cannot prove the blank shape encloses the part.

Divide cutting time by edge life to estimate long-run consumption per start. Add handling, indexing and the corresponding fraction of edge change time to get the cycle. Expected starts equal good quantity divided by yield. Batch time adds setup once. Charge purchased mass and edges per start and machine time over the batch. Divide by requested good quantity. This estimates expected cost with scrap after machining. Allow for integer purchases, remaining life, scrap credit, rework, inspection, overheads and unlisted operations in the actual quotation.

## Read the evidence

Use `report.html` and `candidates.csv` first. The report shows up to 40 initial machining screens, including failed limits. For each executed load and analysis, inspect the following files under the trial directory.

| Record | Check |
| --- | --- |
| `boring_passes.csv` | Input bands, targets, load components, bar motion, diameter reserve, texture estimate and time per cut |
| `boring_limits.csv` | Source, feature, pass, actual, comparison, limit, unit, signed margin and verdict. Stock volume uses cut zero. |
| `boring_costs.csv` | One estimate per source for the same work. Never sum the plan, assembly and part quotes. |
| `output.json` | Full calculation and failed limit paths. `details.boring` in the detailed receipt summarizes the selected analyses. |

Use `max_deflection_mm`, `max_cutting_N` (tangential), `max_thrust_N`, `max_input_kW`, `max_torque_Nm`, `max_stress_MPa`, `max_finish_um`, `min_size_margin_mm` and `min_bar_gap_mm` for worst physical values. Read `cut_s`, `cycle_s`, `batch_s`, `stock_kg`, `edge_equivalents` (fractional batch consumption), `unit_cost` and `total_cost` from the longest cycle. Search order uses the screen. A validation limit can reject an option without reordering the remaining estimates.

Keep the machining decision open until actual workholding, insert and stock clearances, chip evacuation, coolant, vibration, thermal distortion, tool life and capability are verified. Exclude blind or interrupted cuts, noncircular tools, variable speed during a pass and simultaneous operations. The study produces engineering evidence and no machine commands.
