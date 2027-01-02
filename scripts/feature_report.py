"""Single-file STEP inspection report. Keep the display mesh separate from measurements."""

import json
from caseio import check


def render(path, result, body, faces):
    for solid in body if isinstance(body, list) else [body]:
        solid.mesh(0.025, 0.12)
    mesh = {}
    n = 0
    for key, face in faces.items():
        vs, ts = face.tessellate(0.025, 0.12)
        n += len(ts)
        check(vs and ts and n <= 500000, "missing or oversized display mesh")
        mesh[key] = [[[round(x, 7) for x in v.toTuple()] for v in vs], ts]
    # Never interpolate user text into markup or executable JS.
    payload = json.dumps(
        [result, mesh], ensure_ascii=True, allow_nan=False, separators=(",", ":")
    )
    path.write_text(
        PAGE.replace("@PAYLOAD@", payload.replace("<", "\\u003c")), encoding="utf-8"
    )


PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>STEP inspection · Mechanical Design Workbench</title>
<style>
* {
  box-sizing: border-box;
}
body {
  overflow-wrap: anywhere;
  margin: 0;
  background: #eef2f3;
  color: #132f3e;
  font:
    15px/1.48 system-ui,
    sans-serif;
}
main,
header {
  max-width: 1360px;
  margin: auto;
  padding: 20px 4vw;
}
header,
nav,
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
header {
  font-weight: 750;
  border-bottom: 1px solid #ced9dd;
}
small,
code,
.label {
  font:
    600 12px/1.6 ui-monospace,
    monospace;
  letter-spacing: 0.035em;
  overflow-wrap: anywhere;
}
header small {
  background: #ffe6c0;
  color: #7b4207;
  padding: 6px 10px;
  border-radius: 5px;
}
h1,
h2,
p {
  margin: 0;
}
h1 {
  font-size: clamp(30px, 4vw, 48px);
  line-height: 1.16;
  letter-spacing: -0.045em;
}
h2 {
  font-size: 21px;
  letter-spacing: -0.025em;
}
p {
  color: #446070;
}
section {
  display: grid;
  grid-template-columns: minmax(0, 1.85fr) minmax(300px, 1fr);
  gap: 16px;
  margin: 20px 0;
  align-items: start;
}
article,
aside,
footer {
  background: white;
  border: 1px solid #d2dce0;
  border-radius: 14px;
  overflow: hidden;
}
nav,
.pad,
footer {
  padding: 16px 20px;
}
button,
select {
  color: #17394b;
  border: 1px solid #c7d4d9;
  padding: 8px 12px;
  border-radius: 7px;
  font: inherit;
  font-weight: 550;
  cursor: pointer;
  background: white;
}
button:hover,
button[aria-pressed='true'] {
  background: #d5f4ec;
  color: #075c51;
  border-color: #6ab9a9;
}
button:focus-visible,
canvas:focus-visible,
select:focus-visible {
  outline: 3px solid #ed970d;
  outline-offset: -3px;
}
canvas {
  width: 100%;
  height: clamp(290px, 42vw, 460px);
  display: block;
  cursor: grab;
  touch-action: none;
  background: radial-gradient(#355062, #102636);
  border-radius: 0;
}
#view {
  position: relative;
  background: #102636;
}
#view small {
  position: absolute;
  left: 18px;
  top: 14px;
  color: #aff6e4;
  pointer-events: none;
}
#view p {
  position: absolute;
  left: 18px;
  bottom: 14px;
  color: #cee0e8;
  pointer-events: none;
  font-size: 13px;
}
#items {
  max-height: 570px;
  overflow: auto;
}
#items button {
  width: 100%;
  border-radius: 0;
  text-align: left;
  border: 0;
  border-top: 1px solid #e6edef;
  padding: 12px 18px;
  display: flex;
  gap: 15px;
  align-items: baseline;
}
#items small,
.label {
  color: #00775e;
}
#items span,
footer div {
  display: block;
  font-size: 13px;
  color: #486372;
  font-weight: 450;
}
#items button[aria-pressed='true'] {
  border-left: 4px solid #098d79;
  padding-left: 14px;
}
#items .flagged small, #items .flagged span {
  color: #a52e17;
}
#items button.flagged {
  background: #fff2e9;
}
#items button.flagged[aria-pressed='true'] {
  border-color: #bd4319;
  background: #ffe3d1;
}
#info p,
#sources p {
  margin: 6px 0;
}
#info code {
  display: block;
  letter-spacing: 0;
  color: #406177;
}
footer {
  margin: 12px 0;
}
details {
  margin: 12px 0;
}
summary {
  cursor: pointer;
  font-weight: 650;
}
ul {
  padding-left: 22px;
}
li {
  margin: 0.5em 0;
}
@media (max-width: 820px) {
  section {
    grid-template-columns: 100%;
  }
  #items {
    max-height: 290px;
  }
  nav,
  .pad,
  footer {
    padding: 12px;
  }
  canvas {
    height: 345px;
  }
  header,
  main {
    padding: 16px;
  }
  button,
  select {
    padding: 8px 10px;
  }
}
input[type=range] {
  width: 100%;
  accent-color: #00775e;
  cursor: pointer;
}
button:disabled {
  opacity: .45;
  cursor: default;
}
@media print {
  section {
    display: block;
  }
  #items {
    max-height: none;
  }
  nav,
  #view p {
    display: none;
  }
  aside,
  article {
    overflow: visible;
  }
}
</style>
<header>Mechanical Design Workbench <small id="status"></small></header>
<main><div class="row"><h1>STEP inspection</h1><p id="summary"></p></div>
<section><article>
<div id="view"><canvas tabindex="0" aria-label="3D part. Use the arrow keys to rotate, plus or minus to zoom, and Home to reset. Select surfaces in the register."></canvas>
<small id="tag"></small><p>Drag to rotate · Select a face · Dimensions in mm</p></div>
<nav><div><button id="reset">3D</button> <button id="top">Top</button> <button id="side">Side</button></div>
<div><button id="minus" aria-label="Zoom out">−</button> <button id="plus" aria-label="Zoom in">+</button> <button id="isolate" aria-pressed="false">Isolate</button></div></nav>
<div class="pad" id="info" aria-live="polite"></div>
</article><aside><div class="row pad"><h2>Register</h2><select aria-label="Show records" id="filter"></select></div>
<div id="items"></div></aside></section>
<footer id="sources"><h2>Manufacturing review</h2><ul id="review"></ul><div id="route"></div>
<details><summary>Part record and source fingerprint</summary><p id="part"></p><code id="hash"></code>
<p>Measurements use the imported solid. The display uses a triangle mesh. Feature IDs apply to this inspection only.</p></details></footer>
</main><script id="data" type="application/json">@PAYLOAD@</script>
<script>
'use strict';
const [report, mesh] = JSON.parse(document.getElementById('data').textContent);
const $ = (id) => document.getElementById(id),
  canvas = document.querySelector('canvas'),
  ctx = canvas.getContext('2d');
