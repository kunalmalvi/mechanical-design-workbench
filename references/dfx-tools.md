# Executable design reviews

Read [Design for X](dfx.md) for the work behind the numbers. Use Python 3.11+, SciPy for binomial limits and the shared case runner. Keep caseio.py and dfx_common.py with each runner and review.py with dfx.py. Run each as python3 "$S/scripts/NAME.py" CASE.json NEW_OUTPUT_DIRECTORY. Include basis_files for drawings, quotes, test logs and source calculations. Inspect result.json, CSV outputs, manifest.json and any failure record. Use the following inputs for syntax and regression checks only. Replace every value with evidence or clearly identified assumptions before applying to a design.

## Manufacturing, assembly and cost with dfma.py

```json
{"basis":"Arithmetic check using material-only prices and burdened processing rates","currency":"INR",
 "parts":[{"id":"Body","qty":1,"unit_cost":50,"basis":"Arithmetic check"},{"id":"Bolt","qty":4,"unit_cost":2,"basis":"Arithmetic check"}],
 "fasteners":["Bolt"],"retain":{"Body":"Load-bearing structure"},
 "operations":[
  {"id":"Turn","stage":"make","station":"Lathe","after":[],"consumes":{"Body":1},"time_s":60,"setup_min":10,"rate_h":600,"basis":"Arithmetic check"},
  {"id":"Fit","stage":"assemble","station":"Bench","after":["Turn"],"consumes":{"Bolt":4},"time_s":90,"setup_min":0,"rate_h":400,"tool":"Wrench","direction":"Z","basis":"Arithmetic check"}],
 "batch_starts":100,"volumes":[90,180],"yield_fraction":0.9,"fixed_cost":900,"target_cost":98,
 "lifecycle":{"years":2,"discount_rate":0,"annual_cost":10,"terminal_net_cost":-5,"basis":"Constant end-of-year test"}}
```

- Use either parts or bom_run pointing to a reconcile.py run directory. For a missing unit price use null and explain the gap in basis. Use retain for reasons to keep components separate, and fasteners for IDs counted as fasteners. Examine separation_review manually. Do not eliminate parts based only on count. Verify the current upstream CAD, BOM and quote coverage separately.
- Give time_s per operation per complete build start, including repetitions. Setup_min is per batch for that operation. Rate_h is the combined hourly cost for that station. Use make, assemble, inspect or pack. Record each item once at first use, using empty consumes on later operations. After lists predecessor IDs. Specify assembly tool and direction. Split complex operations as needed.
- Inspect routing.csv for precedence and work content, parts.csv for quantity and separation and cost_by_volume.csv for accepted volumes in input order. Every operation runs on every start. Failure is modeled at final inspection without salvage. The expected number of starts is accepted volume divided by yield. Planned setup batches round this number divided by batch capacity upward. The workload model is an estimate, not a delivery guarantee or resource-constrained schedule.
- Sum material and processing per start, setup per planned batch and fixed tooling over the volume. Use volumes.0.unit_cost for the first accepted volume. Positive target_margin is favorable. The example gives 150 seconds precedence time, 90 seconds assembly work and 97.7778 INR per good unit at 90 units. Any missing price or consumption discrepancy withholds full costs. Compare sensitivity cases on the same basis.
- Optional lifecycle adds end-of-year constant annual costs and signed terminal cost discounted to time zero per good unit. Use negative terminal cost for net recovery. The initial basis is modeled build cost. Add other acquisition costs separately for a purchaser. For staggered purchases, stage-dependent yield, rework loops, price tiers or varying annual costs, implement the actual cash flow or process model.

## Mission reliability with reliability.py

```json
{"mission_h":1000,"target":0.9,"confidence":0.95,"basis":"Independent numerical test",
 "independence":"Synthetic separate failure processes",
 "model":{"series":[{"id":"A","rate_per_h":0.0001,"source":"Numerical test"},
  {"parallel":[{"id":"B","eta_h":10000,"beta":1,"source":"Numerical test"},{"id":"C","rate_per_h":0.0001,"source":"Numerical test"}]}]},
 "trials":{"completed":29,"failed":0,"independent":true,"identical_mission":true,"source":"Binomial arithmetic check"}}
```

- Supply a model, trials, or both. Each physical leaf has a unique ID, source and either a constant rate_per_h or Weibull characteristic life eta_h and shape beta. Specify the independence justification for any model. Series requires all children. Active parallel needs at least one successful child. Use a shared upstream block for a truly common independent prerequisite. Never duplicate the same failure source as independent.
- Inspect survival.csv and contributors.csv. Birnbaum importance is the change in system survival between a perfect and a failed block at the mission. Ideal improvement is the gain if that block were perfect. Check predicted_survival, b10_h at 90 percent survival and target_life_h at the stated target. Unbracketed times are null. Predictions do not carry statistical confidence without additional parameter evidence.
- Completed is the total number of trials with determinate outcomes including failed missions. Use separate representative independent trials with the same mission. Exclude no failure. Use a censored or appropriate repeated-measures analysis if necessary. The exact one-sided binomial lower limit uses confidence as a fraction. With zero failures, the required count rounds log(1 − confidence) / log(target) up. When there is a model, inspect zero_failure_plan_probability_at_prediction. This is the chance of passing that entire zero-failure plan if the prediction is true, assuming independent trials. A low chance warrants reconsidering the design margin and test plan. For acceptance plans allowing failures, design against both producer and consumer risks. In the example predicted survival is 0.896643 and demonstrated_lower_bound from the test vector is 0.901855. Investigate discrepancies. Do not combine the two results or claim real test evidence from numerical checks.

