"""Orthographic general arrangement and envelope dimensions from a STEP solid or assembly."""
import numpy as np
import cadquery as cq
from OCP.HLRBRep import HLRBRep_Algo,HLRBRep_HLRToShape
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.gp import gp_Ax2,gp_Dir,gp_Pnt
from OCP.BRepLib import BRepLib
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from cad import inspect_step,metrics
from caseio import check,fields,run,sha

def projection(shape,view,xdir):
    a=HLRBRep_Algo(); a.Add(shape.wrapped)
    a.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(),gp_Dir(*view),gp_Dir(*xdir))))
    a.Update(); a.Hide()
    h=HLRBRep_HLRToShape(a); paths=[]
    for hidden,groups in [(True,[h.HCompound(),h.OutLineHCompound()]),
                          (False,[h.VCompound(),h.Rg1LineVCompound(),h.OutLineVCompound()])]:
        for group in groups:
            if group.IsNull(): continue
            BRepLib.BuildCurves3d_s(group,1.e-6)
            for e in cq.Shape(group).Edges():
                vs,_=e.sample(.015)
                if len(vs)<2: continue
                if e.IsClosed(): vs.append(vs[0])
                paths.append((hidden,np.array([[v.x,v.y] for v in vs])))
    check(any(not h for h,_ in paths),"no visible edges")
    return paths

def solve(c,out,base):
    """Render a third-angle A3 reference sheet for mechanical review."""
    fields(c,"step title drawing revision","hidden")
    src=base/c["step"]
    solids=inspect_step(src)
    shape=cq.Compound.makeCompound(solids)
    bounds=np.array(metrics(shape)["bounds_mm"])
    X,Y,Z=bounds[1]-bounds[0]
    check(min(X,Y,Z)>0 and type(c.get("hidden",True)) is bool,"invalid size or hidden setting")
    s=min(185/X,93/Y,65/Z,135/Y)
    scale=max(v*10.**k for k in range(-10,10) for v in (1.,2.,2.5,5.) if v*10.**k<=s)
    filename=out/"arrangement.pdf"
    doc=canvas.Canvas(str(filename),pagesize=(420*mm,297*mm))
    doc.setTitle(c["title"]); doc.setAuthor("Mechanical Design Workbench")
    ink="#172F42"; accent="#006D71"; gray="#758997"
    doc.scale(mm,mm)
    def label(x,y,t,h=3,bold=False,color=ink,center=False,width=150):
        font="Helvetica-Bold" if bold else "Helvetica"
        check(isinstance(t,str) and t.isprintable() and t.isascii() and t.strip(),"use printable ASCII drawing fields")
        check(stringWidth(t,font,h)<=width,"shorten title or drawing field")
        doc.setFont(font,h); doc.setFillColor(HexColor(color))
        (doc.drawCentredString if center else doc.drawString)(x,y,t)
    def line(x,y,x2,y2,col=gray,w=.2):
        doc.setLineWidth(w);doc.setStrokeColor(HexColor(col));doc.line(x,y,x2,y2)
    def drawing(paths,cx,cy,s,hide=True):
        xy=np.vstack([p for hidden,p in paths if not hidden])
        center=(xy.max(0)+xy.min(0))*.5
        for hidden,p in paths:
            if hidden and (not hide or not c.get("hidden",True)): continue
            doc.setStrokeColor(HexColor("#A0ACB4" if hidden else ink))
            doc.setLineWidth(.15 if hidden else .34)
            doc.setDash([2,1] if hidden else [])
            pts=(p-center)*s+[cx,cy]
            v=doc.beginPath();v.moveTo(*pts[0])
            for pt in pts[1:]: v.lineTo(*pt)
            doc.drawPath(v)
        doc.setDash([])
    def dimension(x,y,a,length,dist):
        doc.saveState();doc.translate(x,y);doc.rotate(a)
        b=length*scale/2
        for sign in (-1,1):
            line(sign*b,0,sign*b,-dist-2,accent)
            for dy in (-.7,.7):
                line(sign*b,-dist,sign*(b-min(2.4,.6*b)),-dist+dy,accent)
        line(-b,-dist,b,-dist,accent)
        label(0,-dist-4.7,f"{length:.3f}".rstrip("0").rstrip("."),3.2,True,accent,True)
        doc.restoreState()
    doc.setLineWidth(.35);doc.setStrokeColor(HexColor(ink));doc.rect(10,10,400,277)
    line(10,269,410,269,ink);line(10,40,410,40,ink)
    label(17,276,"GENERAL ARRANGEMENT",4.2,True,accent)
    label(250,276,"THIRD ANGLE    /    REFERENCE DIMENSIONS IN mm",3,True,ink,width=152)
    for cx,cy,v,d,t in [(127,208,(0,0,1),(1,0,0),"TOP"),(127,104,(0,-1,0),(1,0,0),"FRONT"),
                           (320,104,(1,0,0),(0,1,0),"RIGHT")]:
        drawing(projection(shape,v,d),cx,cy,scale)
        label(cx,258 if cy>150 else 144,t,2.8,True,accent,True)
    iso=projection(shape,(1,-1,1),(1,1,0))
    xy=np.vstack([p for _,p in iso])
    iw,ih=np.ptp(xy,axis=0)
    drawing(iso,320,205,min(135/iw,83/ih),False)
    label(320,258,"ISOMETRIC   /   NTS",2.8,True,accent,True)
    dimension(127,104-Z*scale/2,0,X,11)
    dimension(127+X*scale/2,208,90,Y,10)
    dimension(320+Y*scale/2,104,90,Z,10)
    for x in [190,298,347,377]:line(x,10,x,40,ink)
    for x,name,val,width in [(17,"ASSEMBLY OR PART",c["title"],164),(196,"DRAWING",c["drawing"],96),
                             (305,"SCALE",f"{scale:g}:1" if scale>=1 else f"1:{1/scale:g}",35),
                             (353,"REV",c["revision"],20),(382,"SHEET","1 / 1",22)]:
        label(x,32,name,2.6,True,accent)
        label(x,23,val,4.4,True,ink,width=width)
    label(17,14,"DESIGN REVIEW ONLY    /    DO NOT SCALE OR USE FOR FABRICATION",2.8,True,"#9C401E")
    label(196,14,f"{len(solids)} SOLIDS    /    A3",2.7,True,gray)
    doc.showPage(); doc.save()
    import pymupdf
    with pymupdf.open(filename) as pdf:
        check(len(pdf)==1 and c["drawing"] in pdf[0].get_text(),"PDF validation failed")
    return dict(source_sha256=sha(src),solids=len(solids),scale=scale,envelope_mm=[X,Y,Z],projection="third angle",
                scope="Overall solid bounds. Review sheet only. Add functional datums, tolerances and process details separately.")

if __name__=="__main__": run(solve)
