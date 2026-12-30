"use strict";
const $ = (id) => document.getElementById(id);
const make = (tag, text, cls) => {
  const e = document.createElement(tag);
  if (text !== undefined) e.textContent = text;
  if (cls) e.className = cls;
  return e;
};
const iconPaths = {
  git: "M12 .8C5.6.8.5 6 .5 12.4c0 5.1 3.3 9.45 7.9 10.98.57.1.78-.24.78-.55v-2.18c-3.22.7-3.89-1.36-3.89-1.36-.52-1.34-1.27-1.69-1.27-1.69-1.05-.72.08-.71.08-.71 1.16.08 1.77 1.19 1.77 1.19 1.03 1.77 2.7 1.26 3.37.97.1-.75.4-1.26.73-1.55-2.56-.29-5.25-1.29-5.25-5.72 0-1.27.45-2.3 1.19-3.11-.12-.29-.52-1.47.11-3.06 0 0 .97-.31 3.18 1.19a11 11 0 0 1 5.78 0c2.2-1.5 3.17-1.19 3.17-1.19.63 1.59.23 2.77.11 3.06.75.81 1.19 1.84 1.19 3.11 0 4.44-2.7 5.42-5.27 5.7.42.36.79 1.07.79 2.15v3.19c0 .31.21.65.8.54A11.55 11.55 0 0 0 12 .8Z",
  arrow: "M4 12h16m-6-6 6 6-6 6",
  diagonal: "M5 19 19 5M6 5h13v13",
  download: "M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  shuffle: "M3 6h2c6 0 8 12 14 12h2m-3-3 3 3-3 3M3 18h2c2 0 3-1 5-4m4-5q2-3 5-3h2m-3-3 3 3-3 3",
  lock: "M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 15v2",
  x: "M5 5l14 14M19 5 5 19",
  info: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 11v6m0-10v.3",
  play: "M6 4l14 8-14 8Z",
  refresh: "M4 4v6h6M4 10a8.5 8.5 0 1 1 1 7",
  calculator: "M5 2h14v20H5zM8 6h8v3H8zM8 13h.3m3.7 0h.3m3.7 0h.3M8 17h.3m3.7 0h.3m3.7 0h.3",
  compare: "M3 6h15l-3-3m3 3-3 3M21 18H6l3 3m-3-3 3-3",
  tune: "M4 6h10m4 0h2M4 12h2m4 0h10M4 18h9m4 0h3M14 4v4h4V4zM6 10v4h4v-4zM13 16v4h4v-4z",
  copy: "M9 9h12v12H9zM15 6V3H3v12h3",
};
function icon(key, node = make("i")) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  const path = document.createElementNS(svg.namespaceURI, "path");
  path.setAttribute("d", iconPaths[key]);
  svg.append(path);
  node.setAttribute("aria-hidden", "true");
  node.append(svg);
  return node;
}
document.querySelectorAll("[data-icon]").forEach((e) => icon(e.dataset.icon, e));
document.querySelectorAll("[data-doc]").forEach((e) => (e.href = repoURL + "/blob/main/" + e.dataset.doc));
const link = (text, href) => Object.assign(make("a", text), { href });
const option = (label, value) => new Option(label, value);
const guideURL = (path) => repoURL + "/blob/main/" + path;
function save(name, text, json = false) {
  const url = URL.createObjectURL(
    new Blob([text + "\n"], { type: json ? "application/json" : "text/plain;charset=utf-8" }),
  );
  const a = link("Save", url);
  a.download = name + (json ? ".json" : ".txt");
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function navigate() {
  let id = location.hash.slice(1);
  if (id === "main") return;
  if (["design", "check", "fix"].includes(id)) {
    $("task").value = id;
    chosen = true;
    renderPlan();
    id = "plan";
  }
  const page = document.querySelector(
    ".page#" +
      (["plan", "calculators", "lab", "motion", "compare", "guides", "install"].includes(id) ? id : "workspace"),
  );
  for (const p of document.querySelectorAll(".page")) p.hidden = p !== page;
  if (page.id === "motion") showMotion($("revised").getAttribute("aria-pressed") === "true");
  else leaveMotion();
  const navId = { plan: "workspace", lab: "calculators", motion: "calculators" }[page.id] || page.id;
  for (const a of document.querySelectorAll("nav a")) {
    if (a.hash === "#" + navId) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  }
  document.title =
    (page.id === "workspace" ? "" : page.querySelector("h1").textContent + " · ") +
    "Mechanical Design Workbench";
  window.scrollTo(0, 0);
  if (id) $("main").focus({ preventScroll: true });
}
window.addEventListener("hashchange", navigate);
const agentCommand = () =>
  ($("command").textContent =
    'python3.12 tools/connect.py --project "/path/to/project" --harness ' +
    $("agent").value +
    " --write-config");
$("agent").onchange = agentCommand;
agentCommand();

// The frames use one orthographic camera and the same components at eleven separations.
const partButtons = [...document.querySelectorAll(".part")];
const tip = document.querySelector(".tip");
const parts = [
  [
    "Ring gear",
    "The large outer ring has teeth on the inside. The smaller gears roll against them. Which parts are held or driven determines the speed and direction.",
  ],
  [
    "Planet gears",
    "These three gears sit between a central gear and the ring. They share the load and can travel around the centre together.",
  ],
  [
    "Front plate",
    "The front plate closes the housing and locates the shaft support. The outer screws hold the assembly together.",
  ],
  [
    "A planetary gearbox",
    "Move the slider to bring the parts together. In the exploded view, select a label to explore the parts. This illustration shows how a gearbox fits together. It is independent of your project and is for explanation only.",
  ],
];
function hideTip() {
  tip.hidden = true;
  [...partButtons, $("about")].forEach((b) => b.setAttribute("aria-expanded", "false"));
}
[...partButtons, $("about")].forEach(
  (b, i) =>
    (b.onclick = () => {
      const close = b.getAttribute("aria-expanded") === "true";
      hideTip();
      if (close) return;
      b.setAttribute("aria-expanded", "true");
      tip.hidden = false;
      tip.querySelector("strong").textContent = parts[i][0];
      tip.querySelector("p").textContent = parts[i][1];
    }),
);
$("tipclose").onclick = hideTip;
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") hideTip();
});
hideTip();
const slider = $("separation");
let sequence = 0;
function setFrame(v) {
  hideTip();
  slider.value = v;
  $("drive").src = "media/drive-" + v + ".webp";
  $("drive").alt = (v === 0 ? "Assembled" : "Exploded") + " view of a planetary gearbox";
  slider.setAttribute("aria-valuetext", v * 10 + " percent separated");
  document.querySelector(".labels").hidden = v !== 10;
  $("play").querySelector("span").textContent = v > 0 ? "Assemble" : "Explode";
}
slider.oninput = () => {
  sequence++;
  setFrame(slider.valueAsNumber);
};
$("play").onclick = async () => {
  const id = ++sequence,
    from = slider.valueAsNumber,
    target = from ? 0 : 10;
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
    setFrame(target);
    return;
  }
  const frames = Array.from(
    { length: Math.abs(target - from) },
    (_, i) => from + Math.sign(target - from) * (i + 1),
  );
  const images = frames.map((v) => {
    const img = new Image();
    img.src = "media/drive-" + v + ".webp";
    return img.decode().catch(() => {});
  });
  for (const i of frames.keys()) {
    await images[i];
    if (id !== sequence) return;
    setFrame(frames[i]);
    await new Promise((done) => setTimeout(done, 60));
  }
};
setFrame(10);

