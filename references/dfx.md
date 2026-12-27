# Design for X across the machine lifecycle

Use [calculations and record formats](dfx-tools.md) for executable cases. Use [project records](project.md) to preserve decisions. Start early enough to change architecture. Apply only relevant parts to a narrow question, including downstream impacts. For full-machine work maintain eight distinct lines of evidence. Avoid a weighted total that can hide a failed requirement.

## Establish the design basis and compare alternatives

1. Resolve the revision and boundary, intended life, shift profile, workloads, peak and rare events, production volume and ramp, field environment, destination market, workers and maintenance arrangements. Identify customer limits, legal and contractual obligations and responsible reviewers. Mark assumed values and missing decisions.
2. Give each requirement an ID, source, unit, operating state, threshold, comparison direction, uncertainty allowance, test method, evidence maturity and owner. Define what would demonstrate a failure before evaluating results. Distinguish design estimates, supplier claims, verified analyses, trials and field outcomes.
3. For design optimization compare baseline and meaningful alternatives at equal function, duty, safety and volume. Keep technical feasibility, safety, security, legal obligations and contractual limits as constraints. Identify dominated alternatives, sensitivities and unresolved tradeoffs among survivors. Recommend an option only as far as evidence permits.
4. Follow any change through part IDs, drawings, tolerance chains, manufacturing route, BOM, reliability blocks, service paths, guarding, controls, software, operator tasks, manuals and tests. For example, combining a housing and bracket may remove fasteners while increasing setup count, scrap exposure and replacement cost. Compare all affected outputs before accepting it.
5. Connect each finding to an owner, action, due milestone, verification method, evidence locator and residual exposure. Tie failures to DFMEA or process FMEA and separate hazard and security registers. Reopen affected decisions on revision, supplier, material, tooling, software or duty change.

## DFMA — manufacturing

- Examine every make part by feature and CTQ. Record stock form, grade, condition, allowances, machine envelope, clamping datums, setups, tool approach and overhang, minimum radii, hole and thread access, deburring and inspection. Compare the actual shop capability and gauge uncertainty with drawing requirements. Use stack.py and capability.py with appropriate data.
- For formed parts check stock direction, bend allowance, relief and tool clearance. For weldments check access, preparation, distortion, joint sequence and post-machining. For castings, moldings and additive parts check process-specific draft, wall transitions, shrinkage, supports, porosity, finishing and inspection. Verify limits against the actual process, material and supplier.
- Identify special processes, rework paths, bought-out alternatives and critical supplier controls. Connect process failure modes and escape points to control plans, acceptance, sampling basis and reaction plans. Compare route alternatives using setup, yield, labor, station capacity, quotations and trial-part evidence. Treat unverified capability as open.

## DFMA — assembly

- Identify which components need separate motion, material, isolation, manufacturing route, removal or replacement. Challenge the rest. Standardize fasteners and tool families where practical. Consider captive hardware, self-location, symmetry or keyed orientation, lead-ins, alignment, cable routing and mistake-proofing.
- Map BOM consumption, predecessor graph, insertion direction, fixture, support, lift path, line of sight, tool sweep, torque reaction, preload control, error detection and checkpoint before concealment. Check the worst-tolerance path through assembly and disassembly, including intermediate unstable states. Final-position collision checks alone do not cover approach paths.
- Use dfma.py for work content, precedence and station loads. Confirm resource contention, handling, reorientation, tool changes and inspection by a suitable scheduling study or timed build. Measure first-pass yield and actual bottlenecks. Use any proprietary DFA index only with its authorized method and data.

## DFR — reliability

- Define functional failure per operating mode, mission duration, cycles, environment, storage, transport, startup and overload. Allocate requirements across functions and interfaces using justified failure models. Include seals, wear parts, sensing, utilities, software and human dependencies as applicable.
- Link each critical mechanism to an analysis or test. Examine static and cyclic loads, fatigue spectrum, lubrication and contamination, thermal cycling, insulation, corrosion and aging. Derive stress and damage from the actual load history, material scatter and validated model. Track derating, tolerance extremes and interactions. Use [analysis](analysis.md) where appropriate.
- Use reliability.py only for justified independent blocks. Show assumptions, sensitivity to uncertain parameters and common-cause exposure. Do not credit redundancy without independence, adequate capacity, diagnostics and feasible switchover. For repairable systems, dependent events, load sharing, standby, competing modes or variable hazards use a suitable documented model and validate limiting cases.
- Write a demonstration plan with population, profile, sample size, censoring, failure definition, confidence and acceptance rule. Preserve failures, withdrawals and exposure. Fit censored data with an appropriate likelihood and uncertainty where supported. Validate acceleration mechanisms and factors before extrapolating. Track failure reports, root causes, corrective actions and retests by revision. Keep reliability, maintainability, availability and safety claims distinct.

## DFC — cost

- Freeze the cost boundary, currency, price date, country, sourcing, lot size, annual and lifetime volume. Reconcile quantity breaks, minimum orders, purchased parts, stock yield, scrap recovery, labor burden, tooling life, inspection, packaging, logistics, duties, warranty and commissioning. Identify exclusions, quote expiry and sources. Avoid counting a finished-part quotation and its processing costs twice.
- Split recurring unit costs, per-batch setup, nonrecurring engineering and fixed tooling. Keep design-to-cost targets distinct from margins and sale prices. Model ramp losses, rework, salvage, replacement tooling and discontinuous batch sizes explicitly if material. Reconcile costed quantities with the CAD-linked BOM.
- Compare good-unit costs over plausible ranges of volume, material price, cycle time and yield. Locate switching volumes by recomputing integer batches. Show the dominant drivers, cost delta and risk of each proposed saving. For ownership cost add appropriate acquisition, installation, energy, consumables, downtime, service, training and end-of-life cash flows, separating whose costs are counted. Match inflation, discount rate and year basis.

