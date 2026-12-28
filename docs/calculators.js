"use strict";
// Each multiplier converts the chosen display unit to the formula's working unit.
const lengthUnits = { mm: 1, cm: 10, m: 1000, in: 25.4, ft: 304.8 };
const forceUnits = { N: 1, kN: 1000, lbf: 4.4482216152605 };
const massUnits = { kg: 1, g: 0.001, lb: 0.45359237 };
const field = (label, value, units, zero = false) => ({ label, value, units, zero });
const calculators = {
  mass: {
    title: "Part mass",
    question: "How heavy is a solid rectangular piece?",
    result: "Mass",
    unit: "kg",
    inputs: [
      field("Length", 400, lengthUnits),
      field("Width", 200, lengthUnits),
      field("Thickness", 5, lengthUnits),
      field("Material density", 7850, { "kg/m³": 1, "g/cm³": 1000 }),
    ],
    compute: (l, w, t, rho) => (l * w * t * rho) / 1e9,
    equation:
      "Mass = length × width × thickness × density. Convert the volume from mm³ to m³ by dividing by 1,000,000,000.",
    limit:
      "Assumes solid stock with uniform density. Use the density for your grade. Holes, cutouts and fittings change the result.",
  },
  load: {
    title: "Weight force",
    question: "How hard does a mass pull down under gravity?",
    result: "Downward force",
    unit: "N",
    inputs: [field("Mass", 25, massUnits), field("Gravity", 9.80665, { "m/s²": 1, "ft/s²": 0.3048 })],
    compute: (m, g) => m * g,
    equation: "Force in newtons = mass in kilograms × gravitational acceleration in m/s².",
    limit:
      "The starting value is standard gravity. This is the static force only. It does not establish what a support can carry.",
  },
  torque: {
    title: "Turning effort",
    question: "How much torque does a push on a handle produce?",
    result: "Torque",
    unit: "N·m",
    inputs: [field("Force", 100, forceUnits), field("Perpendicular distance to pivot", 250, lengthUnits)],
    compute: (f, d) => (f * d) / 1000,
    equation: "Torque = force in newtons × perpendicular distance in metres.",
    limit:
      "Use the shortest distance from the pivot to the line of force. The full handle length works for a perpendicular push.",
  },
  power: {
    title: "Shaft power",
    question: "How much power passes through a spinning shaft?",
    result: "Mechanical power",
    unit: "W",
    inputs: [
      field("Torque", 10, { "N·m": 1, "N·mm": 0.001, "lbf·ft": 1.3558179483314 }),
      field("Rotational speed", 1200, { rpm: 1, "rev/s": 60 }),
    ],
    compute: (t, n) => (t * n * Math.PI) / 30,
    equation:
      "Power = torque × angular speed. Multiply revolutions per minute by 2π / 60 to get radians per second.",
    limit:
      "Use torque and speed at the same operating point. Electrical input, losses and starting demand need separate checks.",
  },
  speed: {
    title: "Travel speed",
    question: "How far does a wheel or roller travel in one second?",
    result: "Linear speed",
    unit: "m/s",
    inputs: [
      field("Rolling diameter", 100, lengthUnits),
      field("Rotational speed", 120, { rpm: 1, "rev/s": 60 }),
    ],
    compute: (d, n) => (Math.PI * d * n) / 60000,
    equation: "Speed = π × rolling diameter in metres × revolutions per second.",
    limit: "Assumes no slip. A tyre’s loaded rolling diameter can differ from its outside diameter.",
  },
  pressure: {
    title: "Pressure force",
    question: "What force does pressure produce on a circular face?",
    result: "Ideal force",
    unit: "N",
    inputs: [
      field("Pressure difference", 6, { bar: 100000, kPa: 1000, Pa: 1, MPa: 1e6, psi: 6894.757293168 }),
      field("Effective diameter", 40, lengthUnits),
    ],
    compute: (p, d) => p * Math.PI * (d / 2000) ** 2,
    equation: "Force = pressure difference in pascals × circular area in square metres.",
    limit:
      "Assumes uniform pressure on a full circle. Excludes friction, rod area and pressure losses. This estimate gives no pressure rating.",
  },
  gap: {
    title: "Fit & clearance",
    question: "How much space could remain between a hole and a pin?",
    result: "Smallest diametral gap",
    unit: "mm",
    inputs: [
      field("Hole diameter", 20.04, lengthUnits),
      field("Hole variation ±", 0.008, lengthUnits, true),
      field("Pin diameter", 20, lengthUnits),
      field("Pin variation ±", 0.006, lengthUnits, true),
    ],
    compute: (h, a, p, b) => h - p - a - b,
    extra: (h, a, p, b) => ["Largest diametral gap", h - p + a + b, "mm"],
    equation: "Smallest gap = smallest hole − largest pin. Largest gap = largest hole − smallest pin.",
    limit:
      "Negative means interference. Assumes round parts, independent limits and the same reference temperature. Check for wear, shape and expansion.",
  },
  cost: {
    title: "Batch cost",
    question: "What does each finished unit cost at this quantity?",
    result: "Cost per unit",
    unit: "currency units",
    inputs: [
      field("One-time setup", 500, { total: 1 }, true),
      field("Material per unit", 30, { each: 1 }, true),
      field("Work per unit", 10, { each: 1 }, true),
      field("Finished units", 50, { pieces: 1 }),
    ],
    compute: (s, m, l, n) => s / n + m + l,
    extra: (s, m, l, n) => ["Batch total", s + (m + l) * n, "currency units"],
    equation: "Unit cost = setup ÷ quantity + material per unit + work per unit.",
    limit:
      "Use one currency. Include scrap and overhead in your input costs if required. Excludes any expenses you leave out.",
  },
  convert: {
    title: "Convert units",
    question: "What is the same measurement in another unit?",
    result: "Converted value",
    groups: {
      Length: lengthUnits,
      Mass: massUnits,
      Force: forceUnits,
      Pressure: { bar: 100000, kPa: 1000, Pa: 1, MPa: 1e6, psi: 6894.757293168 },
      Power: { W: 1, kW: 1000, "hp (mechanical)": 745.69987158227 },
      Temperature: { "°C": 1, "°F": 1, K: 1 },
    },
    equation:
      "Convert through the common base unit. Temperatures include both the scale factor and zero offset.",
    limit:
      "Temperature means an absolute reading, not a temperature difference. Use mass for kg or lb and force for N or lbf.",
  },
};
function numberOf(value) {
  const v = String(value).trim();
  if (!/^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(v) || !Number.isFinite(Number(v)))
    throw RangeError("Enter a number in each required field.");
  if (Number(v) === 0 && /[1-9]/.test(v.split(/e/i)[0])) throw RangeError("Value is too small to represent.");
  return Number(v);
}
function displayValue(n) {
  if (!Number.isFinite(n)) throw RangeError("Result is outside the calculator range.");
  return Number(n.toPrecision(8)).toString();
}
function convertUnits(group, value, from, to) {
  const units = calculators.convert.groups[group],
    v = numberOf(value);
  if (!units || !Object.hasOwn(units, from) || !Object.hasOwn(units, to))
    throw RangeError("Choose matching units.");
  if (group === "Temperature") {
    if (v < { K: 0, "°C": -273.15, "°F": -459.67 }[from])
      throw RangeError("Enter a temperature at or above absolute zero.");
    const c = from === "K" ? v - 273.15 : from === "°F" ? ((v - 32) * 5) / 9 : v;
    const result = to === "K" ? c + 273.15 : to === "°F" ? (c * 9) / 5 + 32 : c;
    return Math.abs(result) < 1e-12 ? 0 : result;
  }
  return (v * units[from]) / units[to];
}
function calculate(key, fields) {
  const def = calculators[key];
  const values = def.inputs.map(({ label, units, zero }, i) => {
    const [amount, unit] = fields[i];
    const v = numberOf(amount);
    if (!Object.hasOwn(units, unit)) throw RangeError("Unknown unit.");
    if (v < 0 || (!zero && v === 0))
      throw RangeError(label + " must be " + (zero ? "zero or greater." : "greater than zero."));
    if (unit === "pieces" && !Number.isSafeInteger(v))
      throw RangeError("Enter a whole number of finished units.");
    const raw = v * units[unit];
    if (raw > 1e14 || (raw > 0 && raw < 1e-10))
      throw RangeError("Choose a value within the calculator range.");
    return raw;
  });
  if (key === "gap" && (values[0] <= values[1] || values[2] <= values[3]))
    throw RangeError("Variation must be smaller than its diameter.");
  let result = def.compute(...values);
  const extra = def.extra?.(...values);
  // Round-off at a shared tolerance boundary is not a physical interference.
  if (key === "gap") {
    const tol = Number.EPSILON * Math.max(...values) * 4;
    if (Math.abs(result) < tol) result = 0;
    if (Math.abs(extra[1]) < tol) extra[1] = 0;
  }
  return { result, extra };
}
// Limits are mandatory. Only the designated priority is optimized. Never score missing data as zero.
function compareOptions(names, rows, priority) {
  if (
    names.length < 2 ||
    names.some((n) => !n.trim()) ||
    new Set(names.map((n) => n.trim().toLowerCase())).size !== names.length
  )
    throw RangeError("Give each option a different name.");
  if (!rows[priority] || rows.some((r) => !r.label.trim() || !["min", "max"].includes(r.sense)))
    throw RangeError("Name each measurement and select one priority.");
  const reasons = names.map(() => []);
  const data = rows.map((row) => {
    const limit = String(row.limit).trim() === "" ? null : numberOf(row.limit);
    return names.map((name, i) => {
      const v = numberOf(row.values[i]);
      if (limit !== null && (row.sense === "min" ? v > limit : v < limit)) reasons[i].push(row.label);
      return v;
    });
  });
  const available = data[priority].filter((v, i) => !reasons[i].length);
  const best = rows[priority].sense === "min" ? Math.min(...available) : Math.max(...available);
  const leaders = names.filter((n, i) => !reasons[i].length && data[priority][i] === best);
  return { leaders, reasons };
}
if (typeof module !== "undefined")
  module.exports = { calculators, calculate, convertUnits, compareOptions, displayValue };