// Keep answers keyed by question, even if the user temporarily removes a topic.
const project = { selected: [], answers: Object.create(null), notes: [] };
let exampleIndex = 0,
  chosen = false,
  autoSuggest = true;
function hasWork() {
  return !!(
    $("idea").value.trim() ||
    $("brief").value.trim() ||
    project.notes.length ||
    Object.values(project.answers).some(Boolean)
  );
}
function clearPlan() {
  project.notes = [];
  project.answers = Object.create(null);
  project.selected = [];
  $("task").value = "design";
  $("brief").value = $("idea").value = "";
  chosen = false;
  autoSuggest = true;
  renderPlan();
}
$("fresh").onclick = () => {
  if (hasWork() && !confirm("Start a new project and clear this plan? Save a draft first to keep it."))
    return;
  clearPlan();
  $("brief").focus();
};
$("saveDraft").onclick = () => {
  const body = encodeDraft({
    ...project,
    task: $("task").value,
    technical: $("level").value === "detail",
    idea: $("brief").value,
  });
  if (new Blob([body]).size > 1000000 || project.notes.length > 100) {
    alert(
      "Drafts can hold up to 1 MB and 100 attachments. Save a text plan or remove attached calculations.",
    );
    return;
  }
  save("workbench-plan", body, true);
};
$("open").onclick = () => $("import").click();
$("import").onchange = async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  $("import-error").textContent = "";
  try {
    if (file.size > 1000000) throw Error();
    const draft = readDraft(await file.text());
    if (
      hasWork() &&
      !confirm("Replace this plan with the selected draft? Save your current draft first to keep it.")
    )
      return;
    project.notes = draft.notes;
    project.selected = draft.selected;
    project.answers = draft.answers;
    $("idea").value = $("brief").value = draft.idea;
    $("task").value = draft.task;
    $("level").value = draft.technical ? "detail" : "plain";
    chosen = true;
    autoSuggest = false;
    renderPlan();
    location.hash = "plan";
    $("feedback").textContent = "Draft opened. Review imported text before giving it to an agent.";
  } catch {
    $("import-error").textContent =
      "Choose a Workbench draft (.json) up to 1 MB. The current plan is unchanged.";
  }
};
$("jump").onclick = () => {
  $("summary").focus();
  $("summary").scrollIntoView({ block: "start" });
};
$("example").onclick = () => {
  if (hasWork() && (chosen || !Object.values(tasks).some((t) => t.sample === $("idea").value))) {
    if (!confirm("Start an example and clear the current plan? Save a draft first to keep it.")) return;
    clearPlan();
  }
  const values = Object.values(tasks);
  $("idea").value = values[exampleIndex++ % values.length].sample;
  $("idea").focus();
};
for (const [key, task] of Object.entries(tasks)) {
  const card = make("button");
  card.append(
    Object.assign(make("img"), { src: "media/" + key + ".webp", alt: "", width: 106, height: 106 }),
    icon("diagonal"),
    make("strong", task.name),
    make("span", task.cue),
  );
  $("tasks").append(card);
  card.onclick = () => (key === "compare" ? (location.hash = "compare") : startPlan(key));
  $("task").append(option(task.name, key));
}
function startPlan(intent) {
  const idea = $("idea").value.trim();
  if (idea !== $("brief").value.trim() || !chosen) {
    autoSuggest = true;
    project.selected = suggestTopics(idea);
    $("task").value = suggestTask(idea);
  }
  chosen = true;
  if (intent) $("task").value = intent;
  $("brief").value = idea;
  renderPlan();
  location.hash = "plan";
  if (!idea) setTimeout(() => $("brief").focus({ preventScroll: true }), 10);
}
$("start").onsubmit = (e) => {
  e.preventDefault();
  startPlan();
};
$("idea").onkeydown = (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key === "Enter") $("start").requestSubmit();
};
const selectedTask = () => tasks[$("task").value];
function exportBrief() {
  $("feedback").textContent = "";
  const empty = !$("brief").value.trim();
  $("download").disabled = $("copy").disabled = empty;
  $("preview").value = empty
    ? "Describe your project to create a brief."
    : makeBrief({
        ...project,
        idea: $("brief").value,
        task: $("task").value,
        technical: $("level").value === "detail",
      });
  if (empty) $("feedback").textContent = "Describe the project to enable copy and save.";
}
function renderPlan() {
  const task = selectedTask();
  $("brief").placeholder = task.sample;
  $("chips").replaceChildren();
  topics.forEach((topic) => {
    const active = project.selected.includes(topic);
    const b = make("button", (active ? "✓ " : "") + topic.name);
    b.setAttribute("aria-pressed", active);
    b.onclick = () => {
      autoSuggest = false;
      project.selected = active ? project.selected.filter((t) => t !== topic) : [...project.selected, topic];
      renderPlan();
      $("chips").children[topics.indexOf(topic)].focus({ preventScroll: true });
    };
    $("chips").append(b);
  });
  $("questions").replaceChildren();
  draftQuestions($("task").value, project.selected).forEach((q, i) => {
    const label = make("label", q),
      field = make("textarea");
    label.htmlFor = field.id = "q-" + i;
    field.rows = 2;
    field.maxLength = 2000;
    field.value = project.answers[q] || "";
    field.placeholder = "Optional";
    field.oninput = () => {
      project.answers[q] = field.value;
      exportBrief();
    };
    $("questions").append(label, field);
  });
  $("steps").replaceChildren();
  $("related").replaceChildren();
  function step(name, body, topic) {
    const li = make("li");
    li.append(make("strong", name), make("p", body));
    if (topic) {
      li.append(link("Read guide ↗", guideURL(topic.file)));
      if (topic.tool && !$("related").querySelector('[data-calc="' + topic.tool + '"]')) {
        const a = link(calculators[topic.tool].title + " →", "#calculators");
        a.dataset.calc = topic.tool;
        a.onclick = () => openCalc(topic.tool);
        $("related").append(a);
      }
      if (topic.study !== undefined) {
        const a = link("Cooling example →", "#lab");
        a.onclick = () => document.querySelectorAll("#switch button")[topic.study].click();
        $("related").append(a);
      }
    }
    $("steps").append(li);
  }
  step(task.name, task.step);
  if (!project.selected.length)
    step(
      "Choose the checks",
      "Choose any relevant topics above. For an unfamiliar problem, start with what goes in, what should come out and what could go wrong.",
    );
  for (const t of project.selected) step(t.name, t[$("level").value], t);
  step(
    "Check the evidence",
    "Identify risks. Check a key result a second way and decide what needs a physical test and qualified review.",
  );
  if ($("task").value === "compare") $("related").prepend(link("Open comparison →", "#compare"));
  $("notes").replaceChildren();
  project.notes.forEach((note, i) => {
    const item = make("div"),
      b = make("button", "Remove", "bare link");
    b.onclick = () => {
      project.notes.splice(i, 1);
      renderPlan();
    };
    item.append(make("span", note), b);
    $("notes").append(item);
  });
  exportBrief();
}
$("task").onchange = renderPlan;
$("level").onchange = renderPlan;
$("brief").oninput = () => {
  chosen = true;
  $("idea").value = $("brief").value;
  if (autoSuggest) {
    const suggested = suggestTopics($("brief").value);
    if (suggested.length !== project.selected.length || suggested.some((t, i) => t !== project.selected[i])) {
      project.selected = suggested;
      renderPlan();
      return;
    }
  }
  exportBrief();
};
$("rescan").onclick = () => {
  autoSuggest = true;
  project.selected = suggestTopics($("brief").value);
  renderPlan();
};
$("download").onclick = () => save("project-plan", $("preview").value);
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("preview").value);
    $("feedback").textContent = "Brief copied. Paste it into your AI agent.";
  } catch {
    $("preview").parentElement.open = true;
    $("preview").select();
    $("feedback").textContent = "Select Copy in your browser to copy the highlighted brief.";
  }
};
function addNote(note, intent, topic) {
  if (!project.notes.includes(note)) project.notes.push(note);
  if (!$("brief").value.trim() && !$("idea").value.trim()) {
    $("idea").value =
      intent === "compare"
        ? "Compare these options. Identify the trade-offs and missing requirements."
        : "Review this calculation and check whether its assumptions apply.";
  }
  startPlan(chosen ? undefined : intent);
  if (topic && !project.selected.includes(topic)) {
    project.selected.push(topic);
    renderPlan();
  }
}
renderPlan();

