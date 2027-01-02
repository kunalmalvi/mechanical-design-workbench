# Use the workbench with an AI agent

An engineering agent needs access to the project files, a shell, Python and the relevant engineering tools. A chat interface with no execution environment can explain a method or prepare inputs. Require actual solver output before treating a calculation as complete.

## Ask for a controlled redesign

> Keep my existing layout unless a check fails. Show the current design first. List the dimensions you may change, their permitted increments and the evidence for the limits. Check motion throughout travel. Return the smallest permitted change that passes, the closest rejected alternative and the margin on the governing requirement. If nothing passes, show me why.

The [motion and redesign guide](../references/mechanisms.md) explains the input contract. Use `linkage` in the core workspace or `swing` in the engineering profile. Follow the saved receipt to `redesign.csv`, the per-load evidence and any playback files. Check the model assumptions before using the proposal.

## Work in this checkout

Open the repository in your coding agent. [AGENTS.md](../AGENTS.md) points to [SKILL.md](../SKILL.md). [CLAUDE.md](../CLAUDE.md) imports the same instructions. If your agent does not discover either file, explicitly ask it to read SKILL.md. Follow [installation](installation.md) to prepare the interpreter. A checkout alone does not install Python dependencies.

## Add the skill to another project

Run one installer command from a reviewed checkout or extracted **source** distribution. Replace the target with an existing project directory. On Windows use your Python 3.12 launcher and quote paths containing spaces.

