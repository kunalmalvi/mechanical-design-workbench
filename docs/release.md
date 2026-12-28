# Release, deployment and recovery

Use this procedure to distribute a tested revision to a controlled engineering workspace. Assign separate responsibility for product acceptance, physical validation and manufacturing authorization.

## Promotion criteria

| Reviewer | Evidence to examine | Hold when |
| --- | --- | --- |
| Software maintainer | Exact revision, dependency changes and [all verification jobs](https://github.com/kunalmalvi/mechanical-machine-design/actions/workflows/verification.yml) | A job fails, coverage changes unexpectedly or archived files differ |
| Engineering lead | Model validity, independent calculations, loads, units and discrepancies | Required physics, material data or boundary conditions lack evidence |
| Deployment owner | Runtime, native tools, access control, independent receipt and restore exercise | Target differs without qualification or no trusted restore point exists |
| Project reviewer | Frozen criteria, current ledger and physical validation | A required decision remains open, failed, blocked or stale |

Record names and decisions in the organization's controlled system. The software does not enforce authenticated signatures, mandatory peer approval or document retention.

## Verify and deploy

1. Select the successful verification run for the intended main revision. Check the source and artifact inventory. Treat workflow logs and downloadable artifacts as public. Never include customer or production files. The workflow requests 14 days of retention. Preserve approved releases separately before expiry.
2. Unpack the outer run artifact in a clean directory. Confirm that `release.json` identifies the reviewed Git tree. Obtain expected digests from a trusted record separate from the working copy. Run `sha256sum -c SHA256SUMS` there. Stop on discrepancies.
3. Extract the desired source or skill archive to an empty location. Both contain a `mechanical-machine-design` directory. Keep them separate and use the matching full distribution for runtime setup.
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
