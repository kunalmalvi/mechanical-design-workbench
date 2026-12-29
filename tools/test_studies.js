"use strict";
const assert = require("node:assert/strict");
const {studies, evaluateStudy} = require("../docs/studies");
for (const [i,s] of studies.entries()) {
  const initial = evaluateStudy(i,...s.axes.map(a=>a[4]));
  assert.equal(initial.selected,s.key==="spring"?1:2);
  const input = require("../assets/cases/design-"+s.key+".json");
  assert.deepEqual(Object.values(input.parameters)[0].slice(1),s.values);
  for (let x=s.axes[0][2];x<=s.axes[0][3];x+=s.axes[0][5]) {
    for(let y=s.axes[1][2];y<=s.axes[1][3];y+=s.axes[1][5]) {
      const r=evaluateStudy(i,x,y);
      assert(r.rows.every(v=>Number.isFinite(v.margin) && v.driver));
      assert(!/undefined|NaN/.test(r.explanation));
      assert(r.selected===-1 ? r.rows.every(v=>v.margin<0) :
        r.rows[r.selected].margin>=0 && r.rows.slice(0,r.selected).every(v=>v.margin<0));
    }
  }
}
assert(Math.abs(evaluateStudy(0,42,76).rows[2].margin-0.90865518)<1e-7);
assert.equal(evaluateStudy(0,60,55).selected,-1);
assert.equal(evaluateStudy(1,8,6).rows[2].value,"26 to 54 µm");
assert.equal(evaluateStudy(1,15,15).rows[2].margin,0);
assert.equal(evaluateStudy(2,1000,11).rows[2].value,"10.00 MPa / 3.00 µm");
assert.equal(evaluateStudy(2,1800,6).selected,-1);
assert.throws(()=>evaluateStudy(0,NaN,66),RangeError);
const spring = evaluateStudy(3,45,25);
assert.equal(spring.rows[1].value, "2.376 to 4.355 mm");
assert.equal(spring.rows[0].value, "3.601 to 6.675 mm");
assert.match(spring.explanation,/maximum travel/);
assert.equal(evaluateStudy(3,30,25).selected,0);
assert.equal(evaluateStudy(3,90,100).selected,-1);
assert.match(evaluateStudy(1,15,15).explanation,/exactly/);
assert.match(evaluateStudy(2,1800,6).explanation,/closest option/);
console.log("All four interactive examples and slider domains passed.");

require("./test_workspace");