// Calculators remember edits until the page is closed or reloaded.
const calcDrafts = {};
let currentCalc, calcText;
function addField(parent, key, label, control) {
  const l = make("label", label);
  l.htmlFor = control.id = key;
  parent.append(l, control);
  return control;
}
function selector(labels, value) {
  const s = make("select");
  for (const [key, name] of Object.entries(labels)) s.append(option(name, key));
  s.value = value;
  return s;
}
const selectValues = (values, value) => selector(Object.fromEntries(values.map((v) => [v, v])), value);
function numInput(v) {
  return Object.assign(make("input"), {
    type: "text",
    value: v,
    inputMode: "decimal",
    maxLength: 30,
    autocomplete: "off",
  });
}
function sensitivity(key, values, control) {
  const what = $("whatif"),
    def = calculators[key];
  what.hidden = true;
  what.replaceChildren();
  if (key === "gap" || key === "convert" || !calcText || numberOf(values[0][0]) <= 0) return;
  const [amount, unit] = values[0];
  const data = [];
  for (const factor of [0.5, 0.75, 1, 1.25, 1.5]) {
    const v = factor === 1 ? amount : displayValue(numberOf(amount) * factor);
    try {
      data.push([v, calculate(key, [[v, unit], ...values.slice(1)]).result]);
    } catch {
      return;
    }
  }
  const high = Math.max(...data.map((d) => d[1]));
  if (high <= 0) return;
  what.append(
    make("h3", "What if you change " + def.inputs[0].label.toLowerCase() + "?"),
    make("p", "Pick a row to try it. Other inputs stay fixed."),
  );
  for (const [i, [v, n]] of data.entries()) {
    const btn = make("button", undefined, "scenario"),
      track = make("span"),
      bar = make("span");
    bar.style.width = (n / high) * 100 + "%";
    track.append(bar);
    btn.append(make("span", v + " " + unit), track, make("span", displayValue(n) + " " + def.unit));
    btn.setAttribute("aria-pressed", i === 2);
    btn.onclick = () => {
      control.value = v;
      control.dispatchEvent(new Event("input"));
      control.focus({ preventScroll: true });
    };
    what.append(btn);
  }
  what.hidden = false;
}
function openCalc(key) {
  $("whatif").hidden = true;
  currentCalc = key;
  const def = calculators[key],
    parent = $("fields");
  for (const b of $("calc-menu").children) b.setAttribute("aria-pressed", b.dataset.key === key);
  $("equation").textContent = def.equation;
  $("limits").textContent = def.limit;
  $("calc-question").textContent = def.question;
  $("result-name").textContent = def.result;
  parent.replaceChildren();
  if (key === "convert") {
    const groups = def.groups;
    const [g, v, a, b] = calcDrafts[key] || ["Length", 1, "in", "mm"];
    const group = addField(parent, "quantity", "Measurement", selectValues(Object.keys(groups), g));
    group.onchange = () => {
      const u = Object.keys(groups[group.value]);
      calcDrafts[key] = [group.value, $("amount").value, u[0], u[1]];
      openCalc(key);
      $("quantity").focus();
    };
    const val = addField(parent, "amount", "Value", numInput(v));
    const from = addField(parent, "from", "From", selectValues(Object.keys(groups[g]), a));
    const to = addField(parent, "to", "To", selectValues(Object.keys(groups[g]), b));
    const swap = make("button", "Swap units", "bare link");
    swap.onclick = () => {
      [from.value, to.value] = [to.value, from.value];
      update();
    };
    parent.append(swap);
    function update() {
      calcDrafts[key] = [g, val.value, from.value, to.value];
      answer(() => ({ result: convertUnits(g, val.value, from.value, to.value) }), to.value, [
        g + " · " + val.value + " " + from.value,
      ]);
    }
    val.oninput = from.onchange = to.onchange = update;
    update();
  } else {
    const fields = def.inputs.map(({ label, value, units }, i) => {
      const options = Object.keys(units);
      const row = make("div", undefined, "unit");
      const [num, u] = calcDrafts[key]?.[i] || [value, options[0]];
      const control = numInput(num);
      control.id = "quantity-" + i;
      const l = make("label", label);
      l.htmlFor = control.id;
      const unit = selectValues(options, u);
      unit.setAttribute("aria-label", label + " unit");
      row.append(control, options.length === 1 ? make("span", u) : unit);
      parent.append(l, row);
      control.oninput = unit.onchange = update;
      return { control, unit, label };
    });
    function update() {
      const values = fields.map(({ control, unit }) => [control.value, unit.value]);
      calcDrafts[key] = values;
      answer(
        () => calculate(key, values),
        def.unit,
        fields.map((f, i) => f.label + " — " + values[i].join(" ")),
      );
      sensitivity(key, values, fields[0].control);
    }
    update();
  }
  function answer(calc, unit, inputs) {
    try {
      const { result, extra } = calc();
      const output = displayValue(result) + " " + unit;
      const more = extra ? extra[0] + " · " + displayValue(extra[1]) + " " + extra[2] : "";
      $("answer").textContent = output;
      $("extra").textContent = more;
      calcText = [def.title, ...inputs, def.result + " — " + output, more, def.equation, def.limit]
        .filter(Boolean)
        .join("\n");
    } catch (e) {
      $("answer").textContent = e.message;
      $("extra").textContent = "";
      calcText = "";
    }
    $("answer").classList.toggle("invalid", !calcText);
    $("addCalc").disabled = $("saveCalc").disabled = !calcText;
  }
}
for (const [key, def] of Object.entries(calculators)) {
  const b = make("button", def.title);
  b.onclick = () => openCalc(key);
  b.dataset.key = key;
  $("calc-menu").append(b);
}
$("clearCalc").onclick = () => {
  delete calcDrafts[currentCalc];
  openCalc(currentCalc);
};
$("saveCalc").onclick = () => save("calculation", calcText);
$("addCalc").onclick = () =>
  addNote(
    calcText,
    "check",
    topics.find((t) => t.tool === currentCalc),
  );
