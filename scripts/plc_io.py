"""Logical I/O list, physical channel and offline Modbus address audit, and linear channel calibration."""
import csv,re
from caseio import check,scalar,count,fields,run

def ident(s):
    check(isinstance(s,str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,39}",s)
          and not s.endswith("_") and "__" not in s,"invalid portable signal name "+str(s))
    return s

def export_csv(path,keys,rows):
    with path.open("w",newline="",encoding="utf-8-sig") as fp:
        out=csv.DictWriter(fp,fieldnames=keys,extrasaction="ignore")
        out.writeheader()
        for row in rows:
            out.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(("=","@","+","-")) else v)
                          for k,v in row.items()})

def audit(tags,out):
    check(isinstance(tags,list) and tags,"supply actual tags")
    identifiers=set(); channels={}; addresses={}; allocations={}; unassigned=[]; issues=[]; calibrated=[]; rows=[]
    def use(db,loc,tag):
        other=db.setdefault(loc,tag)
        if other!=tag: issues.append(f"{other} and {tag} share {loc}")
    for t in tags:
        fields(t,"name kind description","channel byte bit data_type active_high unit raw eu readings modbus")
        name=ident(t["name"]); k=t["kind"]
        check(name.casefold() not in identifiers,"case-insensitive duplicate tag "+name)
        identifiers.add(name.casefold())
        check(k in ("DI","DO","AI","AO") and isinstance(t["description"],str) and t["description"].strip(),
              "give DI/DO/AI/AO and a description")
        digital=k.startswith("D"); area=k[-1]
        if digital:
            check(type(t.get("active_high")) is bool and not {"raw","eu","unit","readings"}.intersection(t),
                  "provide active_high and remove analog fields")
        else: check("active_high" not in t and "bit" not in t,"analog channel has no bit or polarity field")
        typ=t.get("data_type","BOOL" if digital else "INT")
        check(typ in (("BOOL",) if digital else ("INT","UINT","DINT","UDINT","REAL")),"unsupported data type")
        width={"BOOL":1,"INT":16,"UINT":16,"DINT":32,"UDINT":32,"REAL":32}[typ]
        if "channel" in t:
            channel=t["channel"]
            check(isinstance(channel,str) and bool(channel.strip()),"invalid terminal reference")
            use(channels,channel.strip().upper(),name)
        row=dict(t,data_type=typ)
        if "byte" in t:
            byte=count(t["byte"],0,2147483647)
            offset=count(t.get("bit"),0,7) if digital else 0
            overlapping=set()
            for i in range(8*byte+offset,8*byte+offset+width):
                prev=addresses.setdefault((area,i),name)
                if prev!=name: overlapping.add(prev)
            for prev in sorted(overlapping): issues.append(f"{prev} and {name} overlap in {area} process image")
        else:
            check("bit" not in t,"missing byte offset")
            if not t.get("channel") and not t.get("modbus"): unassigned.append(name)
        if not digital:
            check(isinstance(t.get("unit"),str) and t["unit"].strip(),"unit required")
            check(all(isinstance(t[key],list) and len(t[key])==2 for key in ("raw","eu")) and isinstance(t.get("readings",[]),list),"use two-element span arrays and an array of readings")
            a,b=map(scalar,t["raw"]); lo,hi=map(scalar,t["eu"])
            check(a<b and lo!=hi,"raw must increase; engineering span cannot be zero")
            if typ!="REAL":
                unsigned=typ.startswith("U")
                min_raw=0 if unsigned else -2**(width-1)
                max_raw=2**(width if unsigned else width-1)-1
                check(min_raw<=a<b<=max_raw and int(a)==a and int(b)==b,"raw bounds outside input type")
            gain=(hi-lo)/(b-a); bias=lo-a*gain
            row.update(raw_low=a,raw_high=b,eu_at_low=lo,eu_at_high=hi,gain=gain,bias=bias)
            for raw in t.get("readings",[]):
                value=scalar(raw)
                calibrated.append(dict(tag=name,raw=value,engineering=value*gain+bias,
                                       unit=t["unit"],quality="in span" if a<=value<=b else "outside span"))
        if "modbus" in t:
            m=t["modbus"]
            fields(m,"device unit_id table offset","order")
            check(isinstance(m["device"],str) and m["device"].strip(),"device namespace required")
            server=count(m["unit_id"],0,255); offset=count(m["offset"],0,65535)
            table=m["table"]
            allowed={"DI":{"coil","discrete"},"DO":{"coil"},"AI":{"input","holding"},"AO":{"holding"}}
            check(table in allowed[k],"incompatible Modbus object and direction")
            words=max(1,width//16)
            check(offset+words<=65536,"Modbus address overflow")
            order=m.get("order")
            if width==32: check(order in ("ABCD","BADC","CDAB","DCBA"),"specify 32-bit byte order")
            if width==16: check(order in ("AB","BA"),"specify 16-bit byte order")
            if digital: check(order is None,"no byte order on a single bit")
            for addr in range(offset,offset+words):
                use(allocations,(m["device"].strip().casefold(),server,table,addr),name)
            row.update(m,object_count=words)
        rows.append(row)
    export_csv(out/"io_map.csv","name kind description data_type channel byte bit active_high unit raw_low raw_high eu_at_low eu_at_high gain bias device unit_id table offset object_count order".split(),rows)
    if calibrated: export_csv(out/"calibration.csv","tag raw engineering unit quality".split(),calibrated)
    return dict(tag_count=len(tags),issue_count=len(issues),issues=issues,unassigned=unassigned,
                unassigned_count=len(unassigned),out_of_span_count=sum(r["quality"]!="in span" for r in calibrated),
                scope="Offline logical map only. Byte offsets and Modbus offsets are zero-based. Confirm PLC hardware, wiring and exported device memory maps.")

def solve(c,out,base):
    """Audit field I/O and generate scaling and offline register schedules."""
    fields(c,"tags")
    return audit(c["tags"],out)

if __name__=="__main__": run(solve)