const assembly = Boolean(report.occurrences);
const ids = Object.keys(mesh);
const plan = report.service;
let fraction = 0;
function serviceRecords(records) {
  const names = id => components.get(id)?.names.at(-1) || id;
  const count = [];
  function add(section, list) {
    if (!list.length) return;
    count.push([section, list.length]);
    for (const [i, m] of list.entries()) {
      const trial = section === 'Routes';
      const r = plan.routes.find(x=>x.id===m.route);

      const action = m.action[0].toUpperCase() + m.action.slice(1);
      const caption = action + ' ' + names(m.moving) + (m.moving === r.part ? '' : ' for '+names(r.part));
      const review = trial ? [
        r.selected ? 'Selected after earlier removals.' : 'Candidate in the original assembly.',
        r.blocked_by.length ? 'Blocked by ' + r.blocked_by.join(', ') + '.' : '',
        r.unresolved.length ? 'Unresolved against ' + r.unresolved.join(', ') + '.' : '',
        r.after.length ? 'Remove first by requirement · ' + r.after.join(', ') + '.' : '',
        r.fixed_blockers.length ? 'Fixed blockers · ' + r.fixed_blockers.join(', ') + '.' : '',
        ...r.issues
      ].filter(Boolean).join(' ') : (m.absent.length ? 'Already out · '+m.absent.join(', ') : 'No other parts removed.');
      const why = trial ? plan.segments.filter(x=>x.route===r.id && x.moving===m.moving && x.status!=='CLEAR') : [];
      records.push({
        section, kind:'motion', motion:m, id:(trial?'V':section[0])+String(i+1).padStart(3,'0'),
        faces:ids.filter(k=>k.startsWith(m.moving+'.')), label:caption,
        description:r.id+' · '+Number(m.travel_mm.toFixed(3))+' mm · '+(trial ?
          (why.length ? 'Check '+why.map(x=>x.against).join(', ') : m.outside ? 'Review route' : 'Incomplete exit') :
          'Step '+(i+1)+' of '+list.length),
        flagged:trial && Boolean(why.length || r.issues.length), blocks:why.map(x=>x.against), review,
        detail:m.path_mm.map(p=>'('+p.map(x=>Number(x.toFixed(4))).join(', ')+')').join(' → ')+' mm'
      });
    }
  }
  add('Disassembly',plan.sequence);
  add('Installation',plan.installation);
  add('Routes',plan.routes.flatMap(r=>r.motions.map(m=>({...m,absent:[],route:r.id,
    action:m.moving===r.part ? 'remove' : 'withdraw'}))));
  return count;
}
function displacement(m, u) {
  let d = u*m.travel_mm;
  const path = m.path_mm;
  for(let i=1;i<path.length;i++) {
    const a=path[i-1], delta=path[i].map((x,j)=>x-a[j]), len=Math.hypot(...delta);
    if(d<=len) return a.map((x,j)=>x+delta[j]*d/len);
    d -= len;
  }
  return path.at(-1);
}
const components = new Map();
let exploded = false;
if (assembly) {
  document.title = 'Assembly inspection · Mechanical Design Workbench';
  document.querySelector('h1').textContent = 'Assembly inspection';
  document.querySelector('#sources details summary').textContent = 'Assembly and source fingerprints';
  document.querySelector('canvas').setAttribute('aria-label', '3D assembly. Rotate with arrow keys, zoom with plus or minus, reset with Home.');
  for (const [i, p] of report.occurrences.entries()) {
    components.set(p.id, {...p, i, faces: ids.filter(k => k.startsWith(p.id + '.'))});
  }
}
function checkLabel(r) {
  if (!r) return 'No drawing limits supplied';
  const value = r.margin_mm;
  const margin = Math.abs(value) < 1e-5 && value !== 0 ? value.toExponential(3) : Number(value.toFixed(6));
  return (r.passed ? 'Within stated limits' : 'Outside limits') + ' · ' +
    r.limiting.replaceAll('_',' ') + ' margin ' + margin + ' mm';
}
function assemblyRecords() {
  const records = [], features = [], operations = [], checks = new Map(report.checks.map(r=>[r.id,r]));
  const mm = v => Number(v.toFixed(6));
  const motions = plan ? serviceRecords(records) : [];
  for (const m of report.interfaces) {
    const fit = m.kind === 'fit', blocked = m.blocked_by?.length;
    const r = checks.get(m.id);
    const issue = report.interferences.includes(m.pair) ? 'Interference in this pair. ' : '';
    records.push({
      ...m, section:'Interfaces',
      label: (fit ? 'Cylindrical fit' : 'Opposed planes') + ' · ' + m.a + ' / ' + m.b,
      description: (r && !r.passed ? 'Outside limits · ' : '') + (fit ? 'Ø' + mm(m.shaft_mm) + ' in Ø' + mm(m.bore_mm) +
        ' · Radial gap ' + mm(m.radial_gap_mm) + ' mm' :
        'Gap ' + mm(m.gap_mm) + ' mm · Projected area ' + mm(m.projected_area_mm2) + ' mm²'),
      detail: fit ? 'Offset ' + mm(m.axis_offset_mm) + ' mm · Engagement ' + mm(m.overlap_mm) +
        ' mm · Axis (' + m.axis.map(mm).join(', ') + ')' :
        'Normal (' + m.normal.map(mm).join(', ') + ')',
      review: issue + (blocked ? 'Obstructed by ' + m.blocked_by.join(', ') : checkLabel(r)) +
        (r?.kind === 'fit' ? ' · Worst radial gap ' + mm(r.min_radial_gap_mm) + ' mm' : ''),
    });
  }
  for (const p of components.values()) {
    records.push({id:p.id, faces:p.faces, section:'Parts', kind:'part',
      label:p.names.at(-1), description:mm(p.volume_mm3) + ' mm³ · ' + p.features.length + ' features',
      detail:p.names.join(' / '),review:p.interfaces.length ? 'Interfaces · '+p.interfaces.join(', ') :
      'No recognized mating surfaces. Check placement and function.'});
    for (const f of p.features) features.push({...f,id:p.id+'.'+f.id,faces:f.faces.map(k=>p.id+'.'+k)});
    for (const r of p.operations) operations.push({...r,id:p.id+'.'+r.id,members:r.members.map(k=>p.id+'.'+k)});
  }
  for (const p of report.pairs) records.push({id:p.id,a:p.a,b:p.b,section:'Pairs',kind:'pair',
    faces:[...components.get(p.a).faces,...components.get(p.b).faces],
    label:p.a+' / '+p.b+(p.interferes?' · Interference':''),
    description:p.interferes ? 'Shared volume '+p.interference_mm3+' mm³' : 'Minimum distance '+mm(p.distance_mm)+' mm',
    review:p.interferes ? 'Reconcile the overlapping material before using any local clearance.' :
      'A static distance does not establish assembly access or motion clearance.'});
  return {features:[...records,...features],planes:[],route_candidates:operations,
    groups:[...motions,['Interfaces',report.interfaces.length],['Parts',components.size],
      ['Pairs',report.pairs.length],['Features',features.length],['Unresolved',report.unresolved.length]]};
}
const view = assembly ? assemblyRecords() : report;
const all = [
    ...view.features,
    ...view.planes,
    ...report.unresolved.map((h, i) => ({
      id: 'U' + (i + 1),
      kind: 'unresolved',
      faces: [h.face],
      review:
        h.reason +
        ' on ' +
        h.face +
        (h.loop ? ' · Loop ' + h.loop : '') +
        '. Review the source geometry manually.',
    })),
  ];