openCalc("mass");

// Option comparison. Never infer units or add values with different dimensions.
let names, metrics, priority, compareText;
const blankMetric = () => ({ label: "", sense: "min", limit: "", values: names.map(() => "") });
function resetTable(empty) {
  names = ["Option A", "Option B"];
  priority = 0;
  metrics = empty
    ? [blankMetric()]
    : [
        { label: "Price", sense: "min", limit: "", values: ["140", "160"] },
        { label: "Mass (kg)", sense: "min", limit: "5", values: ["6", "4"] },
        { label: "Life (years)", sense: "max", limit: "3", values: ["4", "5"] },
      ];
  renderTable();
}
function compareResult() {
  const el = $("winner");
  $("breakdown").replaceChildren();
  try {
    const { leaders, reasons } = compareOptions(names, metrics, priority);
    el.textContent = !leaders.length
      ? "No option meets every limit"
      : (leaders.length > 1 ? "Tied on " : "Leading on ") +
        metrics[priority].label +
        " — " +
        leaders.join(", ");
    const result = names.map(
      (name, i) =>
        name +
        " — " +
        (reasons[i].length
          ? "Outside limit for " + reasons[i].join(", ")
          : "Eligible under the entered limits"),
    );
    result.forEach((line) => $("breakdown").append(make("p", line)));
    const data = metrics.map(({ label, sense, limit, values }, i) =>
      [
        (priority === i ? "Priority · " : "") + label,
        sense === "min" ? "Lower preferred" : "Higher preferred",
        limit.trim() ? (sense === "min" ? "At most " : "At least ") + limit : "No limit",
        ...values.map((v, j) => names[j] + " = " + v),
      ].join(" | "),
    );
    compareText = [
      ...data,
      el.textContent,
      ...result,
      "Only the stated criteria were compared. Unlisted requirements still need review.",
    ].join("\n");
  } catch (e) {
    el.textContent = e.message;
    compareText = "";
  }
  el.classList.toggle("invalid", !compareText);
  $("addCompare").disabled = $("saveCompare").disabled = !compareText;
}
function renderTable() {
  const container = $("comparison");
  container.replaceChildren();
  const row = make("div", undefined, "compareRow names");
  row.style.setProperty("--options", names.length);
  container.append(row);
  const remove = (text, action) => {
    const b = make("button", "", "bare");
    b.append(icon("x"));
    b.setAttribute("aria-label", text);
    b.onclick = action;
    return b;
  };
  names.forEach((name, i) => {
    const box = make("div"),
      input = Object.assign(make("input"), { value: name, maxLength: 48 });
    addField(box, "name" + i, "Option " + (i + 1), input);
    if (names.length > 2)
      box.append(
        remove("Remove option " + (i + 1), () => {
          names.splice(i, 1);
          metrics.forEach((m) => m.values.splice(i, 1));
          renderTable();
        }),
      );
    input.oninput = () => {
      names[i] = input.value;
      document
        .querySelectorAll('[data-name="' + i + '"]')
        .forEach((l) => (l.textContent = names[i] || "Option " + (i + 1)));
      compareResult();
    };
    row.append(box);
  });
  metrics.forEach((metric, j) => {
    const r = make("div", undefined, "compareRow");
    r.style.setProperty("--count", names.length + 4);
    container.append(r);
    const cell = (id, label, control, change) => {
      const div = make("div");
      addField(div, id + "-" + j, label, control);
      r.append(div);
      control.oninput = () => {
        change(control.value);
        compareResult();
      };
      return div;
    };
    cell(
      "metric",
      "Measure + unit",
      Object.assign(make("input"), { value: metric.label, maxLength: 50 }),
      (v) => (metric.label = v),
    );
    cell("sense", "Prefer", selector({ min: "Lower", max: "Higher" }, metric.sense), (v) => {
      metric.sense = v;
      $("limit-" + j).labels[0].textContent = v === "min" ? "Maximum" : "Minimum";
    });
    cell(
      "limit",
      metric.sense === "min" ? "Maximum" : "Minimum",
      Object.assign(numInput(metric.limit), { placeholder: "Optional" }),
      (v) => (metric.limit = v),
    );
    names.forEach((name, i) => {
      const div = cell(
        "value" + i,
        name || "Option " + (i + 1),
        numInput(metric.values[i]),
        (v) => (metric.values[i] = v),
      );
      div.firstChild.dataset.name = i;
    });
    const box = make("div"),
      choose = make("label", undefined, "selectFirst");
    const radio = Object.assign(make("input"), { type: "radio", name: "priority", checked: j === priority });
    radio.setAttribute("aria-label", "Prioritize row " + (j + 1));
    radio.onchange = () => {
      priority = j;
      compareResult();
    };
    choose.append(radio, "Priority");
    if (metrics.length > 1) {
      const b = make("button", "Remove row", "bare link");
      b.setAttribute("aria-label", "Remove row " + (j + 1));
      b.onclick = () => {
        metrics.splice(j, 1);
        if (priority === j) priority = 0;
        else if (priority > j) priority--;
        renderTable();
      };
      box.append(b);
    }
    box.append(choose);
    r.append(box);
  });
  $("newOption").disabled = names.length >= 4;
  compareResult();
}
$("newRow").onclick = () => {
  metrics.push(blankMetric());
  renderTable();
  $("metric-" + (metrics.length - 1)).focus();
};
$("newOption").onclick = () => {
  const index = names.length;
  names.push("");
  metrics.forEach((m) => m.values.push(""));
  renderTable();
  $("name" + index).focus();
};
$("saveCompare").onclick = () => save("comparison", compareText);
$("addCompare").onclick = () => addNote(compareText, "compare");
$("blank").onclick = () => resetTable(true);
$("compareReset").onclick = () => resetTable(false);
resetTable(false);

