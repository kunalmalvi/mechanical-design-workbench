# Use the workbench with an AI agent

An engineering agent needs access to the project files, a shell, Python and the relevant engineering tools. A chat interface with no execution environment can explain a method or prepare inputs. Require actual solver output before treating a calculation as complete.

## Work in this checkout

Open the repository in your coding agent. [AGENTS.md](../AGENTS.md) points to [SKILL.md](../SKILL.md). [CLAUDE.md](../CLAUDE.md) imports the same instructions. If your agent does not discover either file, explicitly ask it to read SKILL.md. Follow [installation](installation.md) to prepare the interpreter. A checkout alone does not install Python dependencies.

## Add the skill to another project

Run one installer command from a reviewed checkout or extracted **source** distribution. Replace the target with an existing project directory. On Windows use your Python 3.12 launcher and quote paths containing spaces.

| Agent | Command | Installed location inside the target |
| --- | --- | --- |
| [Codex](https://developers.openai.com/codex/skills/) | `python3.12 tools/install_skill.py --project /path/to/project --harness codex` | `.agents/skills/mechanical-machine-design` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `python3.12 tools/install_skill.py --project /path/to/project --harness claude` | `.claude/skills/mechanical-machine-design` |
| [GitHub Copilot](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) | `python3.12 tools/install_skill.py --project /path/to/project --harness copilot` | `.github/skills/mechanical-machine-design` |
| Other tools using [Agent Skills](https://agentskills.io/specification) in `.agents/skills` | `python3.12 tools/install_skill.py --project /path/to/project --harness agents` | `.agents/skills/mechanical-machine-design` |

Use one location per project where possible. For a different discovery root, extract the **skill** archive into that tool's skills directory. Keep the folder name `mechanical-machine-design`. Remote agents need the approved files, environment and permissions inside their own workspace. A local install cannot make files appear on another computer.

The installer copies only the [listed files](../tools/skill-files.txt), including the license and both dependency locks. It makes no network calls, changes no global settings and installs no packages. It reports the absolute installation path as JSON. Repeat the command with `--check` to compare the installed files to this source copy without writing. Identical installs are left unchanged. A changed file or linked destination stops installation. To update, back up the existing skill outside the discovery path, review local changes and install into a fresh destination. Check active evidence contracts before changing versions.

## Set up the target environment

From the target project's root, set `S` to the installation path printed by the installer. This example uses a Codex project. Select a fresh environment name if this one exists.

```bash
S="$PWD/.agents/skills/mechanical-machine-design"
python3.12 -m venv .venv-workbench
. .venv-workbench/bin/activate
python -m pip install --require-hashes -r "$S/requirements.lock"
python -m pip check
python "$S/scripts/machine.py" doctor
python "$S/scripts/machine.py" examples
```

Tell the agent which interpreter to use if its shell starts outside the virtual environment. For assembly, finite-element and PLC examples, follow [engineering setup](installation.md#engineering) with the bundled engineering.lock in a separate environment. Check each native tool on the target computer.

## Give the agent a useful brief

Start with the decision and a deliverable. Use the skill picker or name `mechanical-machine-design` in your request. Here is a self-contained task for the core profile.

```text
Use mechanical-machine-design and the enclosure cooling example.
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

skill = Path(".agents/skills/mechanical-machine-design").resolve()
cli = skill / "scripts/machine.py"
case = skill / "assets/cases/design-thermal.json"
run_folder = Path("runs/heat-01")

def invoke(action, *extra):
    process = subprocess.run(
        [sys.executable, str(cli), action, str(case), str(run_folder), "--details", *extra],
        capture_output=True, text=True, timeout=180,
    )
    if process.returncode not in (0, 3):
        raise RuntimeError(process.stdout or process.stderr)
    return json.loads(process.stdout)

receipt = invoke("run")
record = invoke("verify", "--sha256", receipt["manifest_sha256"])
if record["checked"]:
    print(record["selected"], record["details"]["governing"])
else:
    print(record["status"], record["details"]["rejection_examples"])
```

This checks for changes between steps. For an independent handoff use a separately protected digest and a reviewed contract. The [command reference](../references/operations.md) explains the exit codes and summary fields. Reopen the returned artifacts and cross-check important quantities against a second calculation, measurement or trusted reference.
