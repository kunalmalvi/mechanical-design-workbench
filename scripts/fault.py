"""Exact small Boolean fault trees, series reliability allocations and Arrhenius time conversion."""

import itertools, math
from caseio import fields, check, run, scalar
from dfx_common import txt, output, rows


def solve(c, out, base):
    """Independent basic events, repeated references share a single Boolean state."""
    fields(c, "basis", "events tree target weights acceleration")
    txt(c["basis"])
    result = {}
    if "tree" in c or "events" in c:
        p = c["events"]
        check(isinstance(p, dict) and 1 <= len(p) <= 16, "use 1 to 16 distinct events")
        for k, v in p.items():
            txt(k)
            check(0 <= scalar(v) <= 1, "probability outside [0,1]")
        used = set()

        def compile_gate(node):
            if isinstance(node, str):
                check(node in p, "unknown event")
                used.add(node)
                return lambda active: node in active
            check(isinstance(node, dict) and len(node) == 1, "use a single AND or OR")
            op, children = next(iter(node.items()))
            check(op in ("and", "or") and len(rows(children)) >= 2, "unsupported gate")
            funcs = [compile_gate(ch) for ch in children]
            func = all if op == "and" else any
            return lambda active: func(fn(active) for fn in funcs)

        evaluate = compile_gate(c["tree"])
        check(used == set(p), "unused events")
        terms = []
        cuts = []
        names = list(p)
        outcomes = set()
        for size in range(1, len(p) + 1):
            for selected in itertools.combinations(names, size):
                active = frozenset(selected)
                if not evaluate(active):
                    continue
                terms.append(math.prod(v if k in active else 1 - v for k, v in p.items()))
                if not any((active - {k}) in outcomes for k in active):
                    cuts.append(list(selected))
                outcomes.add(active)
        result.update(top_event_probability=math.fsum(terms), minimal_cut_sets=cuts)
        output(out, "cut_sets.csv", [dict(order=len(cs), events=" | ".join(cs)) for cs in cuts])
    if "target" in c or "weights" in c:
        target = scalar(c["target"], 0, 1)
        weights = c["weights"]
        check(isinstance(weights, dict) and weights, "supply series allocation weights")
        s = math.fsum(scalar(x, 0) for x in weights.values())
        result["series_targets"] = {k: target ** (w / s) for k, w in weights.items()}
    if "acceleration" in c:
        a = c["acceleration"]
        fields(a, "activation_eV use_C test_C test_h mechanism")
        txt(a["mechanism"])
        use = scalar(a["use_C"], -273.15) + 273.15
        test = scalar(a["test_C"], -273.15) + 273.15
        check(test > use, "elevated test temperature required")
        factor = math.exp(scalar(a["activation_eV"], 0) / 8.617333262e-5 * (1 / use - 1 / test))
        result.update(acceleration_factor=factor, equivalent_h=scalar(a["test_h"], 0) * factor)
    check(result, "empty study")
    return dict(
        result,
        scope="Independent event IDs over the same exposure. Model common causes explicitly. Allocation uses logarithmic weights. Confirm unchanged failure mechanism and activation energy before using equivalent time.",
    )


if __name__ == "__main__":
    run(solve)