const groups = assembly ? view.groups : [
  ['Features', report.features.length],
  ['Planes', report.planes.length],
  ['Unresolved', report.unresolved.length],
];
const text = (tag, s, parent) => {
  const e = document.createElement(tag);
  e.textContent = s;
  parent.append(e);
  return e;
};
const fmt = (n) => Number(n.toFixed(5)),
  vec = (v) => v.map(fmt).join(', ');
const title = (f) => f.label || (
  f.kind === 'outside_cylinder'
    ? 'Outside cylinder'
    : f.kind.charAt(0).toUpperCase() + f.kind.slice(1).replaceAll('_', ' '));
const desc = (f) => f.description || (
  f.kind === 'plane'
    ? fmt(f.area_mm2) + ' mm² · ' + f.inner_loops + ' inner loops'
    : f.kind === 'unresolved'
      ? f.review
      : (f.diameter_mm
          ? 'Ø' +
            fmt(f.diameter_mm) +
            (f.recess_mm ? ' · Recess Ø' + fmt(f.recess_mm) + ' × ' + fmt(f.recess_depth_mm) : '')
          : fmt(f.length_mm) + ' × ' + fmt(f.width_mm) + ' · R' + fmt(f.corner_radius_mm)) +
        ' · ' +
        fmt(f.span_mm) +
        ' mm span');