let preferPlan = false;
let webGLAvailable;
let motionRequest;
let stopMotion;

function leaveMotion() {
  motionRequest?.abort();
  stopMotion?.();
  $("previewMotion").removeAttribute("src");
  $("motionProgress").hidden = true;
  $("planMotion").hidden = true;
}

async function loadMotion(src) {
  leaveMotion();
  if (webGLAvailable === undefined) {
    const context = document.createElement("canvas").getContext("webgl2", { antialias: true });
    webGLAvailable = Boolean(context);
    context?.getExtension("WEBGL_lose_context")?.loseContext();
  }
  const flat = preferPlan || !webGLAvailable;
  $("viewModes").hidden = !webGLAvailable;
  $("fullMotion").hidden = !webGLAvailable;
  $("spatial").setAttribute("aria-pressed", String(!flat));
  $("planar").setAttribute("aria-pressed", String(flat));
  $("previewMotion").hidden = flat;
  if (!flat) {
    $("previewMotion").src = src;
    return;
  }
  const progress = $("motionProgress");
  progress.textContent = "Loading the top view…";
  progress.hidden = false;
  motionRequest = new AbortController();
  const { signal } = motionRequest;
  try {
    const response = await fetch(src, { signal });
    if (!response.ok) throw new Error("No playback");
    const text = await response.text();
    if (signal.aborted) return;
    stopMotion = mountMotion($("planMotion"), text);
    $("planMotion").hidden = false;
    progress.hidden = true;
  } catch {
    if (!signal.aborted) progress.textContent =
      "Could not load the recorded geometry. Open this page on the hosted workbench and retry.";
  }
}

