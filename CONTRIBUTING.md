# Contributing

Provide a focused change and a test that fails before the fix. Use synthetic or approved fixtures with units, origin and validity limits. Keep customer drawings, workplace recordings, credentials, proprietary libraries and generated outputs outside commits.

## Development loop

1. Branch from the current main revision. Identify the affected calculation, interface or acceptance decision.
2. Follow [installation](docs/installation.md) in separate environments. Reproduce the baseline and capture the smallest useful counterexample.
3. For numerical work state the equation or source, independent expected value, units and tolerance. Include limiting, invalid and infeasible cases. Explain the effect on historical decisions.
4. Register newly discovered test IDs in [the test plan](tools/test-plan.txt). Use `both` for tests that run on both profiles and `engineering` for those requiring the full stack. Review every change to coverage.
5. Run `python tools/suite.py core` and `python tools/suite.py engineering` in their respective environments. Run the checks below in a third clean environment.
6. Update the affected guide, [change history](CHANGELOG.md) and migration procedure. Request a domain review when engineering decisions may change.

```bash
python3.12 -m venv .venv-check
. .venv-check/bin/activate
python -m pip install --require-hashes -r tools/requirements.lock
python -m pip check
python -m ruff check --select E9,F821,F822,F823 scripts tests tools
python tools/check_repository.py
```

## Dependencies and interfaces

Maintain direct pins in `requirements.txt`, `engineering.in` and `tools/requirements.in`. Recompile with a reviewed version of uv on Python 3.12. Check every lock change, package provenance and redistribution terms. Keep [runtime.json](assets/runtime.json) synchronized with both runtime profiles.

```bash
uv pip compile --python-version 3.12 --no-header --no-annotate --generate-hashes requirements.txt -o requirements.lock
uv pip compile --python-version 3.12 --no-header --no-annotate --generate-hashes engineering.in -o engineering.lock
uv pip compile --python-version 3.12 --no-header --no-annotate --generate-hashes tools/requirements.in -o tools/requirements.lock
```

See [architecture](docs/architecture.md) for adapters and [release and recovery](docs/release.md) for packaging. Keep optional libraries out of core imports. Review workflow action commits and external checksums when updating them. Report sensitive issues through [the private process](SECURITY.md).

## Open-source contributions

Use [issues](https://github.com/kunalmalvi/mechanical-design-workbench/issues) for reproducible defects or proposed studies. To submit a change, fork the repository, create a branch and open a pull request against main. Use the [review checklist](.github/pull_request_template.md). Share only material you have permission to contribute under the [project license](LICENSE). Cite sources for reference values and keep third-party notices intact.

## Portable agent distribution

Update the file list when adding or removing a skill resource. Stage only reviewed files, then regenerate the inventory from tracked paths in a POSIX shell.

```bash
git ls-files -- SKILL.md LICENSE requirements.lock engineering.lock agents assets references scripts | LC_ALL=C sort > tools/skill-files.txt
```

Inspect the diff. The installer and archive builder use this inventory to keep personal working files out of project copies. See [agent integration](docs/agents.md) for an end-to-end exercise.

## Integration checks

In a Python 3.12 environment with the core and MCP locks, run `python tools/test_protocol.py` for project installation and tool exchange. Use `node tools/test_studies.js` for the three browser examples and the workspace checks. It also runs `tools/test_workspace.js` for units, boundaries, decision rules, draft validation and assets. For interface changes, [serve the site locally](docs/workspace.md#run-the-site-locally) and check a narrow phone, keyboard navigation, reduced motion, draft export and reimport, invalid inputs and infeasible comparisons. The documentation site publishes static files from `docs/`. Keep its numerical assumptions and defaults aligned with the example inputs. Rebuild the optional MCP lock with `uv pip compile --universal --python-version 3.12 --no-header --no-annotate --generate-hashes -c requirements.lock assets/mcp.in -o assets/mcp.lock`. Review changes and exercise Windows, macOS and Linux before publishing.
