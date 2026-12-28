# Change history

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
