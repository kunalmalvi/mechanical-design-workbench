"""Deterministic operation models for the serial routing adapter. Units in field names."""

from fractions import Fraction
from math import ceil, pi, radians, tan

from caseio import check, fields, scalar
from dfx_common import fraction, nn

ROTARY = "rpm max_rpm max_input_kW max_torque_Nm efficiency tool_life_s tool_price tool_change_s"
QUALITY = "error_mm ra_um"
CHIP = (
    ROTARY
    + " "
    + QUALITY
    + " kc_MPa peak_factor speed_m_min max_feed_mm_min approach_mm"
)
METHODS = {
    "mill": CHIP + " cutter_mm teeth feed_mm_tooth stepover_mm max_depth_mm return_s",
    "turn": CHIP + " feed_mm_rev passes max_depth_mm return_s",
    "drill": CHIP
    + " feed_mm_rev point_deg breakthrough_mm retract_mm_min flute_mm thrust_N max_thrust_N",
    "tap": ROTARY
    + " return_rpm torque_Nm max_feed_mm_min lead_turns approach_mm breakthrough_mm usable_mm reverse_s pilot_mm",
    "grind": ROTARY
    + " "
    + QUALITY
    + " wheel_mm wheel_width_mm max_wheel_m_s infeed_mm_s specific_J_mm3 max_removal_mm3_s spark_s",
    "cut_bend": "cut_mm_min pierce_s bend_s die_mm force_factor min_radius_mm min_leg_mm max_blank_mm max_width_mm max_thickness_mm max_press_kN angle_error_deg",
    "weld": "current_A voltage_V travel_mm_min efficiency deposition_ratio max_deposit_kg_h max_current_A filler_per_kg shrink_mm start_s",
}
TARGET = "tolerance_mm gauge_mm ra_limit_um ra_gauge_um"
FEATURES = {
    "face": ({"mill"}, TARGET + " length_mm width_mm stock_mm"),
    "outside": ({"turn", "grind"}, TARGET + " start_mm diameter_mm length_mm"),
    "drill": ({"drill"}, TARGET + " diameter_mm thickness_mm holes"),
    "tap": ({"tap"}, "pilot major_mm pitch_mm"),
    "sheet": (
        {"cut_bend"},
        "leg_a_mm leg_b_mm width_mm inner_mm angle_deg thickness_mm uts_MPa k_factor max_angle_error_deg",
    ),
    "fillet": (
        {"weld"},
        "leg_mm length_mm seams heat_kJ_mm before_mm desired_mm density_kg_m3",
    ),
}
INTERVALS = {"speed_m_min", "pilot_mm", "heat_kJ_mm", "shrink_mm", "desired_mm"}
ZERO_OK = {
    "gauge_mm",
    "ra_gauge_um",
    "error_mm",
    "ra_um",
    "tool_price",
    "tool_change_s",
    "approach_mm",
    "return_s",
    "breakthrough_mm",
    "reverse_s",
    "spark_s",
    "pierce_s",
    "angle_error_deg",
    "filler_per_kg",
    "start_s",
}


def integer(x, hi=10**6):
    check(1 <= scalar(x) <= hi and int(x) == x, "positive whole quantity required")
    return int(x)


def validate(values):
    for k, x in values.items():
        if k in INTERVALS:
            check(
                isinstance(x, list)
                and len(x) == 2
                and 0 <= scalar(x[0]) <= scalar(x[1]),
                "invalid interval " + k,
            )
            if k not in {"shrink_mm", "heat_kJ_mm"}:
                scalar(x[0], 0)
        elif k in {"holes", "passes", "seams", "teeth"}:
            integer(x)
        elif k in {"efficiency", "deposition_ratio"}:
            fraction(x)
        elif k == "k_factor":
            check(0 <= scalar(x) <= 1, "neutral axis outside sheet")
        elif k in {"point_deg", "angle_deg"}:
            scalar(x, 0, 180)
        elif k == "peak_factor":
            check(scalar(x) >= 1, "peak factor below one")
        elif k in ZERO_OK:
            nn(x)
        elif k != "pilot":
            scalar(x, 0)


def interval(gate, key, low, high, limits, unit):
    gate(key + "_min", low, limits[0], unit, True)
    gate(key + "_max", high, limits[1], unit)


def spindle(o, gate, rpm, torque):
    power = torque * pi * rpm / 30000 / o["efficiency"]
    gate("rpm", rpm, o["max_rpm"], "rpm")
    gate("torque", torque, o["max_torque_Nm"], "N*m")
    gate("drive_input", power, o["max_input_kW"], "kW")
    return dict(torque_Nm=torque, input_kW=power)


