"""Finite-batch SimPy flow shop with explicit resources, rejection and bounded rework."""

from caseio import fields, scalar, count, check, run
from dfx_common import rows, txt, nn, unique, output
import random, math


def solve(c, out, base):
    """Estimate lead time, utilization and completed yield for one defined serial route."""
    import simpy

    fields(c, "units interval_s route seed replications basis")
    txt(c["basis"])
    seen = set()
    units = count(c["units"], 1, 100000)
    nr = count(c["replications"], 1, 1000)
    interval = nn(c["interval_s"])
    route = rows(c["route"])
    seed = count(c["seed"], 0, 2**32 - 1)
    for op in route:
        fields(op, "id machines cycle_s reject_probability rework_limit")
        unique(op["id"], seen)
        count(op["machines"], 1, 10000)
        count(op["rework_limit"], 0, 100)
        a, b, d = map(scalar, op["cycle_s"])
        check(0 < a <= b <= d, "supply min, mode, max service seconds")
        check(0 <= scalar(op["reject_probability"]) <= 1, "reject probability")
    check(
        units * nr * sum(op["rework_limit"] + 1 for op in route) <= 2000000,
        "split large replication sets",
    )
    results = []
    stations = []
    for rep in range(nr):
        env = simpy.Environment()
        rng = random.Random(seed + rep)
        resources = [simpy.Resource(env, capacity=op["machines"]) for op in route]
        busy = [0.0] * len(route)
        wait = busy.copy()
        jobs = []

        def job(i):
            yield env.timeout(i * interval)
            start = env.now
            for j, op in enumerate(route):
                for attempt in range(1 + op["rework_limit"]):
                    queued = env.now
                    with resources[j].request() as req:
                        yield req
                        wait[j] += env.now - queued
                        low, mode, high = op["cycle_s"]
                        duration = rng.triangular(low, high, mode)
                        busy[j] += duration
                        yield env.timeout(duration)
                    if rng.random() >= op["reject_probability"]:
                        break
                else:
                    jobs.append((False, env.now - start))
                    return
            jobs.append((True, env.now - start))

        for i in range(units):
            env.process(job(i))
        env.run()
        check(len(jobs) == units, "unfinished units")
        good = [time for ok, time in jobs if ok]
        results.append(
            dict(
                replication=rep,
                good=len(good),
                scrapped=units - len(good),
                elapsed_s=env.now,
                accepted_per_h=len(good) * 3600 / env.now,
                mean_good_lead_s=math.fsum(good) / len(good) if good else None,
            )
        )
        for j, op in enumerate(route):
            stations.append(
                dict(
                    replication=rep,
                    id=op["id"],
                    busy_s=busy[j],
                    queue_wait_s=wait[j],
                    utilization=busy[j] / (op["machines"] * env.now),
                )
            )
    output(out, "batches.csv", results)
    output(out, "stations.csv", stations)
    return dict(
        mean_accepted_per_h=math.fsum(v["accepted_per_h"] for v in results) / nr,
        yield_fraction=sum(v["good"] for v in results) / (nr * units),
        replications=nr,
        scope="Finite batch including startup and drain. FIFO, unbounded buffers, independent repeat failures, no shared operator, setup or shift breaks.",
    )


if __name__ == "__main__":
    run(solve)
