"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { calculators, calculate, convertUnits, compareOptions, displayValue } = require("../docs/calculators");
const {
  topics,
  tasks,
  suggestTask,
  suggestTopics,
  makeBrief,
  encodeDraft,
  readDraft,
} = require("../docs/workspace");

function near(actual, expected) {
  assert.ok(
    Math.abs(actual - expected) <= Math.max(1, Math.abs(expected)) * 1e-10,
    [actual, expected].join(" vs "),
  );
}
const examples = {
  mass: 3.14,
  load: 245.16625,
  torque: 25,
  power: 1256.6370614359173,
  speed: 0.6283185307179586,
  pressure: 753.98223686155,
  gap: 0.026,
  cost: 50,
};
for (const [key, def] of Object.entries(calculators)) {
  if (key === "convert") continue;
  const fields = def.inputs.map((i) => [i.value, Object.keys(i.units)[0]]);
  near(calculate(key, fields).result, examples[key]);
  fields.forEach(([v, unit], i) => {
    for (const value of ["", " ", "Infinity", "1,2", "NaN", "0x01", "1e900", "1e-999", "-1"]) {
      const invalid = fields.slice();
      invalid[i] = [value, unit];
      assert.throws(() => calculate(key, invalid), RangeError);
    }
    for (const [name, scale] of Object.entries(def.inputs[i].units)) {
      const changed = fields.slice();
      changed[i] = [(v * def.inputs[i].units[unit]) / scale, name];
      near(calculate(key, changed).result, examples[key]);
    }
  });
}
near(
  calculate("torque", [
    [1, "lbf"],
    [1, "ft"],
  ]).result,
  1.3558179483314,
);
const fit = (a, b, c, d) =>
  calculate(
    "gap",
    [a, b, c, d].map((v) => [v, "mm"]),
  );
near(fit(20.04, 0.008, 20, 0.006).extra[1], 0.054);
assert.equal(fit(20.02, 0.01, 20, 0.01).result, 0);
assert(fit(19.99, 0, 20, 0).result < 0);
assert.throws(() => fit(1, 1, 20, 0), RangeError);
assert.throws(
  () =>
    calculate("cost", [
      [0, "total"],
      [1, "each"],
      [2, "each"],
      [0.5, "pieces"],
    ]),
  RangeError,
);
assert.throws(
  () =>
    calculate("load", [
      [1, "kg"],
      [9, "kg"],
    ]),
  RangeError,
);
near(convertUnits("Length", 1, "in", "mm"), 25.4);
near(convertUnits("Temperature", 32, "°F", "K"), 273.15);
near(convertUnits("Temperature", -40, "°F", "°C"), -40);
near(convertUnits("Temperature", 373.15, "K", "°F"), 212);
assert.throws(() => convertUnits("Temperature", -460, "°F", "K"), RangeError);
assert.throws(() => convertUnits("Force", 1, "kg", "N"), RangeError);
assert.throws(() => displayValue(Infinity), RangeError);
for (const [group, units] of Object.entries(calculators.convert.groups)) {
  for (const from of Object.keys(units))
    for (const to of Object.keys(units)) {
      near(convertUnits(group, convertUnits(group, 345, from, to), to, from), 345);
    }
}

const rows = [
  { label: "Cost", sense: "min", limit: "", values: [9, 12, 12] },
  { label: "Life", sense: "max", limit: 10, values: [8, 10, 11] },
];
const names = ["A", "B", "C"];
assert.deepEqual(compareOptions(names, rows, 0).leaders, ["B", "C"]);
assert.deepEqual(compareOptions(names, rows, 1).leaders, ["C"]);
rows[0].limit = 11;
assert.deepEqual(compareOptions(names, rows, 0).leaders, []);
rows[0].values[0] = "";
assert.throws(() => compareOptions(names, rows, 0), RangeError);
rows[0].values[0] = 0;
assert.throws(() => compareOptions(["A", "a ", "B"], rows, 1), RangeError);
assert.throws(() => compareOptions(names, rows, 3), RangeError);

