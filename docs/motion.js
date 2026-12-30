"use strict";

// Read the two JSON literals from the generated viewer without executing any page source.
function parsePlayback(source) {
  const match = /^const parts=(\[.*\]), motion=(\{.*\}), \$=id=>/m.exec(source);
  if (!match) throw new Error("Unrecognized playback format");
  const parts = JSON.parse(match[1]);
  const motion = JSON.parse(match[2]);
  if (
    parts
      .map((p) => p.id)
      .sort()
      .join() !== "Arm,Pivot,Post" ||
    Object.keys(motion.origins).join() !== "Arm" ||
    motion.frames.length !== motion.poses.length ||
    motion.segments.length + 1 !== motion.frames.length
  ) {
    throw new Error("Unexpected swing assembly");
  }
  return { parts, motion };
}

// The swing parts have flat tops. Project only upward-facing triangles.
// A single filled path per occurrence avoids seams and retains the slot and bore.
function projection({ xyz, tri }) {
  let path = "",
    area = 0;
  for (let i = 0; i < tri.length; i += 3) {
    const [a, b, c] = tri.slice(i, i + 3).map((v) => v * 3);
    const cross =
      (xyz[b] - xyz[a]) * (xyz[c + 1] - xyz[a + 1]) - (xyz[c] - xyz[a]) * (xyz[b + 1] - xyz[a + 1]);
    if (cross <= 0) continue;
    area += cross / 2;
    path +=
      "M" +
      xyz[a] +
      " " +
      xyz[a + 1] +
      "L" +
      xyz[b] +
      " " +
      xyz[b + 1] +
      " " +
      xyz[c] +
      " " +
      xyz[c + 1] +
      "Z";
  }
  return { path, area };
}

function poseAt(motion, time) {
  const last = motion.frames.length - 1;
  const cursor = Math.min(1, Math.max(0, time / motion.frames[last].time_s)) * last;
  const i = Math.min(last - 1, Math.floor(cursor));
  const a = motion.poses[i].Arm,
    b = motion.poses[i + 1].Arm;
  const [x, y, , angle] = a.map((v, k) => v + (b[k] - v) * (cursor - i));
  return { x, y, angle, segment: motion.segments[i] };
}

function mountMotion(container, source) {
  const { parts, motion } = parsePlayback(source);
  const el = (id) => container.querySelector("#" + id);
  const slider = el("cycleTime"),
    play = el("cyclePlay"),
    closest = el("cycleNearest");
  const duration = motion.frames[motion.frames.length - 1].time_s;
  const [px, py] = motion.origins.Arm;
  const paths = new Map();
  for (const part of parts) {
    const path = el("plan" + part.id);
    path.setAttribute("d", projection(part).path);
    path.setAttribute("fill", part.color);
    paths.set(part.id, path);
  }
  const arm = paths.get("Arm");
  const baseColor = arm.getAttribute("fill");
  let request = null;
  slider.max = duration;
  function render(time) {
    const { x, y, angle, segment } = poseAt(motion, time);
    const warning = segment.status !== "CLEAR";
    arm.setAttribute(
      "transform",
      "translate(" + x + " " + y + ") rotate(" + angle + " " + px + " " + py + ")",
    );
    arm.setAttribute("fill", warning ? "#cd4529" : baseColor);
    slider.value = time;
    el("cycleClock").textContent = time.toFixed(3) + " s · " + angle.toFixed(1) + "°";
    el("intervalStatus").textContent = warning
      ? "Gap too small in this interval"
      : "Clear through this interval";
    el("intervalStatus").classList.toggle("contact", warning);
    el("intervalMetric").textContent =
      "Smallest sample in this interval " + segment.sample_min_mm.toFixed(3) + " mm";
  }
  function stop() {
    if (request !== null) cancelAnimationFrame(request);
    request = null;
    play.textContent = "Play";
  }
  function seek(time) {
    stop();
    render(time);
  }
  slider.oninput = () => seek(Number(slider.value));
  closest.onclick = () => seek(motion.closest.sample_time_s);
  el("cycleReset").onclick = () => seek(0);
  play.onclick = () => {
    if (request !== null) {
      stop();
      return;
    }
    let initial = Number(slider.value);
    if (initial >= duration) initial = 0;
    const start = performance.now() - initial * 1000;
    play.textContent = "Pause";
    function tick(now) {
      const time = Math.max(0, Math.min(duration, (now - start) / 1000));
      render(time);
      if (time >= duration) stop();
      else request = requestAnimationFrame(tick);
    }
    request = requestAnimationFrame(tick);
  };
  render(0);
  return stop;
}

if (typeof module !== "undefined") module.exports = { parsePlayback, projection, poseAt };
