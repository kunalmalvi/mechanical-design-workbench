# Design, tolerances, materials and DFMEA

For integrated manufacturing, assembly, cost, reliability, service, safety, security or operator task work follow [Design for X](dfx.md). Carry DFMEA IDs into the action register and keep the independent hazard review.

## Size the machine

- Convert output rate and cycle diagram into stroke, velocity, acceleration, dwell, peak and continuous loads. Trace each load case through joints, bearings and mounting points. Resolve free-body forces and moments. Check energy consistency with power = torque × rad/s and power = force × velocity in SI. Include mechanical efficiency in the correct direction, reflected inertia, gravity, impact, losses, braking and thermal duty. Avoid applying the same service factor twice.
- Evaluate drive torque versus speed, RMS heating and starting or stall demand. Check gearbox radial and thrust limits, backlash, backdriving and lubrication. Check belts, chains, couplers and screws for allowable loads, critical speed, alignment and life. Select actual components only against verified supplier drawings and duty-specific ratings.
- Check shafts for bending, torsion, stress concentration, fatigue, deflection and critical speed. Establish fixed and floating bearing positions, equivalent loads, static capacity, required life, fits, lubrication and thermal expansion. Check joints against slip, separation, stripping, fatigue and preload scatter. Check the frame for stiffness, buckling, vibration, distortion, anchorage and access.
- Examine loading, operation, foreseeable misuse, jams, cleaning, isolation, setup, maintenance and disposal. Address trapping, entanglement, ejection, gravity, stored energy, unexpected start, heat, noise, lifting and sharp edges. Prefer hazard elimination through design. Define verified protective measures and testable residual-risk actions. Keep the hazard review distinct from a DFMEA.

## Analyze a fit or assembly with stack.py

Trace one signed chain between functional datums. Use absolute size limits in mm, not deviations. Combine repeated physical sources before calculating. Represent one-sided criteria with null on the open side. Example with assumed limits only:

```json
{"terms":[
 {"name":"bore","coefficient":1,"nominal_mm":10.08,"lower_mm":10.06,"upper_mm":10.10},
 {"name":"pin","coefficient":-1,"nominal_mm":10,"lower_mm":9.99,"upper_mm":10.01}],
 "limits_mm":[0.04,0.12]}
```

Compute worst bounds using coefficient signs and identify width contributors. Treat negative diametral clearance as interference. Radial clearance is half the diametral value for concentric cylinders. Consider temperature, coating on both sides, distortion, wear and alignment separately. For RSS and statistical yield provide process mean_mm and sigma_mm on every term. Only use measured or explicitly assumed data. Optional correlation is a symmetric positive semidefinite matrix in term order. The tool evaluates the exact linear Gaussian projection, tail probabilities and seeded Monte Carlo (samples and seed). Statistical bounds do not supersede worst-case requirements. No automatic conversion from drawing limits to sigma. For nonlinear contact, truncation, GD&T, common datums and non-normal sources, implement the actual geometry and joint distribution, report seed, sample convergence and uncertainty.

## Select materials and determine applicability

1. Establish destination, use, date, product class, environment, contract, customer requirements and governing drawing system. Check current official catalogs, regulations and project-controlled copies. Consider [ISO machinery risk principles](https://www.iso.org/standard/12100), product-specific standards, relevant electrical and controls provisions and local requirements such as BIS where applicable. For drawing interpretation check the invoked [ASME Y14.5](https://www.asme.org/codes-standards/find-codes-standards/y14-5-dimensioning-tolerancing) or ISO GPS system. Do not mix defaults or infer clause compliance from a catalog abstract.
2. Record issuer, identifier, applicable edition, amendments, status, scope, exact clause if accessible, source, rationale, required evidence and remaining action. Identify inaccessible clauses. Verify the actual effective edition, including any contractual freeze. State evidence gaps without inventing standard text, fits, torque values, safety distances or action priority tables.
3. Screen by grade, form, condition, heat treatment, size, direction and service temperature. Distinguish guaranteed minimum from typical data. Check strength, fatigue, stiffness, wear, corrosion, galvanic pairs, temperature, joining, finish, availability, machinability, process capability and cost. Use primary specifications, traceable certificates and authoritative datasheets. Apply hard constraints first. Rank survivors only with agreed priorities and sensitivity checks. Missing evidence cannot support final selection.

## Record DFMEA and material checks with review.py

Decompose the real design into functions and interfaces. For each credible failure chain, connect operating state, function and requirement to mode, local and end effects, cause, implemented prevention and detection, proposed action, responsible owner, due milestone and verification. Use one row per cause. Keep proposed controls distinct from verified changes. Investigate severe effects and safety actions independently of ranking. Use the organization's scoring rubric and only verified action-priority tables. Omit S/O/D if evidence is insufficient. Optional S, O, D integers from 1 to 10 require a rating_basis and yield a conventional product. This is not an AIAG/VDA Action Priority calculation. Preserve initial and revised risk records separately.

Create the case directly from the project. Keep project and revision plus any relevant sections. The following entry illustrates input structure. Replace all example facts with actual sources or explicit unknowns.

```json
{"project":"Drive","revision":"A",
 "risks":[{"id":"R1","function":"Hold pivot pin","mode":"Pin escapes","effect":"Link detaches","cause":"Retention loosens","prevention":"Unverified","detection":"Unverified","action":"Define and test retention","owner":"Unassigned","due":"Before release","verification":"Inspect engagement and repeat endurance test","safety_related":true}],
 "standards":[{"standard":"ISO 12100","edition":"2010","scope":"Machinery risk reduction","source":"https://www.iso.org/standard/12100","status":"candidate","action":"Check applicable edition and product scope"}],
 "requirements":{"yield":{"unit":"MPa","min":240}},
 "materials":[{"grade":"Unconfirmed","condition":"Unknown","properties":{}}]}
```

A known property entry uses `"yield":{"value":250,"unit":"MPa","source":"exact evidence locator"}` inside properties. Match units and property names exactly. Each limit accepts min or max or both. Risk status can be open, planned or verified with evidence. Standards status can be candidate, applicable, excluded or evidence recorded with clause and evidence. Review the generated review.html and result.json. The script checks inputs and screens supplied properties. The engineer must verify the cited sources. Return an editable register when requested.

## Evaluate measured capability with capability.py

Use a CSV with headers group,value and repeated observations for each rational subgroup. Supply measurements_csv, unit, limits as [LSL,USL], stability_evidence, measurement_evidence and distribution_evidence. Use traceable evidence references and include basis_files for related reports. Verify independent sampling, process control, gauge resolution and repeatability, adequate effective sample size and the assumed distribution before interpreting the indices.

The tool reports conventional two-sided Cp and Cpk using pooled within-subgroup standard deviation, and Pp and Ppk using overall sample deviation. It also counts nonconforming observations. Supply confidence bounds and examine subgroup behavior when consequential. For autocorrelated, one-sided or non-normal data use an appropriate separate analysis. A Monte Carlo run in stack.py represents assumed process variation. It does not demonstrate measured process capability. Check the applicable customer threshold and sampling plan against the [NIST process capability guidance](https://www.itl.nist.gov/div898/handbook/pmc/section1/pmc16.htm).
