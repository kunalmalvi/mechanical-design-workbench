"""Generate an IEC Structured Text cyclic sequence and independent, scan-indexed acceptance vectors."""
from caseio import check,fields,count
from plc_io import ident,export_csv

BASE = ["PermitOK","StartReq","StopReq","ResetReq","DeviceFault"]
STATUS = ["StateCode","AlarmCode","BusyStatus","DoneStatus","Faulted"]

def code(i):
    return 100+i

def validate(c):
    fields(c,"scan_ms steps","scenarios exclusive_outputs compile tags bindings")
    period=count(c["scan_ms"],1,60000)
    check(c.get("compile","auto") in ("auto","required","off"),"compile must be auto, required or off")
    steps=c["steps"]
    check(isinstance(steps,list) and 1<=len(steps)<=128,"supply 1 to 128 sequence steps")
    seen=set()
    def collect(names,s):
        check(s.lower() not in names or s==names[s.lower()],"inconsistent signal case "+s)
        names[s.lower()]=s
    inp={}; out={}
    for s in steps:
        fields(s,"name feedback outputs timeout_ms")
        name=ident(s["name"]).lower()
        check(name not in seen,"duplicate step name")
        seen.add(name)
        collect(inp,ident(s["feedback"]))
        check(isinstance(s["outputs"],list) and len(s["outputs"])==len(set(s["outputs"])),"give unique outputs per step")
        for y in s["outputs"]: collect(out,ident(y))
        check(count(s["timeout_ms"],period,2147483647)%period==0,"timeout must be a whole number of scheduled task periods")
    check(out and len(inp)+len(out)<=256,"require commands and at most 256 total process signals")
    check(isinstance(c.get("exclusive_outputs",[]),list),"exclusive_outputs must be a list")
    for group in c.get("exclusive_outputs",[]):
        check(isinstance(group,list) and len(set(group))==len(group)>=2 and set(group)<=set(out.values()),"invalid exclusion group")
        for s in steps:
            check(len(set(group).intersection(s["outputs"]))<=1,"mutually exclusive commands in "+s["name"])
    check(isinstance(c.get("scenarios",[]),list),"scenarios must be a list")
    return BASE+["In_"+v for v in inp.values()],STATUS+["Cmd_"+v for v in out.values()]

def render(c,inputs,outputs,out):
    steps=c["steps"]; cycle=c["scan_ms"]
    body=[f"(* Standard process control only. One non-retained instance, called every {cycle} ms. *)",
          "FUNCTION_BLOCK FB_MachineSequence","VAR_INPUT"]
    body.extend(f"    {x} : BOOL;" for x in inputs)
    body+=["END_VAR","VAR_OUTPUT","    StateCode : INT := 0;","    AlarmCode : INT := 0;"]
    body.extend(f"    {x} : BOOL := FALSE;" for x in outputs[2:])
    body+=["END_VAR","VAR","    ElapsedTicks : DINT := 0;","    PrevReset : BOOL := FALSE;",
           "    ResetRise : BOOL := FALSE;","    SeenLow : BOOL := FALSE;","END_VAR","",
           "ResetRise := ResetReq AND NOT PrevReset;","PrevReset := ResetReq;",
           "IF StateCode = 900 THEN",
           "    IF ResetRise AND PermitOK AND NOT DeviceFault AND NOT StopReq AND NOT StartReq THEN",
           "        StateCode := 0; AlarmCode := 0;","    END_IF;",
           "ELSIF DeviceFault THEN","    StateCode := 900; AlarmCode := 1;",
           f"ELSIF (StateCode >= 100) AND (StateCode <= {code(len(steps)-1)}) AND NOT PermitOK THEN",
           "    StateCode := 900; AlarmCode := 2;",
           "ELSIF StopReq OR ResetReq OR NOT PermitOK THEN","    StateCode := 0;",
           "ELSE","    CASE StateCode OF","        0, 20:",
           "            IF NOT StartReq THEN StateCode := 10; END_IF;",
           "        10:","            IF StartReq THEN","                StateCode := 100;",
           "                ElapsedTicks := 0;",f"                SeenLow := NOT In_{steps[0]['feedback']};","            END_IF;"]
    alarms=[(1,"Device fault"),(2,"Running permit lost"),(3,"Unexpected state")]
    states=[(0,"Hold"),(10,"Ready"),(20,"Done"),(900,"Fault")]
    for i,s in enumerate(steps):
        fb="In_"+s["feedback"]; timeout=s["timeout_ms"]//cycle
        nxt=code(i+1) if i+1<len(steps) else 20
        alarms.append((code(i),f"{s['name']} timeout waiting for a fresh {fb}"))
        states.append((code(i),s["name"]))
        body+=[f"        {code(i)}: (* {s['name']} *)",
               "            ElapsedTicks := ElapsedTicks + 1;",
               f"            IF NOT {fb} THEN SeenLow := TRUE; END_IF;",
               f"            IF SeenLow AND {fb} THEN",
               f"                StateCode := {nxt};","                ElapsedTicks := 0;"]
        if nxt!=20: body.append(f"                SeenLow := NOT In_{steps[i+1]['feedback']};")
        body+=[f"            ELSIF ElapsedTicks >= DINT#{timeout} THEN",
               f"                StateCode := 900; AlarmCode := {code(i)};","            END_IF;"]
    body+=["        ELSE","            StateCode := 900; AlarmCode := 3;","    END_CASE;","END_IF;","",
           f"BusyStatus := (StateCode >= 100) AND (StateCode <= {code(len(steps)-1)});",
           "DoneStatus := StateCode = 20;","Faulted := StateCode = 900;"]
    for y in outputs[len(STATUS):]:
        expr=" OR\n        ".join(f"(StateCode = {code(i)})" for i,s in enumerate(steps) if y[4:] in s["outputs"])
        body.append(f"{y} := {expr};")
    body.append("END_FUNCTION_BLOCK")
    (out/"sequence.st").write_text("\n".join(body)+"\n",encoding="ascii")
    write_exchange(out)
    export_csv(out/"states.csv",["code","state","outputs","feedback","timeout_ms"],[
        dict(code=n,state=s,**(dict(outputs=" ".join("Cmd_"+a for a in steps[n-100]["outputs"]),
            feedback="In_"+steps[n-100]["feedback"],timeout_ms=steps[n-100]["timeout_ms"]) if 100<=n<900 else {})) for n,s in sorted(states)])
    export_csv(out/"alarms.csv",["code","first_out"],[dict(code=k,first_out=v) for k,v in alarms])
    export_csv(out/"interface.csv",["name","direction","type"],[
        dict(name=x,direction="IN" if x in inputs else "OUT",type="INT" if x in STATUS[:2] else "BOOL") for x in inputs+outputs])