## DFS — serviceability

- Build a task register from field experience, wear mechanisms, DFMEA, diagnostics and OEM service data. Cover inspection, cleaning, lubrication, jam clearance, adjustment, calibration, replacement, restoration and verification. Establish maintenance intervals from evidence. Include skills, special tools, spares, interchangeability, shelf life, lead time, access, lifting and disposal.
- Simulate extraction and return paths with realistic hand, glove, tool, connector and lifting envelopes. Check support of suspended loads and partially disassembled structures. Record energy sources, isolation and safe access requirements for qualified review. Verify the restored alignment, protective features, calibration and controlled return to service.
- Time complete tasks, including fault location, waiting, travel and restoration. Distinguish active time, staffing, outage and logistics. Check availability and spare policy under peak and degraded conditions. Compare service trials to targets, with repeated observations where variability matters.

## DFS — machinery safety

- Identify applicable law, machine-specific standards and the edition governing the installation. Review lifecycle phases including installation, teaching, startup, changeover, abnormal operation, foreseeable misuse, clearing, maintenance and decommissioning. Identify persons exposed, hazard, hazardous event, severity, exposure, avoidance and uncertainty.
- Examine elimination and inherently safer design first, then protective measures and remaining information or training needs. State how each measure changes risk and introduces any new hazards. Keep unverified residual risk visible. Prevent an unverified control from being credited in the safety case.
- Define safety functions by trigger, operating modes, safe state, response time, reset, fault response and validation case. Include relevant mechanical, fluid, electrical and stored energy. Derive performance targets only with the appropriate risk assessment and applicable method. Require verified architecture, subsystem evidence, diagnostic coverage, common-cause review and independent validation as applicable.
- Connect guards, stopping performance, isolation and failure tests to actual drawings, measured response, uncertainty and qualified sign-off. An ordinary PLC test, calculation, stock checklist, low RPN or completed register cannot establish safe operation or a PL/SIL rating. Keep hazardous physical testing under approved site procedures and competent supervision.

## DFS — defensive industrial security

- Define the system boundary, equipment inventory, responsible owners, software and firmware revisions, safety dependencies, service ports, removable media, HMI, remote access, backups and engineering workstation. Map authorized data flows between zones, including identity, direction, purpose and required availability. Document physical access even on an isolated machine.
- Use supplied inventories, approved configurations, supplier advisories and project documentation. Consider loss of availability, unauthorized parameter changes, stale process data and loss of integrity. Check potential effects on people, process quality and recovery. Record risk treatment, residual exposure and responsible approver.
- Review least privilege, individual accounts, remote access approval, segmentation, configuration control, logging, time synchronization, approved updates, rollback, backup retention and offline restore evidence. Verify resilience to loss of communication or time sources on authorized isolated fixtures. Coordinate security changes with safety review, deterministic timing and engineering access.
- Keep the work defensive and offline. Exclude secrets from artifacts. Do not probe production networks or exercise live control channels. Keep an unresolved policy exception or untested recovery path visible. Follow [PLC workflows](plc.md) for independent trace comparisons.

## DFU — usability and human factors

- Define roles, training, experience, accessibility, language, PPE, lighting, noise and work space. Include operators, installers, maintainers and foreseeable bystanders. Evaluate anthropometric reach, posture, force, visibility, fatigue, feedback, units, labels, readable alarm text and color-independent cues with relevant data.
- Identify critical tasks, use errors and consequences. Evaluate mode awareness, recipe changes, startup, stopping, handover, alarm response and recovery. Reduce error opportunities by design and make recovery understandable. Link dangerous use errors to the hazard review.
- Plan representative, consented task trials in safe conditions. Predefine independent success, time limits, assistance policy, errors, critical errors, satisfaction scale and cohort sizes. Use de-identified IDs. Capture failures and dropouts. Separate first attempts from repeated learning trials. Include participants with relevant access needs.
- Report success and uncertainty, assistance, completion time, severity, satisfaction and observations by role and task. Identify the failure mechanism, redesign and retest with fresh representative evidence. Averages cannot dismiss a critical use error. A heuristic walkthrough cannot substitute for an observed usability study.

## References for method selection

Check the exact edition, applicability and controlled text before making a standards claim. These starting points do not supply project acceptance thresholds.

- [NIST engineering statistics, series models](https://www.itl.nist.gov/div898/handbook/apr/section1/apr182.htm) and [exact binomial limits](https://itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbino.htm)
- [IEC life cycle costing](https://webstore.iec.ch/en/publication/31206) and [maintainability and maintenance](https://webstore.iec.ch/en/publication/65334)
- [ISO machinery risk principles](https://www.iso.org/standard/12100), [safety-related control systems](https://www.iso.org/standard/73481.html) and [unexpected startup](https://www.iso.org/standard/66460.html)
- [IEC industrial security risk assessment](https://webstore.iec.ch/en/publication/30727) and [NIST SP 800-82 Rev. 3](https://csrc.nist.gov/pubs/sp/800/82/r3/final)
- [ISO usability concepts](https://www.iso.org/standard/63500.html) and [human-centred design](https://www.iso.org/standard/77520.html)
