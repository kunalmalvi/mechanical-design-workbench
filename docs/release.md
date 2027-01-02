# Release, deployment and recovery

Use this procedure to distribute a tested revision to a controlled engineering workspace. Assign separate responsibility for product acceptance, physical validation and manufacturing authorization.

## Upgrading from 6.27

Keep original receipts with the runtime that produced them. Existing static STEP jobs and standalone ordered service checks retain their inputs. Use a fresh [assembly inspection](../references/step-assembly.md) and confirm the occurrence register before adding [service routes](../references/service-plan.md). Keep the same search distance. Reinspect after STEP changes.

Rehearse the [cartridge replacement](recipes.md#plan-a-cartridge-replacement) with a clear and a blocked cover. Confirm the four removal actions, four reverse actions, the fixed rail obstruction and replay of both results. Read the service status alongside any static drawing failures. Treat missing sequence files on an incomplete search as a hold.

## Upgrading from 6.26

Single-solid cases keep their inputs. Keep old receipts with their producing version. Use the new [assembly inspection](../references/step-assembly.md) for installed STEP solids in the engineering profile. Rehearse the [two locating pins](recipes.md#inspect-an-installed-assembly), checking the offset and centered configurations in separate folders. Verify every source and report digest. Interface IDs belong to their own assembly register.

## Upgrading from 6.25

Existing route cases keep their inputs. The standalone [STEP inspection](../references/step-features.md) runs with the engineering profile. Keep previous receipts and runtimes together. Use new output directories and repeat the [part comparison](recipes.md#inspect-a-step-part). Confirm both a matching and a mismatched quantity. Review face IDs after any re-export and retain independent manifest digests. The core container can still run the production study separately.

## Upgrading from 6.24

Retain previous cases and receipts with their original runtime. Replan in new folders. The `route` adapter for entered times and the `boring` adapter for measured through bores retain their inputs. Add `routing` to applicable client allowlists to compare process choices. Model stages, controls and rates explicitly before replacing any historical estimate.

Run both [production examples](recipes.md#choose-a-production-route), including the small infeasible batch. Read `routes.csv` by column name and `details.routing` by phase, analysis and load. Verify the selected path, cost, time and qualification holds. A change in the required batch size needs its own comparison.

## Upgrading from 6.23

Keep previous runs and their original runtime together. Use a fresh output directory and a new plan for any changed study. Existing `manufacturing` mates work without a cutting analysis. To compare processes, add `boring` to the relevant solver allowlist, then pair each screen with one validation by `from_screen`. Copy the catalogue with the case. Keep synthetic cutting data separate from approved sources.

Run the [receiver study](recipes.md#compare-machining-cost-and-accuracy) and the carbon-only challenge. Read `details.boring` by phase, analysis and load. Expect one recorded estimate per geometry source in validation. Recheck inspection and process qualification holds before using the price or tolerance estimate.

## Upgrading from 6.22

Keep previous cases with their original runtime and manifest. Replan new work in a separate directory. Legacy fits keep their original checks. For a [production fit](../references/production-fits.md) replace both `variation` and `thermal` on that mate with one `manufacturing` record. Reconstruct the actual individual size and expansion bounds from controlled data. A combined clearance band alone cannot determine MMC departure or independent expansion.

Run the [two-pin example](recipes.md#check-a-production-fit) and inspect the rejected trials. Read CSV fields by name. Check `details.assembly.fit_limits`, `bore_access`, the interface reserves and the three evidence paths. The workspace holds a plan without paired inspection readings. Optional [service allowances](../references/couplings.md#allow-for-variation-during-service) require new CAD measurements and can close a previously clear route.

## Upgrading from 6.21

Preserve previous outputs and their runtime. Replan changed studies and write to new directories. Existing pressure, key and spline inputs retain their behavior. A detailed drive uses `assembly.couplings` and references its ID inside `connection`. Move geometry and retention capacity to the assembly before enabling a detailed seat. Regenerate the parts list and include the generated hardware. The `coupling` example requires the engineering profile to build STEP.

Rehearse the [removable hub exercise](recipes.md#check-a-removable-hub), including the blocked variant. Read CSV columns by name. Check `details.assembly.coupling_checks`, `constraint_stages`, `service_routes` and the four evidence links. Optional `thermal` fit intervals and `tightening` calibrations introduce new rejection paths. Verify these against independently reviewed inputs before replacing any earlier design.

## Upgrading from 6.20

Keep earlier receipts with their producing runtime. Replan changed studies, renew authorizations and write to new folders. Existing `spur`, `rotor` and `transmission` cases retain their interfaces. Add `drivetrain` to applicable solver allowlists. Read `details.drivetrains` and distinguish the screen from the measured installation.

Rehearse the [coupled drive exercise](recipes.md#follow-a-drive-from-torque-to-bearing-loads). Confirm both selected candidates and both infeasible cases. Inspect six installed seats and one rolling comparison in each STEP representation. Keep signed housing forces grouped by block and centre station when transferring loads.

## Upgrading from 6.19

Keep prior receipts with their original implementation. Replan changed cases, renew host authorizations and use fresh output folders. Existing `transmission` and `rotor` inputs remain valid. Add `spur` and the `roll` mate to any relevant allowlists. Read interface CSV columns by name. Handle `details.gears` and sampled interface records separately from bounded fits.

Rehearse both torque conditions in the [gear exercise](recipes.md#choose-a-spur-pair). Confirm the changed tooth counts, inspect both STEP representations and compare the installed result with the analytical screen. Core replay reads stored measurements. Use the engineering profile for a fresh CAD run.

## Upgrading from 6.18

Keep prior cases and receipts with the producing version. Replan changed studies, renew host authorizations and write new outputs. Existing `transmission`, `stepped_beam` and `component` inputs are unchanged. Use [rotor](../references/rotor.md) when the actual shaft requires multiple diameter stations or successive torque transfers.

Update solver allowlists and consumers of `details.rotors` if applicable. Bind through `occurrence` in validation to use the CAD profile and density. Rehearse the [shaft exercise](recipes.md#size-a-keyed-shaft) and its increased-load variant. Check the geometry, governing notch, speed allowance and bearing reactions.

## Upgrading from 6.17

Retain prior receipts with the producing runtime. Replan active studies, renew authorizations and use fresh output folders. Existing standalone fatigue and column cases retain their inputs. The new [member analysis](../references/member.md) takes simultaneous end forces and has a narrower support and geometry domain than a general structural FEA model.

Run the [changing-load exercise](recipes.md#check-a-member-through-its-full-duty) on a host with CalculiX. Retain the native files as well as the manifest digest. The core profile can replay that record without running a new FEA solve. For agent integrations, recognize the new `member` adapter, read check operators from the CSV and handle a blocked stage separately from a completed check.

## Upgrading from 6.16

Keep the previous implementation with its receipts. Replan active work, renew authorizations and create fresh output directories. Existing single-state `loadpath` cases and standalone axial preload studies keep their input format. For [reversing through joints](../references/preloaded-joints.md) supply a complete `joint` specification and explicit `return_loads`. Read `coverage.mounts` and check the membership of each group. In paired mode `peak_bolt_ratio` covers both endpoints. Read new CSV columns by name. Rehearse the [four-kit exercise](recipes.md#choose-a-fastener-for-a-reversing-load) including the low-friction variant.

## Upgrading from 6.15

Retain existing receipts with the implementation that produced them. Replan active studies and renew authorizations before regenerating evidence. Existing explicit bolt groups remain analytical inputs. To link a group to CAD, replace the corresponding node coordinates and bolt data with its `mount` ID in validation. Start from undrilled blanks, remove manually duplicated hardware and confirm the load frame. Read new columns by header. Run the [mounting exercise](recipes.md#fit-the-tool-and-carry-the-load) and check both rejected patterns as well as the selected hardware.

## Upgrading from 6.14

Keep prior receipts with their original runtime. Replan active work and renew host authorizations. Existing studies without a brief keep their usual workflow. A workspace with `brief.txt` alone now records an `UNLINKED` handoff hold. To compare inputs add a [reviewed map](../references/workspace.md#check-a-brief-against-a-study). Recompute fact IDs from the exact source file. Preserve the original file encoding and line endings.

Read the additional fields by name. Existing agent tools remain available. Expect `BRIEF_*` holds on inconsistent linked studies, even when the host authorized the input digest. Try the [source comparison exercise](recipes.md#catch-a-transcription-error) before upgrading automated jobs.

## Upgrading from 6.13

Keep the previous runtime and receipts. Renew implementation approvals and regenerate active studies in new folders. Dynamics peak metrics now search within solver steps. Expect additional integration work, evidence files and possible changes in selection. Read `final.` metrics from mesh studies. Check downstream readers by header and review `model-checks.csv` for unresolved results. Rehearse the [hidden peak exercise](recipes.md#catch-a-hidden-peak) before migrating operating cases.

## Upgrading from 6.12

Retain the original runtime and receipts. Renew implementation contracts and replan active studies before regenerating evidence in fresh directories. Existing cases continue using their declared loads. The optional `robustness` block expands physical conditions. Reconcile any older allowances against the physical inputs to avoid double counting. Plan the full workload before running CAD or simulations.

Test the [combined cooling study](recipes.md#when-two-small-changes-coincide). Expect 40 candidate and condition pairs, one combined failure and D0004 selected. For manual reference tables supply a value and unit for every included condition. Archive the four additional evidence tables. Updated integrations should follow the load IDs in `conditions.csv` and the assembly paths in `scenarios.csv`.

## Upgrading from 6.11

Preserve prior cases, receipts and their original runtime. Rebuild active studies in fresh directories and renew implementation contracts or host approvals that use the changed digest. Read CSV records by header. New objective bounds, domains and references are optional. Existing balances now run for every reached candidate and load in their phase. Inspect previously rejected alternatives before reusing an earlier recommendation.

For `MODEL_REVIEW_REQUIRED` keep the completed receipt and inspect `integrity.failed_candidates`, `integrity.unreached` and `integrity.ranking.rivals`. A run may have no provisional candidate or only a ranking dispute. Collect `candidates.csv` and `model-checks.csv` when present. Check both the [rejection exercise](recipes.md#challenge-a-rejection) and the [ranking rule](../references/model-integrity.md#check-the-ranking) after migration.

## Upgrading from 6.10

Archive previous evidence with its matching environment and rebuild active studies in fresh folders. Reissue any affected implementation contracts. Replan studies with varying duties, unused parameters or obsolete boundary conditions. A fixed case with no load variables can use an empty mapping under its load label.

Handle both exit 6 outcomes by status. `REVIEW_REQUIRED` stops before solving. `MODEL_REVIEW_REQUIRED` has a completed receipt, no selection and a `HELD` row if there was a provisional candidate. Collect `model-checks.csv` and the corresponding challenge folders. See [model integrity](../references/model-integrity.md) and run the [coupled cooling exercise](recipes.md#test-two-connected-solvers) after upgrading. The new `integrity` input is optional. Earlier studies gain connectivity checks automatically, while independent challenge expectations require an engineering basis.

## Upgrading from 6.9

Keep previous installations with their original studies and independently saved receipts. Regenerate active cases in fresh folders. The implementation digest, report and replay tables have changed. Review both sides of any comparison with one version.

For a preflight `REVIEW_REQUIRED` result, resolve the findings before looking for a run folder, manifest or selected candidate. Reconcile the [reported requirement IDs](../references/decision-checks.md#read-a-requirement) with approved intent. A study with contradictory bounds may previously have reported an infeasible search. A documented floor alone leaves the demand ceiling open. Replan revised inputs, renew affected approvals and retain the original evidence. Archive `requirement-trace.csv` and `requirement-probes.csv` when present. Use the [deliberate failure exercise](recipes.md#challenge-a-requirement) to check an upgraded runner.

## Upgrading from 6.8

Preserve previous releases and their locked environments with the original cases and receipts. Rebuild active decisions in fresh folders. Repeat both sides of any comparison with the same version. The solver inventory and decision rules have changed.

Recheck studies with cylinders, rolling or drawing first. A force deficit, negative bite margin or draw stress above exit flow now rejects the trial even without a matching user-authored requirement. Review newly infeasible searches. Restore missing evidence or reassess the model before changing requirements.

Old inputs remain usable. Capacity limits and uncertainty allowances are optional and require a documented basis. Read CSV columns by header name. `margin` now means reserve after any declared uncertainty. `nominal_margin` preserves the original comparison. Collect `solver-checks.csv` when analyses executed and include the additional files in any controlled archive. Check a migrated installation against the [four-bore regression](recipes.md#check-force-and-pump-capacity) and the [decision guide](../references/decision-checks.md).

## Upgrading from 6.7

Keep the original software, environment and independent receipt with earlier runs. Regenerate active studies in new folders. Use the same revision for both sides of an audit. Existing case files remain readable. Review close decisions again because formulas now retain decimal precision through ranking and acceptance. Read `actual` as decimal text in `checks.csv` and `requirements.csv`. Review any process cycle that depended on a small stroke overshoot or an extra fraction of a drawing pass.

For thermal ceilings, migrate the bound metric from `sampled_peak_C` to `peak_upper_bound_C` and follow the [sampling check](../references/analysis.md#between-temperature-samples). The older field remains available for observations. Review formula units in thermal links and refinement limits. Use the [engineering profile](installation.md) for default cam STEP export and contact. Plan additional verification time for transient analyses. Replaying their traces can cost about as much as running the numerical model.

## Upgrading from 6.6

Rebuild active runs in new folders with 6.7 and keep older receipts with their matching installation. New scripts change the implementation digest. Recreate both sides of a revision audit under the same implementation. Motion, redesign and tooling rules are opt-in. Catalogue validation now examines every record and checks unique published variants, consistent families and value/unit pairs. Review custom input files before reusing them.

For a release smoke test, reproduce the [three new studies](recipes.md#find-the-smallest-allowed-change). Refresh the hosted WebGL pages only from the verified swing example. From the repository root run `python tools/export_motion_demo.py runs/swing --sha256 MANIFEST_SHA256` with its saved receipt. Inspect both pages on a WebGL 2 device. Confirm that the original reaches contact and that the revised playback stays clear. The demo files are generated assets in the source archive. The installable skill generates its own local playbacks.

## Upgrading from 6.5

Keep old receipts and their original software together. Rebuild active studies in fresh directories with 6.6. The versioned script inventory, generated review files and mesh records have changed. Compare results before promoting the new revision. Import CSV files by header with UTF-8 signature handling. Measurement residuals now include the supplied uncertainty.

The new [component, route and interval checks](../references/robust-design.md) are opt-in. Grid studies record additional evidence. An estimated error threshold or structural boundary limit is enforced only when declared. Save completed engineering reviews outside the run. Review the supporting catalogue, process assumptions and benchmark data before adapting examples.

## Upgrading from 6.4

Keep each previous run with its original software, dependencies and independent receipt. Rebuild active cases in a fresh directory under 6.5. The solver inventory has changed. Revision and measurement audits replay the decisions they consume, so rebuild both comparison cases with the same version. Preserve the original revisions for historical review.

Recheck any decision close to an inclusive limit or objective tie. Decimal arithmetic in design expressions and scale conversions can change prior results. For example, 2.8 mm minus 2.0 mm now gives 0.8 mm instead of falling a fraction below the minimum. The correction adds no acceptance allowance. Preserve documented model and measurement uncertainty separately.

The design input format is unchanged. Read `candidates.csv` by header name. `screen_rank` is blank for an initial rejection. `rejected_at` is blank for a selection or a screened alternative. The optional `--details` response includes [search evidence](../references/operations.md#replay-a-decision). An inconsistent search history now fails verification even if someone regenerated the hashes in its manifest. Retain external receipts to detect coordinated changes to the underlying records.

## Upgrading from 6.3

Keep historical runs with their original software and receipts. Rebuild active designs in a fresh directory. The implementation inventory has changed. Review any standalone plate evidence used by a project, since unresolved process violations now block that measurement even when the selected metric is the violation count. Existing designs can opt into the new [component and service checks](../references/functional-design.md). Replace illustrative ratings, tolerances and costs before use.

## Upgrading from 6.2

Keep the previous software, inputs, evidence and independent receipts together for historical verification. Install 6.3 in a fresh directory. Re-run active designs under a new revision and review changes in the chosen option, clearance and rejection reasons. The implementation inventory and assembly evidence have changed. The new checks use reopened diameters and both STEP exports. Existing mates without variation remain nominal. Add documented variation limits before drawing manufacturing conclusions.

## Existing checkouts

Version 6.2 unifies the repository, package, skill and new ZIP filenames under `mechanical-design-workbench`. The old Docker name remains available for 6.1.0. New releases use `ghcr.io/kunalmalvi/mechanical-design-workbench`. [Migrate your local skill](agents.md#migrate-from-61) before running the new integration.

If your Git remote points to the old upstream repository, run `git remote -v` to check its name and protocol. For an HTTPS upstream named `origin`, update it from inside your checkout.

```bash
git remote set-url origin https://github.com/kunalmalvi/mechanical-design-workbench.git
git remote -v
```

For SSH use `git@github.com:kunalmalvi/mechanical-design-workbench.git`. If `origin` points to your fork, leave it alone and update only the upstream remote.

## Download a release

Open [GitHub Releases](https://github.com/kunalmalvi/mechanical-design-workbench/releases) and select a version. Under **Assets**, save these four files together in an empty folder. The two automatic GitHub source archives are separate from these builds.

| File | Use |
| --- | --- |
| `mechanical-design-workbench-skill-6.28.0.zip` | Extract the skill folder into an [agent's discovery directory](agents.md#add-the-skill-to-another-project). |
| `mechanical-design-workbench-source-6.28.0.zip` | Set up a development environment or use the project installer. |
| `release.json` | Check the source tree, member hashes and runtime profiles. |
| `SHA256SUMS` | Check both ZIPs and the inventory for changes. |

Run `sha256sum -c SHA256SUMS` in that folder. Expect three `OK` results. Compare the hashes with a separately trusted record when authenticity matters. Match the `source_tree` field to `git rev-parse 'v6.28.0^{tree}'` in a verified checkout with tags. Use the matching version throughout.

## Verify signed provenance

Starting with 6.2.0, the publication workflow uses GitHub artifact attestations for the project archives, release inventory, checksum file and exact container digest. The signatures bind the files to the workflow identity. They do not validate a machine, a model or a supplier. Use an authenticated GitHub CLI with attestation support and check the publisher and expected source revision in the output.

```bash
repo=kunalmalvi/mechanical-design-workbench
for f in mechanical-design-workbench-{skill,source}-6.28.0.zip SHA256SUMS release.json; do
  gh attestation verify "$f" -R "$repo" || exit 1
done
gh attestation verify oci://ghcr.io/kunalmalvi/mechanical-design-workbench:6.28.0 -R "$repo"
```

For controlled installations substitute the digest from the release notes for the Docker tag. Review the [publication workflow](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/publish.yml), the linked verification run and the release tree. GitHub-generated source archives are outside this procedure. See the [verification reference](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations).

## Run the container

The [GitHub Container Registry package](https://github.com/kunalmalvi/mechanical-design-workbench/pkgs/container/mechanical-design-workbench) provides the core numerical profile on Linux x86-64. It starts the design CLI as a non-root user. Docker needs network access to fetch the image. The calculation runs offline. For CAD, CalculiX and PLC tools, use the [engineering profile](installation.md).

Run these commands in Bash on Linux from a writable directory. The bind mount keeps your report after the container exits.

```bash
image=ghcr.io/kunalmalvi/mechanical-design-workbench:6.28.0
docker pull "$image"
docker run --rm --network none "$image" doctor
out=$(mktemp -d "$PWD/study.XXXXXXXX")
run=(docker run --rm --network none --user "$(id -u):$(id -g)" -v "$out:/work" "$image")
casefile=assets/cases/design-thermal.json
"${run[@]}" run "$casefile" /work/result --details > "$out/receipt.json"
"${run[@]}" verify "$casefile" /work/result --details
printf 'Open %s/result/report.html\n' "$out"
```

For your own inputs, copy the case and its referenced files into the mounted folder and pass the path under `/work`. Use a new output path for each change. Keep the receipt separately and pass its `manifest_sha256` value to `verify --sha256` when reviewing the run. Pin the image by the `ghcr.io/…@sha256:…` reference in the release notes for reproducible deployments. The `latest` tag moves.

## Promotion criteria

| Reviewer | Evidence to examine | Hold when |
| --- | --- | --- |
| Software maintainer | Exact revision, dependency changes and [all verification jobs](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/verification.yml) | A job fails, coverage changes unexpectedly or archived files differ |
| Engineering lead | Model validity, independent calculations, loads, units and discrepancies | Required physics, material data or boundary conditions lack evidence |
| Deployment owner | Runtime, native tools, access control, independent receipt and restore exercise | Target differs without qualification or no trusted restore point exists |
| Project reviewer | Frozen criteria, current ledger and physical validation | A required decision remains open, failed, blocked or stale |

Record names and decisions in the organization's controlled system. The software does not enforce authenticated signatures, mandatory peer approval or document retention.

## Publish a new version

1. Review the changes, update `assets/runtime.json` and `CHANGELOG.md`, and verify the intended main commit. Open the successful **Engineering verification** push run and copy the number after `/actions/runs/` in its URL.
2. Before its artifact expires, open [Publish and verify distributions](https://github.com/kunalmalvi/mechanical-design-workbench/actions/workflows/publish.yml). Select `main`, enter the version without a leading `v` and the run ID, then select **Publish new release and image**. Dispatch once.
3. The workflow checks the run, rebuilds its files, compares every byte, tests the core image and verifies a study by digest. It publishes the versioned image and GitHub Release, checks the tag and downloads, then updates `latest`. The release targets the verified commit. The publication workflow may be newer.
4. For a new package, confirm its repository link and public visibility in package settings. Dispatch the workflow again with only the version and leave publication unchecked. This checks the release files and pulls and exercises the container without credentials.
5. If a job fails, inspect the failing step before retrying. An existing versioned image can be reused after its revision and version pass checks. An existing Git tag blocks publication. Preserve published files, investigate mismatches and issue a new version for corrections. If only the final tag update failed, compare the release digest and versioned image before restoring `latest`.

## Verify and deploy

1. Select the intended release and review its linked verification run. For pre-release evaluation, use the successful main run directly. CI artifacts have a requested retention period of 14 days. Keep public software bundles free of customer and production data.
2. [Check the public downloads](#download-a-release) or unpack the outer CI artifact in a clean directory. Confirm that `release.json` identifies the reviewed Git tree. Obtain expected digests from a trusted record separate from the working copy. Run `sha256sum -c SHA256SUMS` there. Stop on discrepancies.
3. Extract the desired source or skill archive to an empty location. Both contain a `mechanical-design-workbench` directory. Keep them separate and use the matching full distribution for runtime setup.
4. Follow [installation](installation.md). Record platform, revision, Python, locks and native tools. Run the example and an independent benchmark relevant to the deployment.
5. Keep project data outside the installation. Restrict software writes. Allocate resources and set runtime limits for expensive studies before starting them.

## Rebuild locally

Use a clean checkout with Python 3.12. Review `git status --short` and the intended revision first. The builder reads the Git index and checks tracked working files. Untracked files are excluded. Treat local staged builds as verification exercises.

```bash
python tools/package_release.py dist
(cd dist && sha256sum -c SHA256SUMS)
```

Both distributions include the project license. The archives use fixed paths, timestamps and modes. The inventory lists source tree, profiles and member digests. The checksums cover both archives and the inventory. Keep an independent trusted digest. Provision Python and native tools separately.

## Migration

- Preserve the original software, project state, approvals, source paths, dependencies and runs. Test a restoration before changing a deployed copy.
- The version 6 verifier requires format 2 design manifests. Keep older records under the matching historical software. Do not alter old manifests to bypass discrepancies.
- Create a successor review. Freeze new contracts for the current script inventory. Separate lower and upper bounds into distinct metrics. Earlier selected metric decisions lacking the direction check become stale.
- Reproduce in fresh directories. Compare candidates, units, governing loads, assumptions and margins across revisions. Resolve material differences and recheck dependent CAD, controls and test evidence.
- For complete machines run `python scripts/project.py check PROJECT`. Exit 3 indicates an incomplete handoff. Standalone calculations can be reviewed independently.

## Operation and recovery

| Signal | Response |
| --- | --- |
| No feasible design | Inspect rejected trials and the operating envelope. Record authorized changes in a new revision. |
| Timeout or missing manifest | Retain the incomplete run and diagnostics. Check resources and dependencies before rerunning on a new path. |
| Project busy | Identify the writer and check storage locking support. Wait for it to finish. Do not delete the lock file to force access. |
| Verification failure or stale result | Suspend dependent decisions and compare against protected originals. Follow [security guidance](../SECURITY.md) for unexplained changes. |
| Regression after updating | Restore the previous approved installation and project snapshot separately. Keep the new evidence for investigation. |

Take consistent backups with writers stopped. Include original cases, dependencies, contracts, state, run folders and physical evidence with relative paths preserved. Keep approvals and trusted digests separately. Restore into an isolated copy. Check the original digest and contract with [the verifier](../references/operations.md). Refresh the project and compare with the recorded outcome. Log any discrepancy before resuming work. Preserve the original backup.

For support include the version, platform, profile, sanitized command, exit code and smallest reproduction. Describe expected and observed behaviour. Keep restricted project data out of routine reports.
