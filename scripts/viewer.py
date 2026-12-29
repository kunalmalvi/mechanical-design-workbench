"""Write a standalone local WebGL inspection viewer from CAD tessellations."""

import json, re
import numpy as np
from caseio import check, fields, scalar, run
from dfx_common import rows, unique

PALETTE = ["#167c82", "#99b8c8", "#e09042", "#527387", "#b85534", "#438676"]


def render(parts, path, offsets=None, colors=None, *, motion=None):
    from cad import metrics

    data = []
    for index, (name, part) in enumerate(parts.items()):
        check(re.fullmatch("[A-Za-z][A-Za-z0-9_-]*", name), "use ASCII occurrence IDs")
        values = metrics(part)
        v, f = part.tessellate(0.03, 0.12)
        verts = np.array([p.toTuple() for p in v])
        check(len(v) and len(f) and np.isfinite(verts).all(), "empty or invalid tessellation")
        delta = (offsets or {}).get(name, [0, 0, 0])
        check(len(delta) == 3, "expected XYZ explode offset")
        paint = (colors or {}).get(name, PALETTE[index % len(PALETTE)])
        check(re.fullmatch("#[A-Fa-f0-9]{6}", paint), "use hex RGB")
        data.append(
            dict(
                id=name,
                xyz=verts.round(7).ravel().tolist(),
                tri=np.array(f).ravel().tolist(),
                offset=[scalar(q) for q in delta],
                color=paint,
                volume=values["volume_mm3"],
            )
        )
    check(data, "empty assembly")
    path.write_text(
        page(data, motion),
        encoding="utf8",
    )
    return dict(parts=len(data), triangles=sum(len(b["tri"]) // 3 for b in data))


def verify_playback(path, motion, base):
    """Validate embedded geometry metadata and reconstruct the whole renderer from the run."""
    from caseio import load
    import math

    src = path.read_text(encoding="utf-8")
    data, _ = json.JSONDecoder().raw_decode(src.partition("const parts=")[2])
    parts = load(base / "output.json")["parts"]
    occurrences = {o["id"]: o for o in load(base / "model.json")["occurrences"]}
    check(
        len(rows(data)) == len(parts) and {o["id"] for o in data} == parts.keys(),
        "wrong viewer parts",
    )
    for record in data:
        fields(record, "id xyz tri offset color volume")
        k = record["id"]
        item = occurrences[k]
        check(
            record["color"] == item.get("color", "#497997")
            and record["offset"] == item.get("explode_mm", [0, 0, 0]),
            "wrong viewer appearance",
        )
        check(
            math.isclose(
                scalar(record["volume"], 0), parts[k]["volume_mm3"], rel_tol=1e-6, abs_tol=1e-6
            ),
            "wrong viewer volume",
        )
        vertices = rows(record["xyz"])
        triangles = rows(record["tri"])
        check(
            len(vertices) % 3 == len(triangles) % 3 == 0
            and all(type(i) is int and 0 <= i < len(vertices) // 3 for i in triangles),
            "invalid viewer mesh",
        )
        lo, hi = parts[k]["bounds_mm"]
        check(
            all(lo[i % 3] - 0.05 <= scalar(v) <= hi[i % 3] + 0.05 for i, v in enumerate(vertices)),
            "viewer vertex outside STEP bounds",
        )
    check(page(data, motion) == src, "playback differs from verified motion")


def page(data, motion=None):
    scene = None
    if motion:
        witness = {}

        def priority(item):
            return (item["status"] == "CLEAR", item["sample_min_mm"])

        for item in motion["tests"]:
            ix = item["segment"]
            if ix not in witness or priority(item) < priority(witness[ix]):
                witness[ix] = item
        scene = dict(
            status=motion["status"],
            origins=motion["origins_mm"],
            poses=motion["poses"],
            frames=motion["frames"],
            segments=list(witness.values()),
            closest=min(motion["tests"], key=lambda item: item["sample_min_mm"]),
            limit=motion["clearance_mm"],
            bound=motion["clearance_bound_mm"],
            excluded=len(motion["exclusions"]),
        )

    def encode(x):
        return json.dumps(x, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")

    return PAGE.replace("%MODEL%", encode(data)).replace("%MOTION%", encode(scene))


def solve(c, out, base):
    from cad import inspect_step

    fields(c, "parts")
    shapes = {}
    offsets = {}
    colors = {}
    seen = set()
    for item in rows(c["parts"]):
        fields(item, "id step offset_mm", "color")
        key = unique(item["id"], seen)
        bodies = inspect_step(base / item["step"])
        check(len(bodies) == 1, "one STEP solid per occurrence")
        shapes[key] = bodies[0]
        offsets[key] = item["offset_mm"]
        if "color" in item:
            colors[key] = item["color"]
    return dict(
        render(shapes, out / "viewer.html", offsets, colors),
        scope="Visual inspection only. Exploded placement is illustrative.",
    )


PAGE = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'">
<title>Assembly review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#e7eef1;color:#193445;font:15px system-ui}main{display:grid;grid-template-columns:1fr 320px;height:100dvh}section{position:relative;min-width:0;min-height:0}canvas{display:block;width:100%;height:100%;touch-action:none;cursor:grab}aside{background:#fff;padding:24px;overflow:auto}label{display:block;margin:16px 0 6px}h1{font-size:23px;letter-spacing:-.6px;margin:8px 0 24px}small{letter-spacing:1.2px;font-weight:bold;color:#146768}p{font-size:13px;color:#476375}button,input{accent-color:#096766}button{border:1px solid #bbced2;background:white;color:#164559;border-radius:6px;padding:8px;cursor:pointer}button:hover{background:#ebf6f6}input[type=range]{width:100%}i{display:inline-block;width:10px;height:10px;margin-right:7px;border-radius:50%}#msg{position:absolute;left:18px;bottom:12px;font-size:13px}
@media(max-width:650px){main{grid-template-columns:1fr;grid-template-rows:55dvh 45dvh}aside{padding:12px 20px}h1{margin:2px 0}}#playback{background:#e9f4f3;border:1px solid #cfe5e3;border-radius:12px;padding:14px;margin:20px 0}
#playback.warn{background:#fff1e7;border-color:#efb08a}#playback strong{display:block;font-size:17px;line-height:1.4}
#readout{font-variant-numeric:tabular-nums;font-size:13px;line-height:1.55}#play{color:white;background:#096766}
#clock{float:right;font-variant-numeric:tabular-nums}#playback p{margin-bottom:0}button:hover{border-color:#096766}#msg{background:#fff9;padding:6px 10px;border-radius:6px;pointer-events:none}canvas{background:#e7eef1}#playback.warn strong{color:#9d371b}#playback:not(.warn) strong{color:#096766}</style>
<main><section><canvas id=c></canvas><div id=msg role=status>WebGL 2 required for local viewing</div></section>
<aside><small>MECHANICAL DESIGN</small><h1>Assembly review</h1><button id=iso>Reset</button> <button id=front>Front</button> <button id=top>Top</button>
<div id=playback hidden><strong id=verdict></strong><label for=position>Cycle time <output id=clock></output></label>
<input id=position type=range min=0 max=1 step=any value=0>
<button id=play>Play</button> <button id=critical>Closest sample</button><p id=readout></p><p id=qualifier></p></div>
<label for=spread>Exploded view</label><input id=spread type=range min=0 max=100 value=0>
<label for=zoom>Zoom</label><input id=zoom type=range min=25 max=350 value=100>
<h3>Occurrences</h3><div id=list></div><p>Toggle visibility or double-click a name to isolate. Drag to orbit. Scroll to zoom.</p><p>Visual review only. Use STEP for measurements.</p></aside></main>
<script>
const parts=%MODEL%, motion=%MOTION%, $=id=>document.getElementById(id), c=$('c'),g=c.getContext('webgl2',{antialias:true});
function shader(type,src){const s=g.createShader(type);g.shaderSource(s,src);g.compileShader(s);if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));return s}
if(!g){$('msg').textContent='Enable WebGL 2 to use this viewer.';throw Error('WebGL 2 unavailable')}
const p=g.createProgram();
g.attachShader(p,shader(g.VERTEX_SHADER,`#version 300 es
layout(location=0) in vec3 pos;uniform vec3 ctr,offset;uniform vec2 pivot;uniform float turn;uniform vec2 a,scale;uniform float depth;out vec3 v;
void main(){vec2 q=pos.xy-pivot;vec2 rotated=mat2(cos(turn),sin(turn),-sin(turn),cos(turn))*q+pivot;vec3 t=vec3(rotated,pos.z)+offset-ctr;float x=cos(a.x)*t.x-sin(a.x)*t.y,y=sin(a.x)*t.x+cos(a.x)*t.y;
v=vec3(x,sin(a.y)*y+cos(a.y)*t.z,cos(a.y)*y-sin(a.y)*t.z);
gl_Position=vec4(v.xy*scale,v.z*depth,1.);}`));
g.attachShader(p,shader(g.FRAGMENT_SHADER,`#version 300 es
precision highp float;in vec3 v;uniform vec3 rgb;out vec4 frag;
void main(){vec3 n=normalize(cross(dFdx(v),dFdy(v)));float d=max(0.,dot(n,normalize(vec3(-.38,.6,.9))));frag=vec4(rgb*(.54+.56*d)+vec3(.16*pow(d,22.)),1.);}`));
g.linkProgram(p);if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));g.useProgram(p);g.enable(g.DEPTH_TEST);g.clearColor(.906,.933,.945,1);
let lo=[Infinity,Infinity,Infinity],hi=lo.map(v=>-v),yaw=motion?-.28:-.65,pitch=motion?1.08:.48;
const u=k=>g.getUniformLocation(p,k);
for(const b of parts){
b.xyz.forEach((v,i)=>{let j=i%3;lo[j]=Math.min(lo[j],v);hi[j]=Math.max(hi[j],v)});
b.vao=g.createVertexArray();g.bindVertexArray(b.vao);g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ARRAY_BUFFER,new Float32Array(b.xyz),g.STATIC_DRAW);g.enableVertexAttribArray(0);g.vertexAttribPointer(0,3,g.FLOAT,false,0,0);
g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ELEMENT_ARRAY_BUFFER,new Uint32Array(b.tri),g.STATIC_DRAW);
const label=document.createElement('label'),box=document.createElement('input'),mark=document.createElement('i');mark.style.background=b.color;box.type='checkbox';box.checked=true;box.onchange=draw;b.box=box;label.append(box,mark,b.id);label.ondblclick=e=>{e.preventDefault();for(const t of parts)t.box.checked=t===b;draw()};$('list').append(label);
}
let cursor=0, playing=false, animation=0, focusPair=null;
const last=motion?motion.frames.length-1:0, duration=motion?motion.frames[last].time_s:0;
function stop(){playing=false;cancelAnimationFrame(animation);$('play').textContent='Play'}
function seek(t,focus=null){focusPair=focus;cursor=Math.max(0,Math.min(1,t));$('position').value=cursor;draw()}
function blend(b,i,f){
 if(!motion || !Object.hasOwn(motion.origins,b.id))return [0,0,0,0];
 const a=motion.poses[i][b.id],z=motion.poses[i+1][b.id];
 return a.map((v,j)=>v+(z[j]-v)*f);
}
if(motion){
 for(const b of parts){
  if(!Object.hasOwn(motion.origins,b.id))continue;
  const p=motion.origins[b.id],min=[Infinity,Infinity],max=[-Infinity,-Infinity];let radius=0;
  for(let i=0;i<b.xyz.length;i+=3){
   const x=b.xyz[i]-p[0],y=b.xyz[i+1]-p[1];radius=Math.max(radius,Math.hypot(x,y));
   min[0]=Math.min(min[0],x);max[0]=Math.max(max[0],x);min[1]=Math.min(min[1],y);max[1]=Math.max(max[1],y)
  }
  let pad=0;
  for(let i=1;i<=last;i++){
   const w=(motion.poses[i][b.id][3]-motion.poses[i-1][b.id][3])*Math.PI/180;
   pad=Math.max(pad,radius*w*w/8)
  }
  for(const pose of motion.poses){
   const q=pose[b.id],a=q[3]*Math.PI/180,c=Math.cos(a),s=Math.sin(a);
   for(const x of [min[0],max[0]])for(const y of [min[1],max[1]]){
    const corner=[p[0]+q[0]+c*x-s*y,p[1]+q[1]+s*x+c*y];
    for(let j=0;j<2;j++){lo[j]=Math.min(lo[j],corner[j]-pad);hi[j]=Math.max(hi[j],corner[j]+pad)}
   }
  }
 }
 $('playback').hidden=false;
 const ok=motion.status==='INTERPOLATED_PATH_CLEAR';
 $('playback').classList.toggle('warn',!ok);
 $('verdict').textContent=ok?'Interpolated path clear':'Motion needs review';
 $('qualifier').textContent='Required gap '+motion.limit+' mm.'+(ok?' Path lower bound '+(Math.floor(motion.bound*1000)/1000).toFixed(3)+' mm.':'')+' Excluded pairs '+motion.excluded+'. Check the physical path separately.';
 $('position').oninput=()=>{stop();seek(Number($('position').value))};
 $('critical').onclick=()=>{stop();$('spread').value=0;const s=motion.closest;for(const b of parts)b.box.checked=true;seek(s.sample_time_s/duration,s)};
 $('play').onclick=()=>{
   if(playing){stop();return}
   if(cursor>=1)cursor=0;
   const start=performance.now()-duration*1000*cursor;
   $('play').textContent='Pause';playing=true;
   function tick(t){seek((t-start)/(1000*duration));if(cursor>=1)stop();else animation=requestAnimationFrame(tick)}
   animation=requestAnimationFrame(tick)
 };
}
const center=lo.map((v,i)=>(v+hi[i])/2),span=Math.hypot(...hi.map((v,i)=>v-lo[i])),travel=Math.max(...parts.map(b=>Math.hypot(...b.offset)));
function draw(){const w=c.width=Math.max(1,Math.round(c.clientWidth*devicePixelRatio)),h=c.height=Math.max(1,Math.round(c.clientHeight*devicePixelRatio));g.viewport(0,0,w,h);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
let e=$('spread').value/100,z=$('zoom').value/100*1.68*Math.min(w,h)/(span+1.6*travel*e),num=0,vol=0;
g.uniform3fv(u('ctr'),center);g.uniform2f(u('a'),yaw,pitch);g.uniform2f(u('scale'),z/w,z/h);g.uniform1f(u('depth'),.75/(span+travel));
const ix=motion?Math.min(last-1,Math.floor(cursor*last)):0, frac=cursor*last-ix, seg=focusPair || motion?.segments[ix];
if(seg){
 $('clock').textContent=(cursor*duration).toFixed(3)+' s';
 $('readout').textContent=seg.body_a+' / '+seg.body_b+' · '+seg.status+' · segment sampled minimum '+seg.sample_min_mm.toFixed(3)+' mm'+(e?' · exploded view':'');
}
for(const b of parts)if(b.box.checked){
 num++;vol+=b.volume;g.bindVertexArray(b.vao);
 const delta=blend(b,ix,frac), piv=motion && Object.hasOwn(motion.origins,b.id)?motion.origins[b.id]:[0,0];
 g.uniform2fv(u('pivot'),piv);g.uniform1f(u('turn'),delta[3]*Math.PI/180);
 g.uniform3fv(u('offset'),b.offset.map((v,i)=>v*e+delta[i]));
 const hot=seg && seg.status!=='CLEAR' && [seg.body_a,seg.body_b].includes(b.id);
 g.uniform3fv(u('rgb'),hot?(b.id===seg.body_a?[.94,.24,.1]:[.97,.57,.1]):b.color.slice(1).match(/../g).map(x=>parseInt(x,16)/255));
 g.drawElements(g.TRIANGLES,b.tri.length,g.UNSIGNED_INT,0)
}
$('msg').textContent=num+' / '+parts.length+' visible   ·   '+vol.toFixed(1)+' mm³ total part volume';}
$('iso').onclick=()=>{stop();focusPair=null;cursor=0;$('position').value=0;yaw=motion?-.28:-.65;pitch=motion?1.08:.48;$('spread').value=0;$('zoom').value=100;for(const b of parts)b.box.checked=true;draw()};
$('top').onclick=()=>{yaw=0;pitch=Math.PI/2;draw()};$('front').onclick=()=>{yaw=pitch=0;draw()};
$('spread').oninput=$('zoom').oninput=draw;c.onpointerdown=e=>c.setPointerCapture(e.pointerId);c.onpointermove=e=>{if(c.hasPointerCapture(e.pointerId)){yaw+=e.movementX*.01;pitch+=e.movementY*.01;draw()}};
c.onwheel=e=>{e.preventDefault();$('zoom').value=Number($('zoom').value)*Math.exp(-.001*e.deltaY);draw()};window.onresize=draw;draw()
</script></html>"""
if __name__ == "__main__":
    run(solve)
