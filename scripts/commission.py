"""Offline compiled ST commissioning matrix for the modeled hydraulic axis."""

import csv, re
from twin import solve as simulate
from caseio import fields, check, count, scalar, run, dump
from dfx_common import rows, unique, output


def solve(c, out, base):
    fields(c, "plant scenarios peak_limit_Pa")
    peak = scalar(c["peak_limit_Pa"], 0)
    plant = c["plant"]
    check(
        not {"injections", "expected_alarm"}.intersection(plant), "separate fault cases from plant"
    )
    seen = set()
    report = []
    nominal = False
    for case in rows(c["scenarios"]):
        fields(case, "id injections expected_alarm", "alarm_window")
        name = unique(case["id"], seen)
        check(re.fullmatch("[a-zA-Z][a-zA-Z0-9_-]*", name), "invalid scenario name")
        inject = case["injections"]
        alarm = count(case["expected_alarm"], 0, 32767)
        check(
            bool(alarm) == ("alarm_window" in case), "specify alarm window only for expected alarms"
        )
        if not inject and not alarm:
            nominal = True
        folder = out / name
        folder.mkdir()
        config = dict(plant, injections=inject, expected_alarm=alarm)
        dump(folder / "parameters.json", config)
        r = simulate(config, folder, base)
        dump(folder / "result.json", r)
        with (folder / "hmi.csv").open(encoding="utf-8-sig") as f:
            data = list(csv.DictReader(f))
        flag = [i for i, row in enumerate(data) if int(row["AlarmCode"])]
        clean = not flag
        first = flag[0] if flag else None
        if alarm:
            lo, hi = [count(s, 0, len(data) - 1) for s in case["alarm_window"]]
            check(hi >= lo, "alarm window order")
            clean = (
                first is not None
                and lo <= first <= hi
                and all(int(row["AlarmCode"]) == alarm for row in data[first:])
            )
        trip = min(
            [
                len(data),
                *flag,
                *[v for k, v in inject.items() if k in ("stop", "device_fault", "drop_permit")],
            ]
        )
        off = all(not int(row["Cmd_Supply"]) and not int(row["Cmd_Vent"]) for row in data[trip:])
        passed = clean and off and not r["verification_failures"] and r["peak_pressure_Pa"] <= peak
        report.append(
            dict(
                id=name,
                expected=alarm,
                actual=r["alarm"],
                first_alarm_scan=first,
                alarm_trace_ok=clean,
                outputs_off_after_trip=off,
                peak_Pa=r["peak_pressure_Pa"],
                passed=passed,
            )
        )
    check(nominal, "include a nominal control run")
    output(out, "scenarios.csv", report)
    return dict(
        scenarios=report,
        verification_failures=sum(not item["passed"] for item in report),
        scope="Host ST process-control model only. Output commands do not establish actuator standstill, safety performance or target PLC timing.",
    )


if __name__ == "__main__":
    run(solve)
