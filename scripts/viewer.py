"""Write a standalone local WebGL inspection viewer from CAD tessellations."""

import json, re
import numpy as np
from caseio import check, fields, scalar, run
from dfx_common import rows, unique
from cad import inspect_step, metrics

PALETTE = ["#167c82", "#99b8c8", "#e09042", "#527387", "#b85534", "#438676"]


def render(parts, path, offsets=None, colors=None):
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
        PAGE.replace("%MODEL%", json.dumps(data, separators=(",", ":"), allow_nan=False)),
        encoding="utf8",
    )
    return dict(parts=len(data), triangles=sum(len(b["tri"]) // 3 for b in data))


def solve(c, out, base):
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
*{box-sizing:border-box}body{margin:0;background:#e7eef1;color:#193445;font:15px system-ui}main{display:grid;grid-template-columns:1fr 272px;height:100dvh}section{position:relative;min-width:0;min-height:0}canvas{display:block;width:100%;height:100%;touch-action:none;cursor:grab}aside{background:#fff;padding:24px;overflow:auto}label{display:block;margin:16px 0 6px}h1{font-size:23px;letter-spacing:-.6px;margin:8px 0 24px}small{letter-spacing:1.2px;font-weight:bold;color:#146768}p{font-size:13px;color:#476375}button,input{accent-color:#096766}button{border:1px solid #bbced2;background:white;color:#164559;border-radius:6px;padding:8px;cursor:pointer}button:hover{background:#ebf6f6}input[type=range]{width:100%}i{display:inline-block;width:10px;height:10px;margin-right:7px;border-radius:50%}#msg{position:absolute;left:18px;bottom:12px;font-size:13px}
@media(max-width:650px){main{grid-template-columns:1fr;grid-template-rows:55dvh 45dvh}aside{padding:12px 20px}h1{margin:2px 0}}</style>
<main><section><canvas id=c></canvas><div id=msg role=status>WebGL 2 required for local viewing</div></section>
<aside><small>MECHANICAL DESIGN</small><h1>Assembly review</h1><button id=iso>Reset</button> <button id=front>Front</button> <button id=top>Top</button>
<label for=spread>Exploded view</label><input id=spread type=range min=0 max=100 value=0>
<label for=zoom>Zoom</label><input id=zoom type=range min=25 max=350 value=100>
<h3>Occurrences</h3><div id=list></div><p>Toggle visibility or double-click a name to isolate. Drag to orbit. Scroll to zoom.</p><p>Visual review only. Use STEP for measurements.</p></aside></main>
<script>
const parts=%MODEL%, $=id=>document.getElementById(id), c=$('c'),g=c.getContext('webgl2',{antialias:true});
function shader(type,src){const s=g.createShader(type);g.shaderSource(s,src);g.compileShader(s);if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw Error(g.getShaderInfoLog(s));return s}
const p=g.createProgram();
g.attachShader(p,shader(g.VERTEX_SHADER,`#version 300 es
layout(location=0) in vec3 pos;uniform vec3 ctr,offset;uniform vec2 a,scale;uniform float depth;out vec3 v;
void main(){vec3 t=pos+offset-ctr;float x=cos(a.x)*t.x-sin(a.x)*t.y,y=sin(a.x)*t.x+cos(a.x)*t.y;
v=vec3(x,sin(a.y)*y+cos(a.y)*t.z,cos(a.y)*y-sin(a.y)*t.z);
gl_Position=vec4(v.xy*scale,v.z*depth,1.);}`));
g.attachShader(p,shader(g.FRAGMENT_SHADER,`#version 300 es
precision highp float;in vec3 v;uniform vec3 rgb;out vec4 frag;
void main(){vec3 n=normalize(cross(dFdx(v),dFdy(v)));float d=max(0.,dot(n,normalize(vec3(-.38,.6,.9))));frag=vec4(rgb*(.54+.56*d)+vec3(.16*pow(d,22.)),1.);}`));
g.linkProgram(p);if(!g.getProgramParameter(p,g.LINK_STATUS))throw Error(g.getProgramInfoLog(p));g.useProgram(p);g.enable(g.DEPTH_TEST);g.clearColor(.906,.933,.945,1);
let lo=[Infinity,Infinity,Infinity],hi=lo.map(v=>-v),yaw=-.65,pitch=.48;
const u=k=>g.getUniformLocation(p,k);
for(const b of parts){
b.xyz.forEach((v,i)=>{let j=i%3;lo[j]=Math.min(lo[j],v);hi[j]=Math.max(hi[j],v)});
b.vao=g.createVertexArray();g.bindVertexArray(b.vao);g.bindBuffer(g.ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ARRAY_BUFFER,new Float32Array(b.xyz),g.STATIC_DRAW);g.enableVertexAttribArray(0);g.vertexAttribPointer(0,3,g.FLOAT,false,0,0);
g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,g.createBuffer());g.bufferData(g.ELEMENT_ARRAY_BUFFER,new Uint32Array(b.tri),g.STATIC_DRAW);
const label=document.createElement('label'),box=document.createElement('input'),mark=document.createElement('i');mark.style.background=b.color;box.type='checkbox';box.checked=true;box.onchange=draw;b.box=box;label.append(box,mark,b.id);label.ondblclick=e=>{e.preventDefault();for(const t of parts)t.box.checked=t===b;draw()};$('list').append(label);
}
const center=lo.map((v,i)=>(v+hi[i])/2),span=Math.hypot(...hi.map((v,i)=>v-lo[i])),travel=Math.max(...parts.map(b=>Math.hypot(...b.offset)));
function draw(){const w=c.width=Math.max(1,Math.round(c.clientWidth*devicePixelRatio)),h=c.height=Math.max(1,Math.round(c.clientHeight*devicePixelRatio));g.viewport(0,0,w,h);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
let e=$('spread').value/100,z=$('zoom').value/100*1.68*Math.min(w,h)/(span+1.6*travel*e),num=0,vol=0;
g.uniform3fv(u('ctr'),center);g.uniform2f(u('a'),yaw,pitch);g.uniform2f(u('scale'),z/w,z/h);g.uniform1f(u('depth'),.75/(span+travel));
for(const b of parts)if(b.box.checked){num++;vol+=b.volume;g.bindVertexArray(b.vao);g.uniform3fv(u('offset'),b.offset.map(v=>v*e));g.uniform3fv(u('rgb'),b.color.slice(1).match(/../g).map(x=>parseInt(x,16)/255));g.drawElements(g.TRIANGLES,b.tri.length,g.UNSIGNED_INT,0)}
$('msg').textContent=num+' / '+parts.length+' visible   ·   '+vol.toFixed(1)+' mm³ total part volume';}
$('iso').onclick=()=>{yaw=-.65;pitch=.48;$('spread').value=0;$('zoom').value=100;for(const b of parts)b.box.checked=true;draw()};
$('top').onclick=()=>{yaw=0;pitch=Math.PI/2;draw()};$('front').onclick=()=>{yaw=pitch=0;draw()};
$('spread').oninput=$('zoom').oninput=draw;c.onpointerdown=e=>c.setPointerCapture(e.pointerId);c.onpointermove=e=>{if(c.hasPointerCapture(e.pointerId)){yaw+=e.movementX*.01;pitch+=e.movementY*.01;draw()}};
c.onwheel=e=>{e.preventDefault();$('zoom').value=Number($('zoom').value)*Math.exp(-.001*e.deltaY);draw()};window.onresize=draw;draw()
</script></html>"""
if __name__ == "__main__":
    run(solve)