const [lo, hi] = assembly ? report.bounds_mm : report.part.bounds_mm,
  extent = hi.map((x, i) => x - lo[i]),
  center = lo.map((x, i) => (x + hi[i]) / 2);
$('summary').textContent = groups.map(([k, n]) => n + ' ' + k.toLowerCase()).join('  ·  ');
$('part').textContent =
  'Envelope ' + extent.map(fmt).join(' × ') + (assembly ? ' mm · Sum of solid volumes ' + fmt(report.sum_volume_mm3) : ' mm · Volume ' + fmt(report.part.volume_mm3)) + ' mm³';
$('status').textContent = report.status.replaceAll('_', ' ');
$('hash').textContent = 'STEP SHA-256 ' + report.step_sha256;
for (const item of report.review) text('li', item, $('review'));
if (assembly) {
  $('hash').textContent += ' · Register SHA-256 ' + report.register_sha256;
  const button = text('button', 'Explode', $('isolate').parentElement);
  button.id = 'explode';
  button.setAttribute('aria-pressed','false');
  button.onclick = () => {
    exploded = !exploded;
    button.setAttribute('aria-pressed', String(exploded));
    $('view').querySelector('p').textContent = exploded ?
      'Exploded view only · All dimensions refer to installed positions' :
      'Drag to rotate · Select a face · Dimensions in mm';
    request();
  };
  if (plan) {
    document.title = 'Service access · Mechanical Design Workbench';
    document.querySelector('h1').textContent = 'Service access';
    $('summary').textContent = plan.status.replaceAll('_',' ')+' · Targets '+plan.targets.join(', ')+' · '+plan.clearance_mm+' mm clearance';
    text('h2', 'Service plan', $('route'));
    text('p','Use the register to switch between removal steps, installation and candidate routes. The slider shows the selected motion, including blocked trials.',$('route'));
    text('p', plan.basis, $('route'));
    text('p', plan.removals.length ? 'Remove '+plan.removals.join(' → ')+' · Install '+[...plan.removals].reverse().join(' → ') :
      'No verified sequence. Open Routes to inspect blocked or incomplete paths.', $('route'));
    text('p','Stays installed · '+plan.remaining.join(', ')+' · Fixed · '+plan.fixed.join(', '),$('route'));
    const g=plan.governing_segment;
    if(g) text('p','Lowest running clearance bound · '+g.bound_mm+' mm · '+g.moving+' against '+g.against+' on '+g.route+
      ' · Excludes '+plan.seat_releases+' starting seat releases',$('route'));
    for (const r of plan.routes) {
      const el = text('details','',$('route'));
      text('summary',r.id+' · '+r.part+(r.selected?' · Selected':'')+
        (r.requires.length?' · Requires prior removal of '+r.requires.join(', '):'')+
        (r.issues.length?' · '+r.issues.join(', '):''),el);
      for(const m of r.motions) {
        if(m.envelope) text('p',m.moving+' · '+m.envelope.shape+' · Working distance '+fmt(m.working_gap_mm)+' mm · Reach '+m.reach_mm+' mm',el);
      }
      for(const x of plan.segments.filter(x=>x.route===r.id)) {
        text('p', x.moving+' against '+x.against+' · Segment '+x.segment+' · '+x.status+' · '+x.method.replaceAll('_',' ')+
          (x.bound_mm!=null?' · Lower bound '+fmt(x.bound_mm)+' mm':'')+
          (x.at_mm!=null?' · Sample '+fmt(x.sample_mm)+' mm at '+fmt(x.at_mm)+' mm':''),el);
      }
    }
  }
  const c = report.counts;
  text('h2', 'Drawing checks', $('route'));
  text('p', c.checked + ' checked · ' + c.failed + ' failed · ' + c.unbound +
      ' unbound · ' + c.interferences + ' interfering pairs', $('route'));
  for (const [label, list] of [
    ['Interferences', report.interferences], ['Blocked gaps', report.obstructed],
    ['Nearby pairs without a recognized mate',report.unmatched_nearby_pairs],
    ['Interfaces without limits',report.unbound]]) {
    if (list.length) text('p', label + ' · ' + list.join(', '), $('route'));
  }
  for (const row of report.checks) {
    const detail = text('details', '', $('route'));
    text('summary', row.id + ' · ' + checkLabel(row), detail);
    text('p', row.source, detail);
    const entries = Object.entries({...row.limits,...row.limits.variation});
    for (const [k,v] of entries) {
      if (!['basis','variation','interface'].includes(k))
        text('p', k.replaceAll('_',' ') + ' · ' + (Array.isArray(v) ? v.join(' to ') : v), detail);
    }
  }
}
const rt = report.routing;
if (rt) {
  text('h2', 'Drawing comparison', $('route'));
  for (const c of rt.comparisons)
    text(
      'p',
      [
        c.matches ? 'Match' : 'Mismatch',
        c.stage,
        c.candidate,
        c.field,
        'STEP ' + c.step,
        'Target ' + c.target,
      ].join(' · '),
      $('route'),
    );
  text('p', 'Unbound stages — ' + (rt.unbound_stages.join(', ') || 'none'), $('route'));
  text('p', 'Unbound geometry candidates — ' + (rt.unbound_candidates.join(', ') || 'none'), $('route'));
}
const details = text('details', '', $('route'));
text('summary', 'Operation candidates (' + view.route_candidates.length + ')', details);
for (const c of view.route_candidates)
  text(
    'p',
    c.id +
      ' · ' +
      c.kind +
      ' · ' +
      c.members.join(', ') +
      ' · ' +
      Object.entries(c.spec)
        .map(([k, v]) => k + ' ' + fmt(v))
        .join(' · '),
    details,
  );
