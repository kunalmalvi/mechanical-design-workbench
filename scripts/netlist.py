"""Generate a KiCad-compatible connectivity netlist from explicit part and pin records via SKiDL."""
import os,sys,subprocess,re
from pathlib import Path
from caseio import run,load,fields,check

def generate():
    from skidl import Part,Net,ERC,generate_netlist
    data=load("case.json")
    parts={}
    for item in data["components"]:
        ref=item["ref"]
        parts[ref]=Part(item["library"],item["symbol"],ref=ref,value=item["value"],
                        footprint=item["footprint"],tag=ref)
    for name,pins in data["nets"].items():
        wire=Net(name)
        for pin in pins:
            ref,num=pin.split(".",1)
            pad=parts[ref][num]
            check(str(pad.num)==num,"pin alias mismatch "+pin)
            wire+=pad
    ERC()
    generate_netlist(file_="design.net")

def solve(c,out,base):
    """Build a netlist from local symbol libraries, recording ERC and generator messages."""
    fields(c,"components nets")
    refs=set(); used=set()
    for d in c["components"]:
        fields(d,"ref library symbol value footprint")
        ref=d["ref"]
        check(re.fullmatch(r"[A-Za-z]+[1-9]\d*",ref) and ref not in refs,"bad or duplicate reference")
        check(all(isinstance(v,str) and v.strip() for v in d.values()),"incomplete part")
        check(re.fullmatch(r"[\w+-]+",d["library"]) and ":" in d["footprint"],"verify library and footprint")
        refs.add(ref)
    for name,pins in c["nets"].items():
        check(name.strip() and len(pins)>=2,"require named nets and at least two terminals")
        for pin in pins:
            check(pin.split(".")[0] in refs and "." in pin and pin not in used,"unknown or repeated pin "+pin)
            used.add(pin)
    check(refs and {pin.split(".")[0] for pin in used}==refs,"orphaned component")
    footprint_root=os.environ.get("KICAD10_FOOTPRINT_DIR")
    verified=[]
    if footprint_root:
        for part in c["components"]:
            lib,stem=part["footprint"].split(":",1)
            check(all(re.fullmatch(r"[a-zA-Z0-9_.+-]+",v) for v in (lib,stem)),"invalid footprint")
            path=Path(footprint_root)/(lib+".pretty")/(stem+".kicad_mod")
            check(path.is_file(),"missing footprint "+part["footprint"])
            verified.append(part["ref"])
    log=out/"skidl.log"
    with log.open("w") as fp:
        subprocess.run([sys.executable,str(Path(__file__).resolve()),"--emit"],cwd=out,
                       timeout=180,stdout=fp,stderr=subprocess.STDOUT,check=True)
    data=(out/"design.net").read_text()
    check(all('ref "'+r+'"' in data for r in refs),"verify netlist references")
    lines=log.read_text(errors="replace").splitlines()
    errors=[s for s in lines if re.match(r"^(ERC )?ERROR:",s)]
    warnings=[s for s in lines if re.match(r"^(ERC )?WARNING:",s)]
    check(any("ERC" in s for s in lines),"verify ERC output")
    return dict(local_footprints_found=verified,components=len(refs),nets=len(c["nets"]),terminals=len(used),
                warning_count=len(warnings),error_count=len(errors),warnings=warnings,errors=errors,
                scope="Connection netlist only. Check unassigned pins, ERC log, library mapping, native schematic and physical layout separately.")

if __name__=="__main__":
    if sys.argv[1:]==["--emit"]: generate()
    else: run(solve)