## Serviceability and usability with human.py

```json
{"service":{"scheduled_h_year":2000,"currency":"INR","basis":"Service arithmetic check",
 "tasks":[{"id":"Roller","kind":"corrective","basis":"Arithmetic check","evidence_type":"estimated","events_year":4,
 "crew":2,"diagnose_min":5,"isolate_min":5,"access_min":10,"replace_min":15,"restore_min":10,"verify_min":15,
 "wait_min":30,"outage_fraction":1,"labor_rate_h":100,"spares_per_event":30}]},
 "usability":{"context":"Input format check only","confidence":0.95,
 "tasks":[{"id":"T1","cohort":"Novice","task":"Select recipe","min_trials":10,"min_success":0.85,"max_p90_s":20,"min_rating":4,"basis":"Numerical check"}],
 "trials":[{"task_id":"T1","participant":"P1","completed":true,"helped":false,"time_s":12,"rating":5,"errors":0,"critical_errors":0,"observation":"Format check"}]}}
```

- Supply either section or both. Service kind is planned or corrective. Distinguish observed, estimated and simulated inputs. Give representative non-overlapping stage durations in minutes and annual event frequencies per task. Use zero only for a known absence. Enter outage_fraction as the share of elapsed time unavailable within the service window. Use an explicit timeline for overlaps. Currency requires a cost per active person-hour and spare cost per event on each task. Waiting increases elapsed outage but adds no crew charges in this model.
- Inspect service.csv, service.corrective_mean_active_min, service.corrective_mean_elapsed_min, service.annual_outage_h, service.annual_crew_h, service.scheduled_availability and service.non_observed_tasks. The example gives 6 hours lost, 8 crew-hours, 920 INR annual direct expense and 0.997 projected scheduled availability. An impossible outage budget withholds availability. Check the basis independently.
- Give a unique task ID per role, cohort and task. Record a single first attempt per participant for that task. Count critical errors within errors. Enter a 1 to 5 satisfaction rating with higher better. Use task-specific acceptance criteria. Report successful completion without assistance or critical error, error counts and unsuccessful attempts. Keep raw trial evidence. Preserve censoring and missing ratings in a project-specific analysis when required.
- Inspect usability.csv, task_findings.csv when present, usability.critical_error_count and usability.unresolved_tasks. A critical error overrides a favorable average. A missing or small cohort stays INSUFFICIENT. A missed limit stays MISSED. Apparent success with inadequate one-sided confidence stays UNPROVEN. Only the success fraction has an exact lower confidence bound. Time uses the empirical nearest-rank 90th percentile among successes. Review individual observations and sampling bias independently.

## Evidence register with dfx.py

```json
{"machine":"Inspection cell","revision":"B","scope":["service"],"attachments":{},
 "checks":[{"id":"SV01","domain":"service","requirement":"Maintain fixture alignment","basis":"Maintenance requirement MR4",
 "criterion":"Extract the sensor without disturbing the fixture datums","method":"Swept tool analysis and witnessed service trial",
 "owner":"Mechanical design lead","status":"open","action":"Verify access and restored alignment","due":"Before design freeze",
 "links":["MR4","FMEA-12"],"detail":{"task":"Change sensor","isolation":"Check documented energy controls",
 "access":"Check wrench and removal envelope","restoration":"Measure datum shift after reassembly"}}]}
```

For the full integration review specify "scope":"all" and cover all eight domains. For a named subset the runner lists every excluded domain. Use one check per criterion or causal chain. Supply these detail fields as nonempty text. Cross-reference drawings, operation IDs, DFMEA, acceptance records and remaining risks.

| Domain | Detail keys |
| --- | --- |
| manufacturing | feature, process, capability, inspection |
| assembly | joint, sequence, access, error_prevention |
| reliability | failure_mode, mission, mechanism, validation |
| cost | cost_driver, volume, price_basis, sensitivity |
| service | task, isolation, access, restoration |
| safety | phase, hazard, exposure, consequence, design_measure, safeguarding, residual_risk |
| security | asset, boundary, exposure, consequence, control, recovery, residual_risk |
| usability | role, task, context, failure_effect |

- Open and failed records require action and due. Failed and verified records require reviewer, finding and evidence. Map attachment IDs to local files at the top level, for example "attachments":{"E1":"tests/access.pdf"}. Use "evidence":{"E1":"Page 4, measurement 3"} in the associated record. Include only evidence that genuinely supports the exact criterion. A report file alone does not demonstrate a physical result.
- Keep proposed measures open. Mark a record verified only after checking the evidence and appropriate review authority, including independent validation where applicable. Do not fabricate a reviewer or use boilerplate records. Split remaining work into linked open records. Never treat a tracked file or a clean register as machine authorization.
- Deliver review.html, coverage.csv, checks.csv, domain CSVs and actions.csv when applicable. Inspect unresolved_count, missing_domains, out_of_scope and unresolved_safety_security_ids. The count includes each unresolved row and each missing in-scope domain. Separate engineering acceptance from review completeness. Bind the full register and the quantitative runs as described in [project records](project.md).

## Geometry evidence for DFMA

Use [Manufacturing geometry](manufacturing.md) to link nominal panel or plate geometry to actual feature measurements, a documented rule set, dimensional checks and inspection drawings. Reconcile material, revision and process route before treating the evidence as relevant. Record unsupported features, secondary operations, layouts and process capability as separate open work.
