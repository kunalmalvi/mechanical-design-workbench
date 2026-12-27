"""Build reviewed PlatformIO sources in a private copy. Optionally exercise an ELF in Renode."""
import re,shutil,subprocess
from pathlib import Path
from caseio import fields,check,scalar,count,run,sha

def solve(c,out,base):
    """Build without uploading. Require explicit memory observations for emulation."""
    fields(c,"","project_dir environment artifact file emulation timeout_s")
    timeout=count(c.get("timeout_s",480),1,3600)
    result={"compiled_here":False,"emulated":False,"scope":"Offline build and optional virtual target only. No physical hardware test."}
    check(("project_dir" in c)^("file" in c),"supply a project or ELF file")
    if "project_dir" in c:
        root=(base/c["project_dir"]).resolve()
        check((root/"platformio.ini").is_file() and not out.resolve().is_relative_to(root),"invalid project location")
        env=c["environment"]
        check(re.fullmatch(r"[a-zA-Z0-9_-]+",env),"invalid PlatformIO environment")
        pio=shutil.which("pio") or shutil.which("platformio")
        check(pio,"missing PlatformIO Core")
        work=(out/"project").resolve()
        for f in root.rglob("*"):
            if not set(f.relative_to(root).parts).intersection({".git",".pio"}):
                check(not f.is_symlink(),"supply local, self-contained sources")
        shutil.copytree(root,work,ignore=shutil.ignore_patterns(".git",".pio"))
        with (out/"build.log").open("w") as log:
            subprocess.run([pio,"run","-e",env],cwd=work,check=True,timeout=timeout,stdout=log,stderr=subprocess.STDOUT)
        name=c.get("artifact","firmware.elf")
        check(re.fullmatch(r"[A-Za-z0-9_.-]+",name),"invalid artifact")
        binary=work/".pio"/"build"/env/name
        result.update(compiled_here=True,platformio_version=subprocess.check_output([pio,"--version"],text=True).strip())
    else:
        check("environment" not in c and "artifact" not in c and "emulation" in c,"supply emulation for existing ELF")
        binary=(base/c["file"]).resolve()
    check(binary.is_file() and binary.stat().st_size>0,"no build artifact")
    elf=out/"program.elf"
    with binary.open("rb") as f: check(f.read(4)==b"\x7fELF","need an ELF for this workflow")
    shutil.copyfile(binary,elf)
    result["elf_sha256"]=sha(elf)
    if "emulation" not in c: return result
    cfg=c["emulation"]
    fields(cfg,"platform virtual_s checks")
    repl=cfg["platform"]
    check(re.fullmatch(r"platforms/(boards|cpus)/[A-Za-z0-9_.-]+\.repl",repl),"use a built-in platform description")
    exe=shutil.which("renode"); check(exe,"missing Renode")
    interval=scalar(cfg["virtual_s"],0,3600)
    check(cfg["checks"],"need at least one RAM observation")
    commands=["mach create","machine LoadPlatformDescription @"+repl,"sysbus LoadELF @program.elf",
              'emulation RunFor "'+format(interval,".9f")+'"']
    for obs in cfg["checks"]:
        fields(obs,"address expected")
        address=count(obs["address"],0,2**32-4)
        check(address%4==0,"use aligned 32-bit RAM addresses")
        count(obs["expected"],0,2**32-1)
        commands.append("sysbus ReadDoubleWord "+hex(address))
    commands.append("quit")
    (out/"check.resc").write_text("\n".join(commands)+"\n")
    with (out/"renode.log").open("w") as log:
        subprocess.run([exe,"--disable-gui","--plain","--console","-e","; ".join(commands)],
                       cwd=out,check=True,timeout=timeout,stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL)
    text=(out/"renode.log").read_text(errors="replace")
    check(not re.search(r"\[ERROR\]|There was an error|Could not|No such|unhandled exception|aborted",text,re.I),
          "emulator diagnostics, inspect renode.log")
    actual=[int(v,16) for v in re.findall(r"(?m)^[ \t]*(0x[0-9a-fA-F]{1,8})[ \t]*$",text)]
    check(len(actual)==len(cfg["checks"]),"incomplete Renode observations, inspect log")
    tests=[dict(d,observed=v,match=v==d["expected"]) for d,v in zip(cfg["checks"],actual)]
    result.update(emulated=True,tests=tests,mismatch_count=sum(not t["match"] for t in tests),
                  emulator_warnings=[s for s in text.splitlines() if "[WARNING]" in s])
    return result

if __name__=="__main__": run(solve)
