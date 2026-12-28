# Project records and gates

## Freeze a project scope

Read [Evidence identity](evidence-identity.md) first. For each numeric row, add an evidence_file to the draft before initialization, or supply its inline evidence object. A numeric row without this link cannot pass. Examples below illustrate individual criteria before this addition. Older numeric reviews made before the identity check will show STALE. Preserve their history and start a reviewed successor project.


Use the ledger for end-to-end work. For a standalone part, calculation or material comparison, run just the applicable tools. Keep a single writer per project. Work within a project directory containing the cases and any files cited as evidence. Make input copies where authorized. The root must be new on initialization.

```bash
python3 "$S/scripts/project.py" topics
python3 "$S/scripts/project.py" init machine_project criteria.json
python3 "$S/scripts/project.py" review machine_project gate1.json --gate 1
python3 "$S/scripts/project.py" status machine_project
python3 "$S/scripts/project.py" check machine_project
```

Create criteria.json from the actual job with string fields machine, revision, basis and a checks array. Give each check a unique simple ID, topic, testable criterion and source or calculation basis. Include all topics printed by topics. Split each material requirement into distinct checks where needed. Use a quantitative record wherever a measurement or calculation is possible. Examples of individual checks follow.

```json
[
 {"id":"R01","topic":"process","criterion":"Self-bite at nominal friction","basis":"No-tension entry model, defined surface state","metric":"bite_margin","unit":"1","op":">=","limit":0},
 {"id":"R02","topic":"service","criterion":"Bearing cap removable without displacing datum rails","basis":"Service access specification"},
 {"id":"R03","topic":"bom","criterion":"All named occurrences accounted for","basis":"CAD and BOM identity","metric":"issue_count","unit":"count","op":"==","limit":0}
]
```

Use a numeric JSON metric path from the actual solver result, including nested fields or zero-based indices such as frequencies_Hz.0. Operators are <, <=, ==, >= and >. Write explicit conversions into a project calculation when needed. The ledger uses units.py to identify common suffixes and contextual units. Set source_unit on unfamiliar dimensional metrics. Pint performs supported conversions, while contradictory declarations and incompatible dimensions stay open. Unknown unlabeled metrics still require manual unit confirmation. Do not use implicit exchange rates. Verify metric meaning, currency, dimensional conventions and reference volumes separately. Use a distinct acceptance range or error limit for floating-point comparisons. Topic bom must compare reconcile.py issue_count to zero. Require coverage of mass, quotations or target cost with additional checks when contractual.

For selected.metrics.NAME the study stores the governing value across all loads. Upper limits store the maximum and support < or <=. Lower limits store the minimum and support > or >=. A mismatched direction or equality leaves the row open. For a two-sided range, use two named requirements on the same expression. Earlier selected metric decisions without the direction check become STALE. Reproduce and review under current contracts.

Use [operations](operations.md) to automate handoff. The check command returns 3 while any gate is incomplete. Keep one writer on local storage. Do not add files to completed runs. Put review comments in a separate folder.

Keep state/machine_requirements.json unchanged. Start a new revision if requirements change. Populate state/standard_catalog_db.json with one record per buy ID including manufacturer, mpn, source, revision, date, ratings, interfaces and selection evidence. Keep dimensions and reference frames in 03_structural_frame_mcad/master_params.json and derive the project-specific CAD script from it. The empty catalog and parameter containers at initialization are explicitly unverified. Store output, drawings and exports in the corresponding numbered folders printed by topics.

## DfX in the seven reviews

New full-machine projects include reliability at stage 4, security at 5, dfma at 6, cost, usability and dfx_review at 7. Service, functional_safety, hazards, routing and assembly retain their existing roles. Define the criteria in stage 1. Revisit interfaces throughout. Use [DfX](dfx.md) and the [runner contracts](dfx-tools.md). Older frozen projects remain readable under their original scope. Make a new revision to adopt the expanded checks. Never imply that a legacy review included them.

Review the [verification cases](verification.md) for solver scope. Recreate pre-upgrade PLC trace runs to capture both sources. Track all extra inputs with basis_files. Verify that logic and physical mappings are separately covered.

Use a check like the following for the integrated register.

```json
{"id":"DX01","topic":"dfx_review","criterion":"No missing domain or unresolved record in the machine revision","basis":"Project design review plan","metric":"unresolved_count","unit":"count","op":"==","limit":0}
```

