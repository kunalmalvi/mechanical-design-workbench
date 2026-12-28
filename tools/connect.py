"""Provision a fresh local runtime and emit a reviewable project MCP configuration."""

import argparse
import json
from pathlib import Path
import os
import subprocess
import sys
import venv
import re
from install_skill import NAME, install

FILES = {
    "codex": ".codex/config.toml",
    "cursor": ".cursor/mcp.json",
    "claude": ".mcp.json",
    "copilot": ".vscode/mcp.json",
}


def config(client, python, skill, workspace, approvals):
    args = [
        "-I",
        "-B",
        str(skill / "scripts/agent_server.py"),
        "--workspace",
        str(workspace),
    ]
    for p in approvals:
        if not re.fullmatch("[a-z][a-z0-9_-]{0,47}=[a-f0-9]{64}", p):
            raise ValueError("use --allow STUDY=SHA256 from a reviewed plan")
        args += ["--allow", p]
    settings = dict(command=str(python), args=args)
    if client == "codex":
        return f"[mcp_servers.{NAME}]\ncommand = {json.dumps(str(python), ensure_ascii=False)}\nargs = {json.dumps(args, ensure_ascii=False)}\ntool_timeout_sec = 660\n"
    if client in ("claude", "copilot"):
        settings["type"] = "stdio"
    return (
        json.dumps(
            {"servers" if client == "copilot" else "mcpServers": {NAME: settings}},
            indent=2,
        )
        + "\n"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--project", type=Path, required=True)
    p.add_argument("--harness", choices=FILES, required=True)
    p.add_argument("--profile", choices=["core", "engineering"], default="core")
    p.add_argument("--allow", action="append", default=[])
    p.add_argument(
        "--write-config", action="store_true", help="create a missing config only"
    )
    p.add_argument("--runtime", type=Path, help="reuse a provisioned Python executable")
    args = p.parse_args()
    root = args.project.resolve(strict=True)
    target = root / FILES[args.harness]
    if target.parent.resolve() != target.parent or target.is_symlink():
        raise ValueError("avoid redirected configuration paths")
    if args.write_config and target.exists():
        raise ValueError(
            "existing config preserved, omit --write-config and merge the printed entry"
        )
    folder = root / ".workbench"
    if folder.resolve() != folder or folder.is_symlink():
        raise ValueError("linked workspace")
    data = folder / "studies"
    if data.resolve() != data or data.is_symlink():
        raise ValueError("linked study directory")
    skill = Path(install(root, args.harness)["path"])
    data.mkdir(parents=True, exist_ok=True)
    if args.runtime is None:
        if sys.version_info[:2] != (3, 12):
            raise ValueError("launch with Python 3.12")
        env = folder / (
            "python-"
            + args.profile
            + "-"
            + json.loads((skill / "assets/runtime.json").read_text())["version"]
        )
        env.mkdir(exist_ok=False)
        venv.EnvBuilder(with_pip=True).create(env)
        py = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        lock = skill / (
            "engineering.lock" if args.profile == "engineering" else "requirements.lock"
        )
        subprocess.run(
            [
                str(py),
                "-I",
                "-m",
                "pip",
                "install",
                "--require-hashes",
                "-r",
                str(lock),
                "-r",
                str(skill / "assets/mcp.lock"),
            ],
            stdout=sys.stderr,
            check=True,
        )
        subprocess.run(
            [str(py), "-I", "-m", "pip", "check"], stdout=sys.stderr, check=True
        )
    else:
        py = args.runtime.absolute()
    subprocess.run(
        [
            str(py),
            "-I",
            "-c",
            "from mcp.server.fastmcp import FastMCP; from importlib.metadata import version; assert version('mcp')=='1.30.0'",
        ],
        check=True,
    )
    subprocess.run(
        [
            str(py),
            "-B",
            str(skill / "scripts/machine.py"),
            "doctor",
            "--profile",
            args.profile,
        ],
        check=True,
        stdout=sys.stderr,
    )
    content = config(args.harness, py, skill, data, args.allow)
    if args.write_config:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8") as f:
            f.write(content)
    print(
        json.dumps(
            dict(
                config_path=str(target),
                written=args.write_config,
                workspace=str(data),
                python=str(py),
                skill=str(skill),
            )
        ),
        file=sys.stderr,
    )
    print(content, end="")


if __name__ == "__main__":
    main()