def vectors(c,inputs,outputs):
    """Hand-defined events and expected post-scan states. Never use observed outputs as expected values."""
    steps=c["steps"]; n=len(steps); total=0; names=set()
    def row(state,*high,alarm=0,permit=True):
        return (state,alarm,set(high)|({"PermitOK"} if permit else set()))
    ready=row(10); start=row(100,"StartReq"); stopped=row(0,"StopReq"); hold=row(0,"StartReq")
    def fb(i): return "In_"+steps[i]["feedback"]
    def enter(i,extra=()):
        if i==0: return row(100,"StartReq",*extra)
        return row(code(i),fb(i-1),*extra)
    def fresh(i): return i==0 or fb(i)!=fb(i-1)
    def success(i,held=False):
        return row(code(i+1) if i+1<n else 20,fb(i),*(["StartReq"] if held else []))
    def cases():
        yield "ColdStart",[hold,hold,ready,start,stopped,hold,ready]
        yield "StopPriority",[ready,row(0,"StopReq","StartReq"),hold,ready,start,row(0,"StopReq",fb(0)),hold,ready]
        yield "ResetAbort",[ready,start,row(0,"ResetReq",fb(0)),hold,ready]
        yield "PermitLoss",[ready,start,row(900,permit=False,alarm=2),row(900,"ResetReq",permit=False,alarm=2),
                            row(900,"ResetReq",alarm=2),row(900,alarm=2),row(0,"ResetReq"),hold,ready,start]
        yield "FirstOut",[ready,start,row(900,"DeviceFault","StopReq",permit=False,alarm=1),
                          row(900,"ResetReq","StartReq",alarm=1),row(900,"ResetReq",alarm=1),
                          row(900,alarm=1),row(0,"ResetReq"),ready]
        yield "PermitAtBoot",[row(0,permit=False),hold,ready,start,stopped]
        prefix=[ready]
        for i,s in enumerate(steps):
            ticks=s["timeout_ms"]//c["scan_ms"]; sc=code(i)
            check(ticks>=2 or fresh(i),"consecutive identical feedback requires at least two ticks in the later step")
            check(ticks<=500000,"too many ticks for a full scan test, split the test or use a project runner")
            yield f"Stale{sc}",prefix+[enter(i,[fb(i)])]+[row(sc,fb(i))]*(ticks-1)+[row(900,fb(i),alarm=sc)]
            yield f"Missing{sc}",prefix+[enter(i)]+[row(sc)]*(ticks-1)+[row(900,alarm=sc)]
            yield f"Deadline{sc}",prefix+[enter(i)]+[row(sc)]*(ticks-1)+[success(i)]
            yield f"Stop{sc}",prefix+[enter(i),row(0,"StopReq",fb(i)),hold,ready]
            yield f"Device{sc}",prefix+[enter(i),row(900,"DeviceFault",fb(i),alarm=1)]
            prefix.append(enter(i))
            if not fresh(i): prefix.append(row(sc))
        yield "Complete",prefix+[success(n-1),ready,start]
        yield "HeldStart",[(s,a,h|{"StartReq"}) if j else (s,a,h) for j,(s,a,h) in enumerate(prefix)]+[
            success(n-1,True),row(20,"StartReq"),ready,start]
        for test in c.get("scenarios",[]):
            fields(test,"name scans")
            check(isinstance(test["scans"],list) and test["scans"],"supply full scan vectors")
            custom=[]
            for x in test["scans"]:
                fields(x,"high state alarm")
                check(isinstance(x["high"],list) and set(x["high"])<=set(inputs),"unknown input")
                custom.append(row(count(x["state"],0,32767),*x["high"],alarm=count(x["alarm"],0,32767),permit=False))
            yield ident(test["name"]),custom
    for name,rows in cases():
        check(name.lower() not in names,"duplicate scenario "+name)
        names.add(name.lower())
        total+=len(rows)
        check(total*(len(inputs)+len(outputs)+2)<=12000000,"large scan matrix, split tests or use streaming project runner")
        for j,(state,alarm,high) in enumerate(rows):
            active=100<=state<100+n
            check(active or state in (0,10,20,900),"unknown expected state")
            cmds=steps[state-100]["outputs"] if active else []
            expected=[state,alarm,int(active),int(state==20),int(state==900)]
            expected.extend(int(y[4:] in cmds) for y in outputs[len(STATUS):])
            yield name,j,[int(x in high) for x in inputs],expected