Supply a run from dfx.py with scope all and identical machine and revision. The ledger checks the solver, register scope, tracked files and metric. Keep checks of actual thresholds and signed evidence separate from register completeness. Record independent requirements for claimed reliability, availability, unit cost at named volume, service tasks and usability cohorts. Never waive an unexamined security boundary. Document assessed isolation and local access for an unconnected machine. If a specific feature is absent, verify the design boundary and document that evidence without inventing a control.

## Bind decisions to evidence

Review one gate at a time. Supply one JSON object keyed by that stage's requirement IDs. Use run for numeric comparisons and decision, note and files for evidence-backed reviews.

```json
{"R01":{"run":"01_process_physics_kinematics/roll-r02","files":["state/material_test.pdf"]},
 "R04":{"decision":"OPEN","note":"The duty profile lacks a confirmed jam load","files":["state/design_basis.md"]}}
```

Paths in review files are relative to the project root. Case input paths are relative to the case file. Run folders must be inside the project. Review only trusted executed results and their source. Use the optional basis_files array in any case to track upstream project scripts, assumptions, parameter tables, drawings, linked schematics, project rules and data not already named in the case. Include a copy of project solver source when its changes should invalidate a gate. Do not move the inputs or run folder independently.

The ledger compares file digests and recorded metrics. It cannot authenticate a human decision, validate the engineering model, detect omitted dependencies or verify the contents of a cited standard. Inspect these separately. Record manual PASS only for assessed criteria with concrete evidence. Use FAIL for demonstrated misses and OPEN for missing verification. Use NA with a written reason and evidence only for inapplicable topics allowed by project.py. Do not mark an entire controls scope inapplicable on a powered machine without examining its interfaces.

Review exit 2 means incomplete or failed. Inspect state/project_state.json for detail and history and state/ledger.csv for the current decisions. A changed tracked file makes the affected stage STALE on the next status check. Resubmitting an earlier gate retires later decisions. Preserve separate run directories. Require a fresh status before reporting. No pending gate means all recorded checks were accepted or justified as inapplicable within that scope. A plan review cannot close a physical test.

## Match CAD, purchasing and fabrication

Use reconcile.py with cad_result pointing to the result.json from cad.export, currency as a single currency code, optional catalog_file and items. Group occurrences by part ID and revision. Example of one item:

```json
{"id":"P07","kind":"make","description":"Cam blank","qty":1,"occurrences":["Cam"],"drawing":"P07-A","material":"verified grade and condition","stock":"cut stock dimensions","treatment":"drawing treatment callout"}
```

Replace descriptive strings with verified job details. Use kind make, buy or consumable. Require drawing, stock, material and treatment for make. For buy and consumable give manufacturer, mpn, source matching the catalog. Use an empty occurrences array and unmodeled_reason only for legitimate exclusions. Include fasteners, seals, lubricants and accessories even when simplified. Count lifting, electrical, hydraulic, guarding and mounting hardware. Check for omitted design features beyond the modeled parts. Give density_kg_m3 for homogeneous make items or actual unit_kg, plus unit_cost and cost_basis if known. Keep unknown cost and mass unresolved. Inspect issue_count, unpriced, unweighed and master_bom.csv. Resolve unequal volumes, identity conflicts and missing occurrences before grouping. Verify supplier ratings independently.

## Build and acceptance

Document stock preparation, machining setups, accessible datums, thread relief and extraction paths, finish allowances, coating buildup, welding procedure, distortion and inspection after critical processes. Specify heat treatment and stress relief only when the grade, thickness, code and approved procedure support them. Include tools, lifting points, restraint, mounting order, measured preload, alignment method, uncertainty and hold points. Use supplier-specific tightening, fits, lubrication, cleanliness and mounting data.

Prepare an acceptance matrix keyed to requirements. Each FAT or SAT entry needs configuration, prerequisite safeguards, calibrated instrument, sampling, stimulus, expected response, limit with units, abort conditions, recovery, owner and evidence. Distinguish documented procedure, simulated result, witnessed measurement and acceptance. Require a risk-assessed plan and appropriate authorization for testing. No default overload or automatic energization. Do not close a hazard using an RPN cutoff alone.

For plate.py, cutcheck.py and stlcheck.py, use the actual case run. Require zero verification_failures for the checked scope. A NOT_CHECKED result remains open. Preserve the source STEP, DXF or STL in the project with the run. For manual review of a drawing, link the PDF, measurement tables and approved requirements. See [Manufacturing geometry](manufacturing.md).