| Agent | Command | Installed location inside the target |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `python3.12 tools/install_skill.py --project /path/to/project --harness codex` | `.agents/skills/mechanical-design-workbench` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `python3.12 tools/install_skill.py --project /path/to/project --harness claude` | `.claude/skills/mechanical-design-workbench` |
| Cursor | `python3.12 tools/install_skill.py --project /path/to/project --harness cursor` | `.cursor/skills/mechanical-design-workbench` |
| [GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) | `python3.12 tools/install_skill.py --project /path/to/project --harness copilot` | `.github/skills/mechanical-design-workbench` |
| Other tools using [Agent Skills](https://agentskills.io/specification) in `.agents/skills` | `python3.12 tools/install_skill.py --project /path/to/project --harness agents` | `.agents/skills/mechanical-design-workbench` |

Use one location per project where possible. For a different discovery root, extract the **skill** archive into that tool's skills directory. Keep the folder name `mechanical-design-workbench`. Remote agents need the approved files, environment and permissions inside their own workspace. A local install cannot make files appear on another computer.

The installer copies only the [listed files](../tools/skill-files.txt), including the license and both dependency locks. It makes no network calls, changes no global settings and installs no packages. It reports the absolute installation path as JSON. Repeat the command with `--check` to compare the installed files to this source copy without writing. Identical installs are left unchanged. A changed file or linked destination stops installation. To update, back up the existing skill outside the discovery path, review local changes and install into a fresh destination. Check active evidence contracts before changing versions.

## Migrate from 6.1

Stop running clients and back up the project. From this release's source directory, run the installer for the appropriate project. For example, use `python3.12 tools/install_skill.py --project /path/to/project --harness codex --migrate`. This explicit option moves the existing `mechanical-machine-design` directory, including custom files, to the unused project backup path printed in the result. It installs a clean `mechanical-design-workbench` directory. It stops on collisions and never merges customizations. Keep `.workbench-backup-*/` and `.workbench/` out of version control in the target repository.

Review old customizations separately. Update scripts, prompts and client settings to reference the new path. Retain the original release for earlier run receipts. To roll back, close the new client, move the new directory out of discovery, restore the backup to its original name and restore the old environment and settings.

## Connect the local tool server

Use a trusted local project and Python 3.12. From the full **source** checkout or extracted source ZIP, choose an existing project. No separate server account or API key is required for local tools. Your AI client may have its own service requirements.

```bash
python3.12 tools/connect.py --project /path/to/project --harness codex --write-config
```

The command installs the portable files, creates an isolated environment under `.workbench`, installs the core and MCP locks, checks the runtime and writes a new client entry. Without `--write-config` it prints the configuration for review. An existing client file is never overwritten. Use `--runtime /absolute/path/to/python` to reuse a compatible environment. Use `--profile engineering` for the engineering dependencies after provisioning native tools as described in [installation](installation.md). For a manual environment install `assets/mcp.lock` together with the chosen profile using pip hash verification.

| Option | Project settings | Format |
| --- | --- | --- |
| `codex` | `.codex/config.toml` | [Codex project MCP table](https://developers.openai.com/codex/mcp/) |
| `claude` | `.mcp.json` | [Claude Code MCP servers](https://code.claude.com/docs/en/mcp) |
| `cursor` | `.cursor/mcp.json` | [Cursor project tools](https://cursor.com/docs/context/mcp) |
| `copilot` | `.vscode/mcp.json` | [VS Code server discovery](https://code.visualstudio.com/docs/copilot/customization/mcp-servers) |

Review paths before trusting the workspace. Settings contain machine-specific absolute paths. When merging a configuration, add just the named entry to the existing table or object. Avoid duplicate servers. The server runs locally over standard input and output. It does not expose a listening port. Client discovery, trust prompts and timeouts depend on the client edition and policy. Test before using a remote workspace.

### Give the server a reviewed input

The setup output identifies the interpreter, skill directory and study workspace. In the target project, use the printed interpreter and skill paths for `PY` and `S`. With the default Codex layout in a POSIX shell, run the following commands.

```bash
PY="$PWD/.workbench/python-core-6.27.0/bin/python"
S="$PWD/.agents/skills/mechanical-design-workbench"
cd .workbench/studies
"$PY" "$S/scripts/workbench.py" seed cooling thermal
"$PY" "$S/scripts/workbench.py" plan cooling
```

On Windows the virtual environment interpreter is `Scripts/python.exe`. Inspect the case, methods and ranges before copying `input_sha256`. Add two strings to the server argument array, `"--allow"` and `"cooling=INPUT_SHA256"`, replacing the digest. Restart that project server after a change. Repeat the pair for additional reviewed studies. An incorrect startup digest stops the server. A later change to an input invalidates authorization until reviewed again. Keep executable permissions and client settings outside agent write access when using a managed host.

| Tool | Result |
| --- | --- |
| `capabilities` | Version, examples and authorized study IDs |
| `analyze_brief` | Extracted quantities, wording, method suggestions and unresolved questions |
| `plan_study` | Input digest, case coverage, methods, objectives and authorization |
| `run_study` | Preflight hold or fresh run with decision, record digest and model review findings |
| `verify_record` | Integrity and model decision check against a supplied record digest |
| `study_history` | Locally consistent runs and unverified entries |
| `compare_records` | Input, parameter and matched metric differences for one study |

For a [source-linked study](../references/workspace.md#check-a-brief-against-a-study) inspect `plan_study.brief` and `source_review`. Report the exact target and native values for each difference. The CLI `workbench.py draft STUDY` can propose values without touching inputs. The server exposes comparisons through the existing planning tool. A host-authorized digest still stops on a source hold. Never turn free text into host permissions.

For studies with [joint variations](../references/robust-design.md#combine-operating-and-manufacturing-variations), compare `coverage.robustness.candidate_loads` with the approved budget and inspect `specification` in the plan. The top-level load list names base duties. Read `review.integrity.robustness` after a solve. Compare the nominal and combined screening decisions with the selected configuration, identify the governing point and report any unresolved coverage.

Read [coverage](../references/decision-checks.md#before-a-solve) in the plan before asking for a solve. A top-level `REVIEW_REQUIRED` stops even an authorized solve. Report the IDs and messages in `coverage.holds`. Replan after correction and obtain a new host authorization for any new digest. A held request has no run ID or receipt. A completed `MODEL_REVIEW_REQUIRED` result includes a record and no selection. Retain and verify the receipt, report `review.integrity.failed`, `review.integrity.failed_candidates` and `review.integrity.ranking.rivals` and inspect [model integrity](../references/model-integrity.md). On a completed run check `details.requirement_probes.attention` and follow the [response guide](../references/decision-checks.md#inspect-a-local-response). In the final review distinguish known failures from absent ratings. Cite the governing load and separate the nominal margin from the remaining allowance-adjusted margin. A matched digest establishes which inputs were used. It cannot establish that all design limits were supplied.

The server accepts one solve at a time with a 600-second subprocess timeout. Use the direct CLI and host-level process controls for long analyses. The host must protect its own environment. The agent may read plans and history for any study in its workspace. Use one isolated workspace per project. See [workspace guidance](../references/workspace.md) for CLI commands and record semantics.

Test the integration in a core plus MCP environment with `python tools/test_protocol.py`. This launches the installed server from each generated client format using the official Python SDK, including a negative authorization check. It does not automate vendor desktop applications.

## Set up the target environment

From the target project's root, set `S` to the installation path printed by the installer. This example uses a Codex project. Select a fresh environment name if this one exists.

```bash
S="$PWD/.agents/skills/mechanical-design-workbench"
python3.12 -m venv .venv-workbench
. .venv-workbench/bin/activate
python -m pip install --require-hashes -r "$S/requirements.lock"
python -m pip check
python "$S/scripts/machine.py" doctor
python "$S/scripts/machine.py" examples
```

Tell the agent which interpreter to use if its shell starts outside the virtual environment. For assembly, finite-element and PLC examples, follow [engineering setup](installation.md#engineering) with the bundled engineering.lock in a separate environment. Check each native tool on the target computer.

## Give the agent a useful brief

Start with the decision and a deliverable. Use the skill picker or name `mechanical-design-workbench` in your request. Here is a self-contained task for the core profile.

```text
Use mechanical-design-workbench and the enclosure cooling example.
Keep the original file unchanged. Compare all five options in both environments.
First use the original temperature limit, then repeat with a 70 °C limit.
Run and verify both cases. Show the least cooling that works in each case,
what ruled out the previous option, and the margin under the hottest condition.
Return both input files and reports. Explain what still needs a physical test.
```

For a new design, give it the interfaces, maximum envelope, loads, environment, allowed materials, constraints and evidence you have. For a review, provide the revision and ask for exact drawing locations, pages or timestamps. Tell the agent where to save the work.

## Integrate with an automated runner

Use an argument array when launching Python. Keep untrusted file content out of shell commands. Write to a fresh folder and keep JSON responses and notes outside that folder. The following Python fragment runs from a project with the Codex layout after core setup.

```python
import json
from pathlib import Path
import subprocess
import sys

skill = Path(".agents/skills/mechanical-design-workbench").resolve()
cli = skill / "scripts/machine.py"
case = skill / "assets/cases/design-thermal.json"
run_folder = Path("runs/heat-01")

def invoke(action, *extra):
    process = subprocess.run(
        [sys.executable, str(cli), action, str(case), str(run_folder), "--details", *extra],
        capture_output=True, text=True, timeout=180,
    )
    if process.returncode == 6:
        review = json.loads(process.stdout)
        if review["status"] == "MODEL_REVIEW_REQUIRED":
            print("Retain the receipt", review["manifest_sha256"])
            raise SystemExit(review["integrity"]["failed"])
        raise SystemExit(review["coverage"]["holds"])
    if process.returncode not in (0, 3):
        raise RuntimeError(process.stdout or process.stderr)
    return json.loads(process.stdout)

receipt = invoke("run")
record = invoke("verify", "--sha256", receipt["manifest_sha256"])
search = record["details"]["search"]
print(search["explanation"], search["rejected_at"])
for item in search["earlier_rejections"]:
    print(item["id"], item["stage"], item["reasons"])
if record["checked"]:
    print(record["selected"], record["details"]["governing"])
else:
    print(record["status"], record["details"]["rejection_examples"])
```

This checks for changes between steps. For an independent handoff use a separately protected digest and a reviewed contract. The [command reference](../references/operations.md) explains the exit codes and summary fields. Reopen the returned artifacts and cross-check important quantities against a second calculation, measurement or trusted reference.