for (const [key, t] of Object.entries(tasks)) assert.equal(suggestTask(t.sample), key);
assert.deepEqual(suggestTopics("An unfamiliar challenge"), []);
const idea = "Why does my pump vibrate under load and get hot?";
const selected = suggestTopics(idea);
assert.deepEqual(
  selected.map((t) => t.name),
  ["Strength & vibration", "Heat & cooling", "Air & liquids"],
);
const project = {
  task: "fix",
  selected,
  idea,
  answers: { [tasks.fix.ask]: "Cold at the start", unused: "exclude me" },
  notes: ["25 N·m"],
  technical: false,
};
const encoded = encodeDraft(project);
assert(!encoded.includes("exclude me"));
assert.equal(makeBrief(readDraft(encoded)), makeBrief(project));
for (const phrase of ["25 N·m", "Open question", "Cold at the start", idea, selected[0].plain])
  assert.ok(makeBrief(project).includes(phrase));
assert.ok(makeBrief({ ...project, technical: true }).includes(selected[0].detail));
for (const overwrite of [
  { format: "v0" },
  { task: "__proto__" },
  { topics: ["unknown"] },
  { answers: [1] },
  { notes: [{}] },
  { idea: 4 },
]) {
  assert.throws(() => readDraft(JSON.stringify({ ...JSON.parse(encoded), ...overwrite })), RangeError);
}
for (const item of topics) assert.ok(fs.statSync(path.resolve(__dirname, "..", item.file)).isFile());
const html = fs.readFileSync(path.join(__dirname, "../docs/index.html"), "utf8");
const ids = [...html.matchAll(/\sid="([^"]+)"/g)].map((m) => m[1]);
assert.equal(ids.length, new Set(ids).size);
const resources = [...html.matchAll(/(?:src|href)="([^"#]+)"/g)]
  .map((m) => m[1].split("?")[0])
  .filter((s) => !s.startsWith("https://"));
for (const item of [
  ...resources,
  ...Object.keys(tasks).map((k) => "media/" + k + ".webp"),
  ...Array.from({ length: 11 }, (_, i) => "media/drive-" + i + ".webp"),
]) {
  assert.ok(fs.statSync(path.join(__dirname, "../docs", item)).size > 0);
}
console.log("Workspace calculations, comparisons, briefs, draft validation and local assets passed.");

const { parsePlayback, poseAt, projection } = require("../docs/motion");
for (const [file, radius, gap] of [["before", 60, 0], ["after", 68, 3.469768]]) {
  const source = fs.readFileSync(path.join(__dirname, "../docs/media/swing-" + file + ".html"), "utf8");
  const { parts, motion } = parsePlayback(source);
  assert.equal(parts.length, 3);
  for (const part of parts) {
    const { path: outline, area } = projection(part);
    assert.ok(outline.length > 100 && !outline.includes("NaN"));
    // The study uses constant-section extrusions. Compare the projected triangles with the solid.
    const z = part.xyz.filter((_, i) => i % 3 === 2);
    assert.ok(Math.abs(area * (Math.max(...z) - Math.min(...z)) / part.volume - 1) < 0.001);
  }
  const post = parts.find((part) => part.id === "Post");
  const x = post.xyz.filter((_, i) => i % 3 === 0);
  assert.ok(Math.abs((Math.min(...x) + Math.max(...x)) / 2 - radius / Math.sqrt(2)) < 0.01);
  assert.equal(poseAt(motion, 0).angle, 0);
  assert.ok(Math.abs(poseAt(motion, 1.5).angle - 45) < 1e-8);
  assert.ok(Math.abs(poseAt(motion, 3).angle - 90) < 1e-8);
  assert.equal(poseAt(motion, 1.5).segment.status, gap ? "CLEAR" : "VIOLATION");
  assert.ok(Math.abs(motion.closest.sample_min_mm - gap) < 1e-6);
  assert.ok(Math.abs(poseAt(motion, motion.closest.sample_time_s).angle - motion.closest.sample_time_s * 30) < 1e-9);
  if (gap) assert.ok(motion.bound > motion.limit && motion.bound < gap);
}
assert.throws(() => parsePlayback("<script>throw Error()</script>"));
console.log("Projected STEP areas, clearance results and motion controls passed.");
