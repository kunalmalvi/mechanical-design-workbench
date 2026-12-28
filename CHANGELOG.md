# Change history

## Unreleased

- Redesigned the public workspace and README. Added guided briefs, local drafts, calculators, comparison by mandatory limits and a searchable handbook.
- The website changes apply to the live site and main branch. Existing engineering models, release archives and study records are unchanged.

## 6.2.0

- Renamed the portable skill, installed directories and software archives to `mechanical-design-workbench`. The installer can preserve the 6.1 directory in a separate backup.
- Added a local MCP server with explicit solve permissions, four project configuration formats and hash-locked dependency setup.
- Added English brief extraction, case planning, independent checks, revision comparisons and an HTML review record. Solver decisions and open review actions remain separate.
- Added a manufacturing example that checks the selected STEP against a dimensioned part specification, with a cut profile, parts costs, tolerances and failure review.
- Added interactive browser examples, cross-platform protocol tests and signed build provenance. Keep historical runs with their original software. The implementation inventory changes with this release.

## 6.1.0

- Added repository instructions and a project-local installer for coding agents. The portable skill includes both dependency locks.
- Added optional `--details` output to design runs and verification. Reports include the selected parameters, governing loads, margins, rejection examples and artifact locations.
- Added tests for project installation, preserving customizations, evidence failures, tied loads and infeasible designs.
- Existing design verification binds the complete script inventory. Preserve historical runs with the matching software and issue new contracts for studies repeated on 6.1.

## 6.0.0

- Added a design CLI with runtime diagnosis and separate outcomes for infeasibility, execution errors and invalid evidence.
- Added independently checkable run receipts, input and implementation inventories, atomic completion manifests and stricter JSON handling.
- Added single-writer protection, a blocking project check and detection of added or missing run files.
- Added structural study validation, versioned dependencies, explicit test coverage by profile, documentation checks and reproducible archives.
- Fixed an incorrect handoff when a minimum was compared with the stored maximum across loads. Earlier selected metric decisions require a fresh review.
- Fixed revision audits for nested projects with shared inputs. The review report now shows objective units and direction.
- Format 2 manifests are required for verification. Retain older records with their original software and follow [migration](docs/release.md).

## 5.0.0

Introduced general multi-load design exploration, assembly and exchange checks, downstream verification, revision comparisons, measurement audits and eight example studies.
