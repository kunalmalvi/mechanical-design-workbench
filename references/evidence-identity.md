# Numeric evidence for a particular configuration

A result of seven holes can be true for two different parts. Require identity and input provenance before comparing any numeric result. Use a standalone case for exploration. Use the following workflow when a result must support a project decision.

## Before the run

1. Confirm the governing machine revision, component ID, component revision, configuration, solver and acceptance metric. Use distinct component and machine revisions. For an assembly-level check use the actual assembly ID and revision. For different operating cases give each a distinct configuration.
2. Gather the original case and all dependencies. Add external documents, controlled source scripts, load cases and other inputs that the solver cannot infer to basis_files. Keep relative paths and a stable folder structure. Review actual values and supplier identities first.
3. Write a separate identity JSON like [locator_identity.json](../assets/cases/locator_identity.json). The example applies to [locator.json](../assets/cases/locator.json). Use the same complete scripts directory for the preparation and run.

```bash
mkdir prepared
cp "$S/assets/cases/locator.json" "$S/assets/cases/locator_identity.json" prepared/
python "$S/scripts/identity.py" prepared/locator.json prepared/locator_identity.json prepared/locked.json prepared/contract.json
```

The command creates fresh files beside the source. locked.json contains the actual case and evidence_identity. contract.json fixes the identity and hashes of the case, dependencies and implementation. Retain this contract independently of the run. Inspect it against the design basis before adding it to the requirements. Never derive a contract by trusting an output that is already under dispute.

4. Add an evidence_file field to each numeric row in the [project criteria](project.md). The path is relative to criteria.json. The following is one row of a full project using machine "Reference mill" and machine revision "03".

```json
{"id":"LOC7","topic":"geometry","criterion":"PL-104 revision B has seven specified bores","basis":"Controlled bore schedule","metric":"hole_count","unit":"count","op":"==","limit":7,"evidence_file":"prepared/contract.json"}
```

Include a criterion for the actual feature dimensions where required. A count alone is insufficient. One contract may support several appropriate metrics. Supply a contract for every numeric check, including BOM and DfX. A draft may omit a contract but its unbound numeric decision will remain OPEN. project.py init copies each resolved contract into the frozen requirements. When calling project.start from Python, pass the parsed contract as the evidence field instead of evidence_file.

## Execute and verify

```bash
python "$S/scripts/project.py" init machine criteria.json
cp -R prepared machine/inputs
python "$S/scripts/plate.py" machine/inputs/locked.json machine/locator-run
python "$S/scripts/project.py" status machine
```

After completing earlier reviews, include this entry in the gate 3 submission alongside the remaining checks.

```json
{"LOC7":{"run":"locator-run"}}
```

The runner records the original locked case relative to its output directory. Keep it and the input tree in the project outside the output directory. For STEP, CSV and other input files, preserve their relative locations from the case. Use relative filenames without symlinks. With project_dir and case_dir, keep the locked case and outputs outside the input tree. For a downstream case relying on generated CAD or BOM data, freeze after reviewing its upstream input artifacts. Stage the approved input set first. Do not regenerate timestamped CAD silently between freezing the downstream case and reviewing it.

The ledger checks the original locked case, saved copy, measured files, actual solver, input fingerprints and recorded implementation against the frozen contract. plate.py and sheet.py also match native drawing and revision fields. change.py matches the target component and revision. Bound cutcheck.py requires a STEP comparison. DfX and lifecycle runs check their own machine and revision. Source changes or missing recorded files will mark the affected gate stale at the next status check. A changed implementation requires a fresh lock for a new run. Existing history retains its original implementation fingerprint.

For a failure exercise, use the panel from panel.json and its correct panel identity to create a separate contract. Submit its seven-hole run against LOC7. The measurement must not pass. Repeat with a prior component revision, altered dimensions and an alternative configuration. Check the item note in the project history to identify the mismatch.

## Scope and migration

- Old unbound numeric approvals are marked STALE. Preserve their original project and results. Start a successor project with reviewed contracts and re-run affected analyses. Manual evidence still requires actual reviewer judgment, supporting files and a clear reason.
- A change in reviewed design inputs, dependencies or configuration requires a new baseline. Use change.py to locate increased and removed stock, record the engineering change request and recheck dependent features. Also review unmodeled material, software and drawing changes.
- This system protects against accidental evidence substitution. It cannot authenticate an approver, prove the physical identity of an imported file or establish that a human-assigned configuration is true. Protect approved criteria and review records in controlled storage. Record toolchain and native executable versions separately. No result authorizes manufacturing or controller deployment.