for (const [k, n] of groups) {
  const o = text('option', k + ' (' + n + ')', $('filter'));
  o.value = k;
  o.disabled = !n;
}
let selected = (assembly && all.find(f => f.id === (report.interferences[0] || report.failed[0]))) || all[0],
  yaw = 0.48,
  pitch = 0.88,
  zoom = 1,
  solo = false,
  idMap,
  queued = false;
function group(f) {
  return f.section || (f.kind === 'plane' ? 'Planes' : f.kind === 'unresolved' ? 'Unresolved' : 'Features');
}
function list() {
  const root = $('items');
  root.replaceChildren();
  for (const f of all.filter((x) => group(x) === $('filter').value)) {
    const b = text('button', '', root);
    b.id = f.id;
    b.setAttribute('aria-pressed', String(selected === f));
    if (assembly && (f.flagged || report.failed.includes(f.id) || report.interferences.includes(f.id))) b.className = 'flagged';
    text('small', f.id, b);
    text('span', desc(f), text('div', title(f), b));
    b.onclick = () => choose(f);
  }
}
function choose(f, reveal = false) {
  selected = f;
  if (plan) {
    fraction=0;
    if (f.motion && exploded) $('explode').onclick();
    $('explode').disabled=Boolean(f.motion);
    $('view').querySelector('p').textContent = f.motion ?
      'Green · Moving   /   Orange · Obstruction or unresolved   /   Drag to rotate' :
      (exploded ? 'Exploded view only' : 'Drag to rotate · Select a face · Dimensions in mm');
  }
  if ($('filter').value !== group(f)) {
    $('filter').value = group(f);
    list();
  }
  for (const b of $('items').children) b.setAttribute('aria-pressed', String(b.id === f.id));
  if (reveal) $(f.id).scrollIntoView({ block: 'nearest' });
  const el = $('info');
  el.replaceChildren();
  text('small', f.id + '  /  ' + f.faces.join(' · '), el).className = 'label';
  text('h2', title(f), el);
  if (f.kind !== 'unresolved') text('p', desc(f), el);
  if (f.detail) text('code', f.detail, el);
  if (f.axis && f.start_mm) {
    text('code', 'Start (' + vec(f.start_mm) + ') → End (' + vec(f.end_mm) + ')', el);
    text('code', 'Axis (' + vec(f.axis) + ') · Span / size ' + fmt(f.span_to_size), el);
  } else if (f.normal && f.center_mm)
    text('code', 'Centroid (' + vec(f.center_mm) + ') · Normal (' + vec(f.normal) + ')', el);
  const profile = f.outline || f;
  if (profile.length_axis) text('code', 'Long edge (' + vec(profile.length_axis) + ')', el);
  if (f.motion) {
    const slider = text('input','',el);
    slider.type='range';
    slider.min='0';
    slider.max='1000';
    slider.value='0';
    slider.setAttribute('aria-label','Travel along the selected path');
    const readout = text('p','',el);
    slider.oninput=()=>{
      fraction=Number(slider.value)/1000;
      readout.textContent=fmt(fraction*f.motion.travel_mm)+' mm · Offset ('+vec(displacement(f.motion,fraction))+') mm';
      request();
    };
    slider.oninput();
  }
  text('p', f.review, el);
  $('tag').textContent = f.id + '  /  ' + title(f).toUpperCase();
  request();
}
$('filter').onchange = () => {
  list();
  choose(all.find((f) => group(f) === $('filter').value));
};
function request() {
  if (!queued) {
    queued = true;
    requestAnimationFrame(draw);
  }
}
// Orthographic projection and a depth buffer keep picks attached to visible STEP faces.
function draw() {
  queued = false;
  const scale = Math.min(2, devicePixelRatio || 1),
    W = (canvas.width = Math.round(canvas.clientWidth * scale)),
    H = (canvas.height = Math.round(canvas.clientHeight * scale));
  if (!W || !H) return;
  const img = ctx.createImageData(W, H),
    buf = img.data,
    zbuf = new Float32Array(W * H).fill(-Infinity);
  idMap = new Int32Array(W * H).fill(-1);
  const ca = Math.cos(yaw),
    sa = Math.sin(yaw),
    cb = Math.cos(pitch),
    sb = Math.sin(pitch);
  const project = ([x, y, z]) => {
    x -= center[0];
    y -= center[1];
    z -= center[2];
    let u = x * sa + y * ca;
    return [x * ca - y * sa, u * sb + z * cb, z * sb - u * cb];
  };
  const active = new Set(selected.faces);
  const spread = Math.max(...extent) * 0.32;
  const offset = new Map();
  if (assembly && exploded) {
    for (const p of components.values()) {
      const v = p.center_mm.map((x, i) => x-center[i]);
      const norm = Math.hypot(...v);
      offset.set(p.id, norm > 1e-6 ? v.map(x=>x * spread / norm) : [0,0,0]);
    }
  }
  const motion=selected.motion;
  if(motion) offset.set(motion.moving,displacement(motion,fraction));
  const parts = [];
  let l = Infinity,
    r = -Infinity,
    b = Infinity,
    t = -Infinity;
  ids.forEach((id, i) => {
    const partId = id.split('.')[0];
    if (plan && ((!components.has(partId) && partId!==motion?.moving) || motion?.absent.includes(partId))) return;
    if (solo && !active.has(id)) return;
    const [nodes, cells] = mesh[id];
    const shift = offset.get(id.split('.')[0]);
    const vs = shift ? nodes.map(p=>project(p.map((x,i)=>x+shift[i]))) : nodes.map(project);
    for (const [x, y] of vs) {
      l = Math.min(l, x);
      r = Math.max(r, x);
      t = Math.max(t, y);
      b = Math.min(b, y);
    }
    parts.push([i, vs, cells]);
  });
  const ratio = zoom * Math.min((W * 0.87) / Math.max(r - l, 1e-8), (H * 0.74) / Math.max(t - b, 1e-8));
  const palette = [[187,207,222],[255,192,114],[129,184,248],[227,172,205],[182,184,241]];
  for (const [id, vs, cells] of parts) {
    const owner = ids[id].split('.')[0];
    const color = active.has(ids[id])
      ? (selected.b === owner ? [255,199,106] : [47,245,193])
      : selected.blocks?.includes(owner) ? [255,153,67] : (assembly ? palette[components.get(owner).i % palette.length] : [191,211,225]);
    for (const p of vs) {
      p[0] = W / 2 + (p[0] - (l + r) / 2) * ratio;
      p[1] = H / 2 - (p[1] - (b + t) / 2) * ratio;
      p[2] *= ratio;
    }
    for (const [i, j, k] of cells) {
      const [x, y, z] = vs[i],
        [x1, y1, z1] = vs[j],
        [x2, y2, z2] = vs[k];
      const ax = x1 - x,
        ay = y1 - y,
        az = z1 - z,
        bx = x2 - x,
        by = y2 - y,
        bz = z2 - z;
      const nx = ay * bz - az * by,
        ny = az * bx - ax * bz,
        d = ax * by - ay * bx;
      if (Math.abs(d) < 1e-8) continue;
      const light =
        0.51 +
        0.48 * Math.max(0, (Math.sign(d) * (-0.36 * nx - 0.5 * ny + 0.78 * d)) / Math.hypot(nx, ny, d));
      const x0 = Math.max(0, Math.ceil(Math.min(x, x1, x2))),
        x3 = Math.min(W - 1, Math.floor(Math.max(x, x1, x2)));
      const y0 = Math.max(0, Math.ceil(Math.min(y, y1, y2))),
        y3 = Math.min(H - 1, Math.floor(Math.max(y, y1, y2)));
      for (let v = y0; v <= y3; v++)
        for (let u = x0; u <= x3; u++) {
          const a = ((u - x) * by - (v - y) * bx) / d,
            c = ((v - y) * ax - (u - x) * ay) / d;
          if (a < 0 || c < 0 || a + c > 1) continue;
          const index = v * W + u,
            depth = z + a * az + c * bz;
          if (depth <= zbuf[index]) continue;
          zbuf[index] = depth;
          idMap[index] = id;
          const p = index * 4;
          buf[p] = color[0] * light;
          buf[p + 1] = color[1] * light;
          buf[p + 2] = color[2] * light;
          buf[p + 3] = 255;
        }
    }
  }
  for (let i = 0; i < idMap.length; i++)
    if (idMap[i] >= 0 && (idMap[i] !== idMap[i - 1] || idMap[i] !== idMap[i - W])) {
      for (let j = i * 4; j < i * 4 + 3; j++) buf[j] *= 0.54;
    }
  ctx.putImageData(img, 0, 0);
}
let drag;
canvas.onpointerdown = (e) => {
  canvas.setPointerCapture(e.pointerId);
  drag = [e.clientX, e.clientY, yaw, pitch];
};
canvas.onpointermove = (e) => {
  if (!drag) return;
  yaw = drag[2] + (e.clientX - drag[0]) * 0.01;
  pitch = drag[3] + (e.clientY - drag[1]) * 0.01;
  request();
};
canvas.onpointercancel = () => (drag = null);
canvas.onpointerup = (e) => {
  if (drag && Math.hypot(e.clientX - drag[0], e.clientY - drag[1]) < 4 && idMap) {
    const rect = canvas.getBoundingClientRect(),
      x = Math.floor(((e.clientX - rect.left) * canvas.width) / rect.width),
      y = Math.floor(((e.clientY - rect.top) * canvas.height) / rect.height);
    const key = ids[idMap[y * canvas.width + x]],
      f = (selected.motion && selected.faces.includes(key) && selected) || all.find(item => group(item) === $('filter').value && item.faces.includes(key)) ||
          all.find((item) => item.faces.includes(key));
    if (f) choose(f, true);
  }
  drag = null;
};
function pose(a, b) {
  yaw = a;
  pitch = b;
  zoom = 1;
  request();
}
function magnify(s) {
  zoom = Math.min(5, Math.max(0.35, zoom * s));
  request();
}
$('reset').onclick = () => pose(0.48, 0.88);
$('top').onclick = () => pose(0, Math.PI / 2);
$('side').onclick = () => pose(Math.PI / 2, 0);
$('minus').onclick = () => magnify(0.8);
$('plus').onclick = () => magnify(1.25);
$('isolate').onclick = () => {
  solo = !solo;
  $('isolate').setAttribute('aria-pressed', String(solo));
  request();
};
canvas.onkeydown = (e) => {
  switch (e.key) {
    case 'ArrowLeft':
      yaw -= 0.15;
      break;
    case 'ArrowRight':
      yaw += 0.15;
      break;
    case 'ArrowDown':
      pitch += 0.15;
      break;
    case 'ArrowUp':
      pitch -= 0.15;
      break;
    case '+':
    case '=':
      magnify(1.25);
      break;
    case '-':
      magnify(0.8);
      break;
    case 'Home':
      $('reset').click();
      break;
    default:
      return;
  }
  e.preventDefault();
  request();
};
$('filter').value = group(selected);
list();
choose(selected);
new ResizeObserver(request).observe(canvas);
</script></html>"""