def write_exchange(out):
    """Serialize this generator's exact FB declarations and body as a PLCopen TC6 2.01 project."""
    from datetime import datetime,timezone
    import re
    import xml.etree.ElementTree as ET
    text=(out/"sequence.st").read_text(encoding="ascii")
    hdr,code=text.split("\n\n",1)
    lines=iter(hdr.splitlines())
    comment=next(lines)
    check(next(lines)=="FUNCTION_BLOCK FB_MachineSequence","unexpected declaration")
    check(code.endswith("END_FUNCTION_BLOCK\n"),"unexpected FB terminator")
    add=ET.SubElement
    root=ET.Element("project",xmlns="http://www.plcopen.org/xml/tc6_0201")
    add(root,"fileHeader",companyName="",productName="Mechanical Design Workbench",productVersion="1",
        creationDateTime=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    info=add(add(root,"contentHeader",name="MachineSequence"),"coordinateInfo")
    for diagram in ("fbd","ld","sfc"): add(add(info,diagram),"scaling",x="1",y="1")
    types=add(root,"types")
    add(types,"dataTypes")
    fb=add(add(types,"pous"),"pou",name="FB_MachineSequence",pouType="functionBlock")
    interface=add(fb,"interface")
    for mark,kind in [("VAR_INPUT","inputVars"),("VAR_OUTPUT","outputVars"),("VAR","localVars")]:
        check(next(lines)==mark,"unexpected variable section")
        group=add(interface,kind)
        for line in lines:
            if line=="END_VAR": break
            m=re.fullmatch(r"\s*(\w+) : (BOOL|DINT|INT)(?: := (\w+))?;",line)
            check(m,"unmapped variable")
            name,datatype,init=m.groups()
            var=add(group,"variable",name=name)
            add(add(var,"type"),datatype)
            if init is not None: add(add(var,"initialValue"),"simpleValue",value=init)
        else: raise ValueError("incomplete variable group")
    check(next(lines,None) is None,"extra declaration")
    st=add(add(fb,"body"),"ST")
    add(st,"p",xmlns="http://www.w3.org/1999/xhtml").text=comment+"\n"+code.removesuffix("END_FUNCTION_BLOCK\n")
    add(add(root,"instances"),"configurations")
    ET.indent(root)
    ET.ElementTree(root).write(out/"sequence.xml",encoding="utf-8",xml_declaration=True)
