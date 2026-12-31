"""Exercise a real project-local stdio server through the official MCP client."""

from datetime import timedelta
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import tomllib

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from connect import config
from install_skill import install


async def exercise(project):
    workspace = project / "private workspace"
    workspace.mkdir()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import workbench as wb

    digest = wb.seed(workspace, "cooling", "thermal")["input_sha256"]
    wb.seed(workspace, "held", "thermal")
    source = workspace / "inputs/held/case.json"
    case = json.loads(source.read_text())
    case["screen"]["requirements"][0]["op"] = ">="
    source.write_text(json.dumps(case))
    held = wb.plan(workspace, "held")["input_sha256"]
    wb.seed(workspace, "fault", "cooling")
    fault_source = workspace / "inputs/fault/case.json"
    fault_case = json.loads(fault_source.read_text())
    fault_case["integrity"]["challenges"][0]["value"] = 41
    fault_source.write_text(json.dumps(fault_case))
    fault = wb.plan(workspace, "fault")["input_sha256"]
    wb.seed(workspace, "uncertain", "cooling")
    path = workspace / "inputs/uncertain/case.json"
    study = json.loads(path.read_text())
    study["objectives"][0]["uncertainty"] = dict(
        bound=0.5, basis="Exercise interval endpoints touch"
    )
    path.write_text(json.dumps(study))
    uncertain = wb.plan(workspace, "uncertain")["input_sha256"]
    wb.seed(workspace, "sled", "sled")
    sled_file = workspace / "inputs/sled/case.json"
    sled_case = json.loads(sled_file.read_text(encoding="utf-8"))
    sled_case["screen"]["analyses"][0]["case"]["samples"] = 31
    sled_file.write_text(json.dumps(sled_case), encoding="utf-8")
    sled_pin = wb.plan(workspace, "sled")["input_sha256"]
    robust = wb.seed(workspace, "robust", "robust")["input_sha256"]
    for harness in ["codex", "claude", "cursor", "copilot"]:
        skill = Path(install(project, harness)["path"])
        config_text = config(
            harness,
            sys.executable,
            skill,
            workspace,
            [
                "cooling=" + digest,
                "held=" + held,
                "fault=" + fault,
                "uncertain=" + uncertain,
                "robust=" + robust,
                "sled=" + sled_pin,
            ],
        )
        if harness == "codex":
            data = tomllib.loads(config_text)["mcp_servers"]
        else:
            data = json.loads(config_text)["servers" if harness == "copilot" else "mcpServers"]
        detail = data["mechanical-design-workbench"]
        server = StdioServerParameters(command=detail["command"], args=detail["args"], cwd=project)
        async with (
            stdio_client(server) as streams,
            ClientSession(*streams, read_timeout_seconds=timedelta(seconds=120)) as client,
        ):
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == {
                "capabilities",
                "analyze_brief",
                "plan_study",
                "run_study",
                "verify_record",
                "study_history",
                "compare_records",
            }
            assert all(t.inputSchema.get("type") == "object" and t.outputSchema for t in tools)

            async def call(tool, **values):
                print(harness, tool, flush=True)
                res = await client.call_tool(tool, values)
                assert not res.isError, str(res.content)[:500]
                return res.structuredContent

            assert (await call("capabilities"))["authorized"] == [
                "cooling",
                "fault",
                "held",
                "robust",
                "sled",
                "uncertain",
            ]
            assert (await call("analyze_brief", text="Limit temperature to at most 76 °C"))[
                "approved"
            ] is False
            text = "Compare 18 and 32 N/mm over 0.4 seconds."
            extracted = await call("analyze_brief", text=text)
            assert [v["canonical_unit"] for v in extracted["quantities"]] == ["N/mm", "N/mm", "s"]
            assert extracted["quantities"][-1]["role"] == "duration"
            linked = await call("plan_study", study="sled")
            assert linked["authorized"] and linked["status"] == "REVIEW_REQUIRED"
            assert linked["source_review"]["holds"][0]["code"] == "BRIEF_VALUE_MISMATCH"
            if harness == "codex":
                stopped = await call("run_study", study="sled", input_sha256=sled_pin)
                assert not stopped["checked"] and not (workspace / "runs/sled").exists()
            plan = await call("plan_study", study="cooling")
            assert plan["input_sha256"] == digest and plan["authorized"]
            held_plan = await call("plan_study", study="held")
            assert held_plan["status"] == "REVIEW_REQUIRED" and held_plan["authorized"]
            assert held_plan["coverage"]["holds"][0]["code"] == "REVERSED_DEMAND"
            if harness == "codex":
                rejected = await call("run_study", study="held", input_sha256=held)
                assert rejected["status"] == "REVIEW_REQUIRED" and not rejected["checked"]
                assert not (workspace / "runs/held").exists()
                disputed = await call("run_study", study="fault", input_sha256=fault)
                assert (
                    disputed["status"] == "MODEL_REVIEW_REQUIRED" and disputed["selected"] is None
                )
                evidence = await call(
                    "verify_record",
                    study="fault",
                    run_id=disputed["run_id"],
                    record_sha256=disputed["record_sha256"],
                )
                assert evidence["review"]["integrity"]["failed"] == ["hotRoom"]
                assert evidence["review"]["integrity"]["balances"] == 10
                dispute = await call("run_study", study="uncertain", input_sha256=uncertain)
                assert dispute["status"] == "MODEL_REVIEW_REQUIRED" and dispute["selected"] is None
                verified = await call(
                    "verify_record",
                    study="uncertain",
                    run_id=dispute["run_id"],
                    record_sha256=dispute["record_sha256"],
                )
                assert verified["review"]["integrity"]["ranking"]["rivals"] == ["D0004"]
                assert verified["review"]["integrity"]["failed"] == ["AMBIGUOUS_RANKING"]
                grid = await call("plan_study", study="robust")
                assert grid["coverage"]["robustness"]["candidate_loads"] == 40
                chosen = await call("run_study", study="robust", input_sha256=robust)
                replay = await call(
                    "verify_record",
                    study="robust",
                    run_id=chosen["run_id"],
                    record_sha256=chosen["record_sha256"],
                )
                assert replay["selected"] == "D0004" and not replay["review"]["holds"]
                stats = replay["review"]["integrity"]["robustness"]
                assert (
                    stats["nominal_screen_first"] == "D0003"
                    and stats["combined_failures"] == 1
                    and stats["screened"] == 40
                )
            bad = await client.call_tool("run_study", dict(study="cooling", input_sha256="f" * 64))
            assert bad.isError
            if harness == "codex":
                runs = []
                for _ in range(2):
                    r = await call("run_study", study="cooling", input_sha256=digest)
                    runs.append(r["run_id"])
                    receipt = await call(
                        "verify_record",
                        study="cooling",
                        run_id=r["run_id"],
                        record_sha256=r["record_sha256"],
                    )
                    assert (
                        receipt["pinned"]
                        and receipt["selected"] == "D0003"
                        and not receipt["review"]["holds"]
                    )
                assert len((await call("study_history", study="cooling"))["records"]) == 2
                diff = await call(
                    "compare_records", study="cooling", prior=runs[0], current=runs[1]
                )
                assert diff["case_changes"] == [] and diff["metrics"][0]["delta_actual"] == 0
            print(harness, "stdio passed", flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not disable checks")
    with tempfile.TemporaryDirectory() as project:
        asyncio.run(exercise(Path(project).resolve()))