function showMotion(revised) {
  const src = revised ? "media/swing-after.html" : "media/swing-before.html";
  $("original").setAttribute("aria-pressed", String(!revised));
  $("revised").setAttribute("aria-pressed", String(revised));
  $("fullMotion").href = src;
  loadMotion(src);
  $("previewMotion").title = revised ? "Revised arm and post in 3D" : "Original arm and post in 3D";
  $("motionOutcome").textContent = revised
    ? "The arm clears the post throughout the modelled move."
    : "The arm hits the post during travel.";
  $("motionDetail").textContent = revised
    ? "Moving the post out by 8 mm gives a conservative lower bound of 2.149 mm along the interpolated path. The required gap is 1.5 mm."
    : "The arm needs 1.5 mm of clearance. At 60 mm from the pivot the gap closes to zero. Moving the post out one 4 mm step still leaves contact.";
}
for (const mode of ["spatial", "planar"]) {
  $(mode).onclick = () => {
    preferPlan = mode === "planar";
    showMotion($("revised").getAttribute("aria-pressed") === "true");
  };
}
$("original").onclick = () => showMotion(false);
$("revised").onclick = () => showMotion(true);

const guides = [
  [
    "Mechanisms and redesign",
    "Connect joints, solve travel, replay a collision and compare permitted changes.",
    "references/mechanisms.md",
    "mechanism pin crank lever hinges motion linkage gear slide slot 3D STEP clearance",
  ],
  [
    "From idea to design",
    "Define the job, draw alternatives and plan what to verify.",
    "references/general-design.md",
    "beginner concept requirements",
  ],
  [
    "Work with an AI agent",
    "Install the skill and connect local engineering tools.",
    "docs/agents.md",
    "MCP Codex Copilot Cursor Claude",
  ],
  [
    "Set up the software",
    "Check the Python or engineering environment.",
    "docs/installation.md",
    "Python Linux dependencies",
  ],
  ...topics.map((t) => [t.name, t.plain, t.file, t.tags]),
  [
    "Design calculations",
    "Use cost, reliability, assembly, human factors and service calculations.",
    "references/dfx-tools.md",
    "DFMA DFR DFU",
  ],
  [
    "Simulation benchmarks",
    "Check analyses against documented examples.",
    "references/verification.md",
    "FEA CFD tests",
  ],
  [
    "Compare revisions",
    "Track model changes and persistent review issues.",
    "references/workspace.md",
    "records verification history",
  ],
  [
    "Complete handbook",
    "Explore every workflow and engineering reference.",
    "docs/index.md",
    "overview help",
  ],
];
function search() {
  const words = $("search").value.trim().toLowerCase().split(/\s+/);
  const list = $("guide-results");
  list.replaceChildren();
  guides
    .filter((g) => words.every((w) => g.join(" ").toLowerCase().includes(w)))
    .forEach(([title, body, path]) => {
      const a = link("", guideURL(path));
      a.append(make("h3", title), make("p", body), make("span", "Read guide ↗"));
      list.append(a);
    });
  if (!list.children.length)
    list.append(link("No matches. Open the full handbook ↗", guideURL("docs/index.md")));
}
$("search").oninput = search;
search();
navigate();