def chip(kind, s, o, gate):
    n = o["rpm"]
    lead = o["approach_mm"]
    extra = 0
    if kind == "mill":
        d = small = o["cutter_mm"]
        feed = n * o["teeth"] * o["feed_mm_tooth"]
        w, h = s["width_mm"], s["stock_mm"]
        gate("stepover", o["stepover_mm"], d, "mm")
        lanes = ceil(Fraction(str(w)) / Fraction(str(o["stepover_mm"])))
        levels = ceil(Fraction(str(h)) / Fraction(str(o["max_depth_mm"])))
        integer(lanes * levels)
        # Equal tracks and cuts. Bound peak engagement with the full lane width.
        ae, ap = w / lanes, h / levels
        moves = lanes * levels
        path = (s["length_mm"] + d + lead) * moves
        volume = w * h * s["length_mm"]
        q = ae * ap * feed / 60
        extra = moves * o["return_s"]
        facts = dict(
            lanes=lanes, levels=levels, width_per_cut_mm=ae, radial_or_axial_depth_mm=ap
        )
    elif kind == "turn":
        d, small = s["start_mm"], s["diameter_mm"]
        check(d > small, "outside operation requires positive stock")
        feed = n * o["feed_mm_rev"]
        moves = integer(o["passes"])
        extra = moves * o["return_s"]
        ap = float((Fraction(str(d)) - Fraction(str(small))) / (2 * moves))
        gate("radial_depth", ap, o["max_depth_mm"], "mm")
        path = (s["length_mm"] + lead) * moves
        volume = pi * (d - small) * (d + small) * s["length_mm"] / 4
        # Largest cutting diameter bounds tangential torque on all radial passes.
        q = pi * d * ap * feed / 60
        facts = dict(radial_or_axial_depth_mm=ap)
    else:
        d = small = s["diameter_mm"]
        feed = n * o["feed_mm_rev"]
        moves = integer(s["holes"])
        point = d / 2 / tan(radians(o["point_deg"]) / 2)
        reach = s["thickness_mm"] + point + o["breakthrough_mm"]
        gate("flute_length", reach, o["flute_mm"], "mm")
        gate("thrust", o["thrust_N"], o["max_thrust_N"], "N")
        path = (reach + lead) * moves
        extra = 60 * path / o["retract_mm_min"]
        volume = pi * d * d / 4 * s["thickness_mm"] * moves
        q = pi * d * d / 4 * feed / 60
        facts = dict(point_mm=point, reach_mm=reach, thrust_N=o["thrust_N"])
    interval(
        gate,
        "cutting_speed",
        pi * small * n / 1000,
        pi * d * n / 1000,
        o["speed_m_min"],
        "m/min",
    )
    gate("feed", feed, o["max_feed_mm_min"], "mm/min")
    # 1 MPa = 1 N/mm². N mm/s divided by 1e6 gives kW.
    kw = o["kc_MPa"] * q * o["peak_factor"] / 1e6
    torque = kw * 30000 / (pi * n)
    facts.update(spindle(o, gate, n, torque))
    facts.update(
        moves=moves,
        cut_path_mm=path,
        feed_mm_min=feed,
        volume_mm3=volume,
        removal_mm3_s=q,
        equivalent_force_N=2000 * torque / d,
    )
    active = 60 * path / feed
    return active, extra, active / moves, facts


def grind(s, o, gate):
    start, end = s["start_mm"], s["diameter_mm"]
    check(start > end, "outside operation requires positive stock")
    length = s["length_mm"]
    speed = pi * o["wheel_mm"] * o["rpm"] / 60000
    gate("wheel_speed", speed, o["max_wheel_m_s"], "m/s")
    gate("wheel_width", length, o["wheel_width_mm"], "mm")
    q = pi * start * length * o["infeed_mm_s"]
    gate("removal_rate", q, o["max_removal_mm3_s"], "mm^3/s")
    force = q * o["specific_J_mm3"] / speed
    facts = spindle(o, gate, o["rpm"], force * o["wheel_mm"] / 2000)
    facts.update(
        wheel_m_s=speed,
        removal_mm3_s=q,
        volume_mm3=pi * length * (start - end) * (start + end) / 4,
        equivalent_force_N=force,
    )
    active = (start - end) / (2 * o["infeed_mm_s"]) + o["spark_s"]
    return active, 0, active, facts


def tap(s, o, gate, pilot):
    p = pilot["spec"]
    # Use the drill's bounded physical error, plus its measurement allowance.
    reserve = Fraction(str(pilot["option"]["error_mm"])) + Fraction(str(p["gauge_mm"]))
    diameter = Fraction(str(p["diameter_mm"]))
    lo, hi = float(diameter - reserve), float(diameter + reserve)
    check(s["pitch_mm"] < s["major_mm"], "pitch must be smaller than diameter")
    check(
        0 < o["pilot_mm"][0] <= o["pilot_mm"][1] < s["major_mm"],
        "pilot band outside thread",
    )
    interval(gate, "pilot", lo, hi, o["pilot_mm"], "mm")
    pitch = s["pitch_mm"]
    reach = p["thickness_mm"] + pitch * o["lead_turns"] + o["breakthrough_mm"]
    gate("thread_reach", reach, o["usable_mm"], "mm")
    fastest = max(o["rpm"], o["return_rpm"])
    gate("feed", pitch * fastest, o["max_feed_mm_min"], "mm/min")
    facts = spindle(o, gate, fastest, o["torque_Nm"])
    moves = integer(p["holes"])
    path = reach + o["approach_mm"]
    active = 60 * path / pitch * (1 / o["rpm"] + 1 / o["return_rpm"])
    facts.update(
        moves=moves,
        cut_path_mm=path * moves,
        reach_mm=reach,
        feed_mm_min=pitch * o["rpm"],
        reverse_mm_min=pitch * o["return_rpm"],
        pilot_min_mm=lo,
        pilot_max_mm=hi,
    )
    return active * moves, o["reverse_s"] * moves, active, facts


