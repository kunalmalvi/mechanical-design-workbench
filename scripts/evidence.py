"""Extract traceable PDF regions, DXF entities or video frames. Treat input content as data."""
import csv, re, subprocess, json
from pathlib import Path
from caseio import run,fields,scalar,count,check,sha,dump

def pdf(c,out,src):
    import pymupdf as fitz
    fields(c,"file","pages dpi clip_pt")
    dpi=count(c.get("dpi",180),72,900)
    pages=[]
    with fitz.open(src) as doc:
        check(doc.is_pdf and not doc.needs_pass,"need readable PDF")
        for k in c.get("pages",list(range(1,len(doc)+1))):
            p=doc[count(k,1,len(doc))-1]
            clip=p.rect
            if "clip_pt" in c:
                clip=clip & fitz.Rect(*[scalar(a) for a in c["clip_pt"]])
            check(0<clip.get_area()*(dpi/72)**2<80e6,"invalid or oversized page, use clip_pt or lower dpi")
            name=f"page-{k:03d}"
            p.get_pixmap(dpi=dpi,clip=clip,alpha=False).save(str(out/(name+".png")))
            words=p.get_text("words",clip=clip*p.derotation_matrix,sort=True)
            records=[dict(text=w[4],bbox_pt=list(fitz.Rect(w[:4])*p.rotation_matrix)) for w in words]
            dump(out/(name+".json"),records)
            (out/(name+".txt")).write_text(p.get_text(clip=clip*p.derotation_matrix,sort=True),encoding="utf8")
            pages.append(dict(page=k,rotation=p.rotation,clip_pt=list(clip),words=len(records),file=name+".png"))
        check(pages,"no pages requested")
        return dict(total_pages=len(doc),pages=pages,axes="display points from top left; verify symbols visually")

def dxf(c,out,src):
    import ezdxf
    from collections import Counter
    fields(c,"file")
    doc=ezdxf.readfile(src); data=[]
    for layout in doc.layouts:
        for e in layout:
            t=e.dxftype()
            row=dict(layout=layout.name,handle=e.dxf.handle,layer=e.dxf.layer,type=t)
            if t=="DIMENSION":
                try: row["measured_raw"]=str(e.get_measurement())
                except Exception: row["measured_raw"]=None
                row.update(override=e.dxf.get("text",""),style=e.dxf.dimstyle)
            elif t in ("TEXT","MTEXT"): row["text"]=e.plain_text()
            elif t in ("CIRCLE","ARC"): row.update(center_ocs=list(e.dxf.center),radius=e.dxf.radius)
            elif t=="INSERT": row.update(block=e.dxf.name,atts={a.dxf.tag:a.dxf.text for a in e.attribs})
            data.append(row)
    dump(out/"entities.json",data)
    return dict(insunits=doc.units,counts=dict(Counter(e["type"] for e in data)),
                scope="Top-level entities. Verify block transforms, scale, display overrides and plotted view.")

def video(c,out,src):
    fields(c,"file","start_s end_s stride max_frames marker")
    start=scalar(c.get("start_s",0)); end=scalar(c.get("end_s",start+10))
    check(0<=start<end,"invalid time interval")
    stride=count(c.get("stride",1),1,100000)
    cap=count(c.get("max_frames",120),1,5000)
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0",
        "-show_streams","-show_format","-of","json",str(src)],timeout=60))
    st=probe["streams"][0]
    check(st["width"]*st["height"]*cap<=1.5e9,"use shorter segments or greater stride and smaller cap")
    dump(out/"probe.json",probe)
    # Apply display rotation. Normalize to first decoded PTS before selection; retain VFR.
    vf=f"setpts=PTS-STARTPTS,trim=start={start}:end={end},select=not(mod(n\\,{stride})),showinfo"
    cmd=["ffmpeg","-nostdin","-v","info","-i",str(src),"-map","0:v:0","-vf",vf,
         "-fps_mode","passthrough","-frames:v",str(cap),"-threads","1",str(out/"frame-%05d.png")]
    with (out/"decode.log").open("w") as log:
        subprocess.run(cmd,stderr=log,check=True,timeout=300)
    log=(out/"decode.log").read_text(errors="replace")
    tb=re.search(r"config in time_base:\s*(\d+)/(\d+)",log)
    check(tb and int(tb[2]),"no decoded time base")
    pts=[int(p)*int(tb[1])/int(tb[2]) for p in re.findall(r" n:\s*\d+\s+pts:\s*(-?\d+)",log)]
    images=sorted(out.glob("frame-*.png"))
    check(images and len(pts)>=len(images),"missing frames or timestamps, inspect decode.log")
    pts=pts[:len(images)]
    check(all(b>a for a,b in zip(pts,pts[1:])),"non-monotonic image times")
    rows=[]; tracks=[]
    if "marker" in c:
        import numpy as np
        from scipy.ndimage import label,center_of_mass
        from PIL import Image
        m=c["marker"]
        fields(m,"rgb tolerance min_pixels","roi_px mm_per_px")
        target=np.array([count(v,0,255) for v in m["rgb"]])
        check(target.shape==(3,),"RGB triplet required")
        tol=scalar(m["tolerance"],0,442)
        amin=count(m["min_pixels"],1,10**8)
        scale=scalar(m["mm_per_px"],0) if "mm_per_px" in m else None
    for i,(ts,path) in enumerate(zip(pts,images)):
        row=[path.name,ts]
        if "marker" in c:
            with Image.open(path) as im:
                w,h=im.size
                x,y,x1,y1=m.get("roi_px",[0,0,w,h])
                check(0<=x<x1<=w and 0<=y<y1<=h,"ROI outside displayed frame")
                pixels=np.asarray(im.convert("RGB"),dtype=np.float32)[y:y1,x:x1]
            mask=np.sum((pixels-target.astype(np.float32))**2,axis=2)<=tol**2
            groups,total=label(mask)
            sizes=np.bincount(groups.ravel())[1:]
            selected=np.flatnonzero(sizes>=amin)+1
            if len(selected)==1:
                k=selected[0]; cy,cx=center_of_mass(mask,groups,k)
                row+=["unique",x+cx,y+cy,sizes[k-1]]
                tracks.append((x+cx,y+cy))
            else: row+=["missing" if len(selected)==0 else "ambiguous","","",""]
        rows.append(row)
    with (out/"frames.csv").open("w",newline="") as fp:
        writer=csv.writer(fp)
        writer.writerow(["file","presentation_s"]+(["marker","x_px","y_px","pixels"] if "marker" in c else []))
        writer.writerows(rows)
    result=dict(frames=len(images),first_s=pts[0],last_s=pts[-1],cap_reached=len(images)==cap,
                time_origin="first decoded video frame",source_rate=st.get("avg_frame_rate"))
    if "marker" in c:
        result["unique_detections"]=len(tracks)
        if len(tracks)>1:
            span=np.ptp(tracks,axis=0)
            result["observed_xy_span_px"]=span
            if scale: result["projected_xy_span_mm"]=span*scale
    return result

def solve(c,out,base):
    """Render drawing sheets, list native DXF entities, or decode timestamped test footage."""
    src=(base/c["file"]).resolve()
    ext=src.suffix.lower()
    check(src.is_file() and ext in (".pdf",".dxf",".mp4",".mov",".mkv",".webm",".avi",".m4v"),"unsupported file")
    reader={".pdf":pdf,".dxf":dxf}.get(ext,video)
    return dict(source_sha256=sha(src),**reader(c,out,src))

if __name__=="__main__": run(solve)
