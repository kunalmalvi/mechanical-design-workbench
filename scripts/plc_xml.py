"""Read-only inventory of PLCopen TC6 XML projects. No imports into a runtime."""
import re,collections
import xml.etree.ElementTree as ET
from caseio import check,fields,run
from plc_io import export_csv

def solve(c,out,base):
    """Inventory program units, bodies, symbols, tasks and graphical references in UTF-8 TC6 XML."""
    fields(c,"file")
    f=base/c["file"]
    check(f.stat().st_size<=32*1024*1024,"split the XML into project units")
    raw=f.read_bytes().decode("utf-8-sig")
    check("\0" not in raw and not re.search(r"<!\s*(DOCTYPE|ENTITY)",raw,re.I),"use plain UTF-8 XML without DTD or entity declarations")
    root=ET.fromstring(raw)
    match=re.fullmatch(r"\{(https?://www\.plcopen\.org/xml/tc6[_0-9.]*)\}project",root.tag)
    check(match,"expected PLCopen TC6 project namespace, use native parser for another dialect")
    ns="{"+match[1]+"}"
    def tag(e): return e.tag[len(ns):] if e.tag.startswith(ns) else ""
    units=root.findall("./"+ns+"types/"+ns+"pous/"+ns+"pou")
    check(units,"no project POUs found")
    issues=[]; symbols=[]; bodies=[]; tasks=[]; links=[]; languages=collections.Counter()
    def inspect_vars(parent,scope):
        if parent is None: return
        known=set()
        for section in parent:
            if not tag(section).endswith("Vars"): continue
            for v in section.findall(ns+"variable"):
                name=v.get("name","")
                if not name or name.casefold() in known: issues.append(f"{scope} blank or duplicate symbol {name}")
                known.add(name.casefold())
                t=v.find(ns+"type"); datatype=""
                if t is not None and len(t): datatype=t[0].get("name",tag(t[0]))
                symbols.append(dict(scope=scope,section=tag(section),name=name,datatype=datatype,
                                    address=v.get("address",""),retain=section.get("retain","")))
    names=set()
    for pou in units:
        name=pou.get("name","")
        if not name or name.casefold() in names: issues.append("blank or duplicate unit "+name)
        names.add(name.casefold())
        inspect_vars(pou.find(ns+"interface"),name)
        parts=[pou]+pou.findall(ns+"actions/"+ns+"action")+pou.findall(ns+"transitions/"+ns+"transition")
        for part in parts:
            scope=name if part is pou else name+"/"+tag(part)+"/"+part.get("name","")
            for body in part.findall(ns+"body"):
                for impl in body:
                    lang=tag(impl)
                    if lang in ("documentation","addData"): continue
                    lang=lang or "extension"
                    languages[lang]+=1; ids=set(); nodes=[]; textfile=""
                    if lang in ("ST","IL"):
                        textfile=f"body_{len(bodies)+1:04d}.txt"
                        (out/textfile).write_text("".join(impl.itertext()),encoding="utf-8")
                    if lang in ("LD","FBD","SFC"):
                        for node in impl:
                            key=node.get("localId")
                            if key is None: continue
                            if key in ids: issues.append(f"{scope} duplicate graphics localId {key}")
                            ids.add(key); nodes.append(node)
                        for node in nodes:
                            for ref in node.iter(ns+"connection"):
                                source=ref.get("refLocalId","")
                                if source not in ids: issues.append(f"{scope} unresolved source {source} to {node.get('localId')}")
                                links.append(dict(scope=scope,language=lang,source=source,destination=node.get("localId"),
                                                  destination_type=tag(node),formal_parameter=ref.get("formalParameter","")))
                    bodies.append(dict(scope=scope,kind=pou.get("pouType",""),language=lang,nodes=len(nodes),textfile=textfile))
    for cfg in root.iter(ns+"configuration"):
        cname=cfg.get("name","")
        inspect_vars(cfg,cname)
        for res in cfg.findall(ns+"resource"):
            scope=cname+"/"+res.get("name","")
            inspect_vars(res,scope)
            for task in res.findall(ns+"task")+[res]:
                instances=task.findall(ns+"pouInstance")
                if task is res and not instances: continue
                for inst in instances or [{}]:
                    target=inst.get("typeName","")
                    if target and target.casefold() not in names: issues.append(f"{scope} confirm external task type {target}")
                    tasks.append(dict(scope=scope,task=task.get("name","") if task is not res else "",
                                      interval=task.get("interval",""),priority=task.get("priority",""),
                                      trigger=task.get("single",""),instance=inst.get("name",""),program=target))
    check(bodies,"no readable POU bodies")
    for file,keys,data in [
        ("bodies","scope kind language nodes textfile",bodies),
        ("symbols","scope section name datatype address retain",symbols),
        ("links","scope language source destination destination_type formal_parameter",links),
        ("tasks","scope task interval priority trigger instance program",tasks)]:
        export_csv(out/(file+".csv"),keys.split(),data)
    return dict(namespace=match[1],pou_count=len(units),languages=dict(languages),symbol_count=len(symbols),
                connection_count=len(links),task_binding_rows=len(tasks),issue_count=len(issues),
                issues=issues,scope="Partial static TC6 inventory. Review native extensions, pin semantics, original text, execution order, task scheduling and hardware in the source project.")

if __name__=="__main__": run(solve)
