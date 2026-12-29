"use strict";
// All inputs for the web examples are visible below. No network or model service is used.
const studies = [
  {
    name: "Cooling", key: "thermal", unit: "W/K",
    title: "How much cooling is enough?",
    question: "Choose the smallest conductance that keeps the peak temperature at or below the limit.",
    axes: [["Hot ambient", "°C", 25, 60, 42, 1], ["Temperature limit", "°C", 55, 95, 76, 1]],
    values: [1, 1.5, 2, 3, 5],
    describe: "A single node with 240 J/K thermal capacitance receives 75 W for 180 s, then 8 W for 90 s. The two ambient conditions are 25 °C and the hot setting above. This scalar calculation assumes periodic equilibrium.",
    formula: "a = exp(−180 G / 240),  b = exp(−90 G / 240).  Peak = ambient + [75(1 − a) + 8a(1 − b)] / [G(1 − ab)].",
    metric: "Peak temperature",
    compute(g, ambient, limit) {
      const a = Math.exp(-180*g/240), b = Math.exp(-90*g/240);
      const peak = Math.max(25,ambient)+(75*(1-a)+8*a*(1-b))/(g*(1-a*b));
      return { value: peak.toFixed(2)+" °C", margin: limit-peak, unit: "°C", driver: "peak temperature" };
    }
  },
  {
    name: "Fit", key: "fit", unit: "mm",
    title: "Will the pin fit every time?",
    question: "Select the smallest nominal bore with 10 to 70 µm of diametral clearance at every tolerance corner.",
    axes: [["Bore tolerance ±", "µm", 1, 30, 8, 1], ["Pin tolerance ±", "µm", 1, 30, 6, 1]],
    values: [19.98, 20.02, 20.04, 20.08],
    describe: "The pin is nominally 20 mm. The worst-case interval combines independent dimensional limits. Shape, thermal expansion, wear and lubrication are outside this example.",
    formula: "Clearance in µm = 1000 × (bore − 20) ± (bore tolerance + pin tolerance).",
    metric: "Clearance range",
    compute(bore, t, p) {
      const gap = Math.round((bore-20)*1000);
      const lo=gap-t-p, hi=gap+t+p;
      return { value: lo+" to "+hi+" µm", margin: Math.min(lo-10,70-hi), unit: "µm", driver: lo-10 <= 70-hi ? "minimum clearance" : "maximum clearance" };
    }
  },
  {
    name: "Strength", key: "link", unit: "mm",
    title: "Which section carries the load?",
    question: "Find the lightest constant-width link that meets both the stress and extension limits.",
    axes: [["Peak force", "N", 600, 1800, 1000, 50], ["Stress limit", "MPa", 6, 18, 11, 0.5]],
    values: [6,8,10,12],
    describe: "The link is 60 mm long and 10 mm wide, with a 200 GPa Young’s modulus. The maximum extension is 5 µm. This is a uniform axial stress screen. The linked Python study also runs finite element checks.",
    formula: "Area = 10 × depth. Stress = force / area. Extension in mm = stress × 60 / 200000. Margin is the smaller fraction of the two limits remaining.",
    metric: "Stress / extension",
    compute(depth, force, limit) {
      const stress=force/(10*depth), stretch=stress*60/200;
      return { value: stress.toFixed(2)+" MPa / "+stretch.toFixed(2)+" µm", margin: 100*Math.min(1-stress/limit,1-stretch/5), unit: "%", driver: stress/limit >= stretch/5 ? "stress" : "extension" };
    }
  },
  {
    name: "Spring", key: "spring", unit: "mm",
    title: "How far will the spring move?",
    question: "Choose the thinnest wire that keeps travel between 2 and 6.3 mm and fits a 14.45 mm opening. Try changing the wire tolerance.",
    axes: [["Maximum force", "N", 30, 90, 45, 1], ["Wire tolerance ±", "µm", 0, 100, 25, 5]],
    values: [1.8, 2, 2.2, 2.3, 2.4],
    describe: "A guided compression spring has eight active turns. The light load is 30 N. Mean coil diameter ranges from 11.9 to 12.1 mm and shear modulus from 77 to 81 GPa. The displayed range spans both loads and all dimensional extremes. This travel and fit calculation excludes stress, fatigue and seating. The local study adds nominal stress and solid height checks.",
    formula: "Travel = 64 × force × coil diameter³ / (shear modulus × wire diameter⁴), using N, mm and MPa. Margin is the smallest distance to a travel or outside diameter limit.",
    metric: "Travel range",
    compute(wire, force, tolerance) {
      const d = Math.round(1000 * wire);
      const low = 64 * 30 * 11.9**3 / (81000 * ((d+tolerance)/1000)**4);
      const high = 64 * force * 12.1**3 / (77000 * ((d-tolerance)/1000)**4);
      const margins = [low-2, 6.3-high, (14450-12100-d-tolerance)/1000];
      const margin = Math.min(...margins);
      const driver = ["minimum travel", "maximum travel", "outside diameter"][margins.indexOf(margin)];
      return {value: low.toFixed(3)+" to "+high.toFixed(3)+" mm", margin, unit: "mm", driver};
    }
  }
];
function marginLabel(row) {
  const m = Math.abs(row.margin);
  return (m > 0 && m < 0.001 ? "<0.001" : Number(m.toFixed(3))) + " " + row.unit;
}
function explain(rows, selected) {
  if (selected < 0) {
    const r = rows.reduce((a,b) => a.margin >= b.margin ? a : b);
    return "The closest option misses the " + r.driver + " limit by " + marginLabel(r) + ". Review the available options and assumptions.";
  }
  const r = rows[selected];
  const reason = r.margin === 0 ? "The selection is exactly at the " + r.driver + " limit." :
    "The smallest margin is " + marginLabel(r) + " at the " + r.driver + " limit.";
  const previous = rows[selected-1];
  return previous ? reason + " The next smaller option misses its " + previous.driver + " limit by " + marginLabel(previous) + "." :
    reason + " This is the smallest option tested.";
}
function evaluateStudy(i, x, y) {
  const s=studies[i];
  if (![x,y].every((v,k)=>Number.isFinite(v) && v>=s.axes[k][2] && v<=s.axes[k][3])) throw RangeError("Value outside the study");
  const rows=s.values.map(v=>({option:v,...s.compute(v,x,y)}));
  const selected = rows.findIndex(r=>r.margin>=0);
  return {rows, selected, explanation: explain(rows, selected)};
}
if (typeof module!=="undefined") module.exports={studies,evaluateStudy};
if (typeof document!=="undefined") {
  const el=id=>document.getElementById(id);
  const select=i=>{
    const s=studies[i];
    document.querySelectorAll("#switch button").forEach((b,k)=>b.setAttribute("aria-pressed",k===i));
    ["title","question","formula","describe","metric"].forEach(id=>el(id).textContent=s[id]);
    el("case").href="https://github.com/kunalmalvi/mechanical-design-workbench/blob/main/assets/cases/design-"+s.key+".json";
    const update=()=>{
      const [x,y]=[0,1].map(k=>{
        const v=el("x"+k).valueAsNumber;
        el("v"+k).textContent=v+" "+s.axes[k][1];
        return v;
      });
      const {rows,selected,explanation}=evaluateStudy(i,x,y);
      el("whyChoice").textContent=explanation;
      el("choice").textContent=selected<0?"No option meets the limits":rows[selected].option+" "+s.unit;
      el("choice").dataset.empty=String(selected<0);
      el("records").replaceChildren();
      rows.forEach((r,j)=>{
        const tr=el("records").insertRow();
        const state=j===selected?"Selected":r.margin>=0?"Meets limits":"Rejected";
        tr.className=j===selected?"chosen":"";
        [r.option+" "+s.unit,r.value,(r.margin < 0 ? "−" : r.margin > 0 ? "+" : "")+marginLabel(r),state].forEach(text=>tr.insertCell().textContent=text);
      });
    };
    s.axes.forEach(([label,unit,min,max,v,step],k)=>{
      el("label"+k).textContent=label;
      Object.assign(el("x"+k),{min,max,step,value:v,oninput:update});
    });
    el("reset").onclick=()=>select(i);
    update();
  };
  document.querySelectorAll("#switch button").forEach((b,i)=>b.onclick=()=>select(i));
  select(0);
}