def sheet(s, o, gate):
    t = s["thickness_mm"]
    width = s["width_mm"]
    arc = radians(s["angle_deg"]) * (s["inner_mm"] + s["k_factor"] * t)
    blank = s["leg_a_mm"] + s["leg_b_mm"] + arc
    path = 2 * (blank + width)
    force = o["force_factor"] * s["uts_MPa"] * width * t * t / (1000 * o["die_mm"])
    gate("thickness", t, o["max_thickness_mm"], "mm")
    gate("press_force", force, o["max_press_kN"], "kN")
    gate("bend_radius", s["inner_mm"], o["min_radius_mm"], "mm", True)
    gate("short_leg", min(s["leg_a_mm"], s["leg_b_mm"]), o["min_leg_mm"], "mm", True)
    gate("flat_length", blank, o["max_blank_mm"], "mm")
    gate("flat_width", width, o["max_width_mm"], "mm")
    gate("angle_error", o["angle_error_deg"], s["max_angle_error_deg"], "deg")
    facts = dict(allowance_mm=arc, blank_mm=blank, cut_path_mm=path, press_kN=force)
    return 60 * path / o["cut_mm_min"], o["pierce_s"] + o["bend_s"], 0, facts


def weld(s, o, gate):
    n = integer(s["seams"])
    length = s["length_mm"] * n
    speed = o["travel_mm_min"]
    active = 60 * length / speed
    heat = o["current_A"] * o["voltage_V"] * o["efficiency"] * 0.06 / speed
    interval(gate, "heat", heat, heat, s["heat_kJ_mm"], "kJ/mm")
    gate("current", o["current_A"], o["max_current_A"], "A")
    volume = s["leg_mm"] ** 2 * length / 2
    deposit = volume * s["density_kg_m3"] * 1e-9
    rate = 3600 * deposit / active
    gate("deposit_rate", rate, o["max_deposit_kg_h"], "kg/h")
    a, b = o["shrink_mm"]
    check(b < s["before_mm"], "nonphysical shrinkage")
    lo, hi = [float(Fraction(str(s["before_mm"])) - Fraction(str(x))) for x in (b, a)]
    interval(gate, "after_weld", lo, hi, s["desired_mm"], "mm")
    facts = dict(
        heat_kJ_mm=heat,
        deposit_kg_h=rate,
        deposit_kg=deposit,
        filler_kg=deposit / o["deposition_ratio"],
        after_min_mm=lo,
        after_max_mm=hi,
        weld_path_mm=length,
    )
    return active, n * o["start_s"], 0, facts


def evaluate(stage, option, gate, prior):
    kind = stage["kind"]
    method = option["method"]
    check(
        kind in FEATURES and method in FEATURES[kind][0],
        "operation cannot make this feature",
    )
    s = stage["spec"]
    fields(s, FEATURES[kind][1])
    fields(option, "id method basis shop " + METHODS[method])
    o = {k: option[k] for k in METHODS[method].split()}
    validate(s)
    validate(o)
    if "tolerance_mm" in s:
        for key, bound, gauge, limit, u in (
            ("dimension", "error_mm", "gauge_mm", "tolerance_mm", "mm"),
            ("finish", "ra_um", "ra_gauge_um", "ra_limit_um", "um"),
        ):
            guarded = float(Fraction(str(o[bound])) + Fraction(str(s[gauge])))
            gate(key, guarded, s[limit], u)
    if method in {"mill", "turn", "drill"}:
        active, extra, longest, facts = chip(method, s, o, gate)
    elif method == "tap":
        key = s["pilot"]
        check(
            key in stage["after"] and prior[key]["kind"] == "drill",
            "tap requires an earlier drilled group",
        )
        active, extra, longest, facts = tap(s, o, gate, prior[key])
    elif method == "grind":
        active, extra, longest, facts = grind(s, o, gate)
    elif method == "cut_bend":
        active, extra, longest, facts = sheet(s, o, gate)
    else:
        active, extra, longest, facts = weld(s, o, gate)
    tools = tool_time = variable = 0
    if "tool_life_s" in o:
        gate("continuous_cut", longest, o["tool_life_s"], "s")
        tools = active / o["tool_life_s"]
        tool_time = tools * o["tool_change_s"]
        variable = tools * o["tool_price"]
    if method == "weld":
        variable = facts["filler_kg"] * o["filler_per_kg"]
    scalar(active, 0)
    facts.update(
        active_s=active,
        auxiliary_s=extra,
        tool_change_s=tool_time,
        tool_equivalents=tools,
        variable_consumables=variable,
    )
    for v in facts.values():
        scalar(v)
    return facts
