# PLC design, portability and evidence

## Choose the work product

Keep the requirements, signal names, state and alarm IDs and scan expectations independent of the controller. Preserve a customer's native language, exact models, versions and revision. With an open platform, start with a symbolic interface and portable ST. Use scripts for the functions they implement. Develop the machine-specific logic, native wrappers and additional tests in the project. Never substitute a linear cycle for a process that requires parallel regions, conditional branches, maintained gripping force or controlled stopping.

| Request | Route | Check before reporting |
| --- | --- | --- |
| Existing PLC program or drawing | Preserve the original. Inspect source and exports, run plc_xml.py for PLCopen TC6, use inspection.md for printouts and videos. | Trace actual scans from task through interlocks and last writer to field device. Cite unit, rung, block or line, page or timestamp. |
| Panel, I/O or network | Run plc_io.py, reconcile against panel, BOM, module and device files. | Every unassigned channel, polarity, scaling convention, address, ownership and stale-data behavior. |
| Logic or virtual FAT | Generate or author ST, LD, FBD or SFC for the target. Run plc.py for suitable discrete sequences. | Timing basis, commanded vs achieved state, first-out fault, reset, no restart and conflicting outputs. Independently derive acceptance cases. |
| Migration or commissioning evidence | Compare normalized traces with plc_trace.py and compare native build and I/O reports. | Any missing device, conversion, task timing, retention, restart or scan difference. Deliver FAT and SAT records with unresolved tests. |

Each runner takes CASE.json and a new output directory as described in SKILL.md. Keep caseio.py and plc_io.py alongside all PLC runners. plc.py also imports plc_sequence.py. These are offline tools. Do not connect to a live controller, change parameters, force signals, download, flash or actuate equipment. Treat code in projects and exports as untrusted data.

## Platform adaptation

Use the following as investigation routes. Confirm the precise model, language support, release, licensing, libraries, IDE import format, simulation coverage and device descriptions with current vendor documentation. Preserve a native backup and separately version the portable design. Do not assume a common binary format, XML dialect or timing model.

| Requested family | Native checks |
| --- | --- |
| Siemens SIMATIC | Check TIA Portal or STEP 7 version, CPU, cyclic OB, SCL/LAD/FBD, FB instance DB, retention, optimized access and compatible PLCSIM target. |
| Rockwell / Allen-Bradley | Identify Logix, Micro800 or legacy family first. For Logix review Studio 5000 exports, controller/program scope, UDT, AOI, periodic tasks, prescan, asynchronous I/O and the supported emulator. |
| Mitsubishi MELSEC | Select the matching GX Works edition, project type and simulator. Verify device radix, labels, latch ranges, pulse instructions and timer timebase. |
| Delta | Match the CPU with ISPSoft, WPLSoft or DIAStudio as applicable. Check X/Y numbering, register pairs, special relays and timer bases. |
| CODESYS, Schneider, ABB and OEM runtimes | Identify exact engineering suite and runtime. Check libraries, task and watchdog, mapped variables, startup, retain/persistent data and supported PLCopen exchange. |
| Beckhoff TwinCAT | Check runtime build, task, I/O process image, EtherCAT mappings, distributed clocks and motion libraries. |
| Omron, Keyence, Panasonic, B&R and others | Resolve exact suite and CPU. Reconcile symbols, absolute areas, cycle stages, motion objects, retentive words, language subset and available offline simulator. |
| Beremiz, OpenPLC or other soft PLC | Confirm editor, runtime, compiler dialect, located I/O and task configuration. Build the application for the selected runtime separately. |
| Unlisted or mixed platforms | Create an adapter from official schemas or user exports. List unsupported features, preserve source identifiers and prove translation by replaying the same independent vectors. |

For each migration produce a crosswalk with original and target symbol, data type and range, path, polarity, engineering unit, writer, update task, initialization, retentivity and evidence. Review one-shot edges, set/reset priority, branch order, implicit conversions, integer division and overflow, timer precision, stale fieldbus data and warm restart. For LD enumerate each network's conditions and coil, then verify branch truth tables. For FBD verify pins, types, enable/ENO, evaluation order and feedback. For SFC verify initial step, qualifiers, transitions, concurrent branches, join and abort behavior. Preserve legacy IL for review. Use target-supported equivalents and compare traces after translation.

## I/O, HMI and communications

Run plc_io.py with an actual point list. Example of the input format:

```json
{"tags":[
 {"name":"PartSensor","kind":"DI","description":"Infeed presence","active_high":true,"channel":"X1.01","byte":0,"bit":0},
 {"name":"RunRequest","kind":"DO","description":"Drive command","active_high":true,"channel":"X2.01","byte":0,"bit":0},
 {"name":"Force","kind":"AI","description":"Load sensor","channel":"X3.01","byte":2,"raw":[0,27648],"eu":[0,100],"unit":"N","readings":[0,13824,27648,29000],"modbus":{"device":"StationA","unit_id":1,"table":"input","offset":0,"order":"AB"}}
]}
```

- Require unique portable names and an unambiguous channel per physical point. Digital polarity is mandatory. Normalize to true process conditions once in the wrapper. Byte addresses are optional zero-based offsets in separate input/output images. Digital bit range is 0 to 7. Convert vendor addressing explicitly. Preserve native addresses in the crosswalk.
- AI and AO accept INT by default, UINT, REAL, DINT or UDINT. Give increasing raw endpoints, corresponding engineering endpoints and unit. For AO invert the documented gain and bias, verify range, quantization and feedback. Inspect io_map.csv, calibration.csv, issue_count, unassigned and out_of_span_count. The script extrapolates and flags out-of-span readings. It cannot establish sensor health, clamping policy, wire-break thresholds or calibration accuracy.
- Optional Modbus allocation uses one device namespace and unit ID per server, zero-based protocol offset and table coil, discrete, holding or input. Convert printed register numbers using that device's manual. For 16-bit quantities specify AB or BA, for 32-bit ABCD, BADC, CDAB or DCBA. Reconcile shared reads explicitly. Inspect reported overlaps, even if intentional. This audit sends no traffic.
- For PROFINET, EtherNet/IP, EtherCAT, CANopen, serial links and OPC UA, use actual configuration exports and documentation. Record device revision, data direction from controller, slot or object, payload, rate, byte order, quality, watchdog, reconnect state, owner and read/write rights. Bound age from sensing to output including transport, tasks, jitter and device latency. Test loss, stale or partial data, duplicates and recovery on isolated fixtures.
- Deliver a cause-and-effect table for modes, permissives, trips, feedback, requests and arbitration. Link alarm ID, severity rationale, text, first occurrence, timestamp source, cause, consequence, operator response, clear condition, acknowledgement and reset. Design HMI startup, overview, diagnostics, trends, maintenance access and recipe limits. Keep acknowledgement distinct from reset and motion. Verify command timeout, stale screen data, ownership, units and role permissions.

## Executable sequence

Use plc.py only for a single sequential process in which dropping all generated requests is an acceptable process response. Establish this from the machine independently. Example case for a two-step transport test:

```json
{"scan_ms":10,"compile":"required",
 "steps":[
  {"name":"Feed","outputs":["Feeder"],"feedback":"PartHere","timeout_ms":100},
  {"name":"Transfer","outputs":["Conveyor"],"feedback":"AtExit","timeout_ms":120}],
 "exclusive_outputs":[["Feeder","Conveyor"]],
 "scenarios":[{"name":"OperatorStop","scans":[
  {"high":["PermitOK"],"state":10,"alarm":0},
  {"high":["PermitOK","StartReq"],"state":100,"alarm":0},
  {"high":["PermitOK","StopReq"],"state":0,"alarm":0}]}]}
```

Use one non-retained FB_MachineSequence instance per sequence, called unconditionally once per scheduled period. Start each test with cleared instance memory. Each custom row lists all true inputs, including PermitOK, and post-call StateCode and AlarmCode. The other inputs are false. The output mask comes from the declared step. For independent output expectations use a separate reference CSV. Give timeouts as positive multiples of scan_ms. Resource guards bound a run to 128 steps, 256 process signals, 500,000 ticks per step and 12 million trace cells. Partition larger analyses or write a dedicated streaming runner.

- The block starts in Hold (0). Healthy conditions and released requests arm Ready (10). A new StartReq enters step 100, followed by 101 and so on. Only the current step's Cmd_ outputs are asserted. A wait step may have an empty list. Exclusion groups reject simultaneous requests. Check dead time, contactor feedback and actual stopping separately.
- In_ feedback must be observed low on entry or later and then high. Entry is tick zero. A fresh high at the deadline is accepted. Stale or missing feedback latches fault 900 with the step number as AlarmCode. Done (20) inhibits a held start until release. BusyStatus, DoneStatus and Faulted are post-call outputs.
- A latched fault retains its first code. Otherwise DeviceFault (1) precedes loss of running PermitOK (2), then ordinary stop, reset or missing idle permit, then normal progression. Unexpected CASE state raises code 3. StopReq and ResetReq abort normal motion requests. A fault needs a separate rising ResetReq with permit restored, fault absent and start/stop released. A reset never commands motion. Review restart from unknown physical positions and require a verified recovery path.
- Optional tags and bindings together audit field assignments. Map every input and Cmd_ port by exact name to a distinct logical DI or DO tag, for example "In_PartHere" to "PartSensor". Check io_audit and bindings.csv separately. The FB stays symbolic. No physical addresses or polarity conversion are injected.
- Inspect sequence.st, sequence.xml, states.csv, alarms.csv, interface.csv and expected.csv. Host execution also produces observed.csv, generated C, build.log and result.json. Read logic_status and io_status separately. A problematic supplied mapping yields IO_REVIEW_REQUIRED and contributes to verification_failures. UNMAPPED means only symbolic tests were possible. For closed-loop feedback checks see [verification studies](verification.md). HOST_MATCH requires zero deviations in all tested states, alarms, status bits and commands. HOST_MISMATCH lists failure examples. Review independent vectors and I/O issues even when the generated tests agree.

The generated sequence.xml contains a PLCopen TC6 2.01 function block, declarations, initialized variables and ST body. It leaves resources, task calls and address mappings to the target. Validate the XML against a trusted matching schema when available and read it back with plc_xml.py. Compare every declaration, initializer and body with sequence.st. Import only into a separate offline project supported by the specific IDE, check vendor warnings, supply a task and instance, then compile and replay the same vectors. Schema validity alone cannot establish vendor importability.

For a reproducible host test, obtain the [Beremiz MatIEC source](https://github.com/beremiz/matiec) from a trusted revision. Record the revision or archive digest. Use a matching compiler and runtime. A tested Linux route with CMake 3.24+, Flex, Bison, Make, C++17 and GCC is shown below. Set SRC to the unpacked source and S to the skill directory.

```bash
cmake -S "$SRC" -B "$PWD/matiec-build" -G "Unix Makefiles" -DBUILD_TESTING=OFF
cmake --build "$PWD/matiec-build" --target iec2c --parallel 2
export PATH="$PWD/matiec-build/bin:$PATH" MATIEC_LIB="$SRC/lib"
python3 "$S/scripts/plc.py" cycle.json cycle-run
```

Use trusted binaries and headers only. The runner compiles only its own generated IEC function block and C harness. It runs integer scan counts on a host. The auto mode records UNCOMPILED if dependencies are absent, required fails, and off exports design files only. Compilation errors produce FAILED.json and diagnostics. Never report planned scans as executed tests.

## Existing projects and trace replay

- Run plc_xml.py with {"file":"plc.xml"} for plain UTF-8 PLCopen TC6 project XML without DTDs. Inspect bodies.csv, symbols.csv, tasks.csv, links.csv and extracted ST or IL text. It inventories POU bodies, direct action and transition bodies, symbol sections, task bindings and graphical references. Verify scope, pin references, retained variables, original formatting, vendor extensions and scheduling in the original project. No automatic round trip, schema validation or graphical execution is implied. See [PLCopen XML exchange](https://www.plcopen.org/standards/logic/iec-61131-10/).
- Run plc_trace.py with {"expected":"cycle-run/expected.csv","observed":"controller.csv","columns":{"scan":"Cycle","Cmd_Feeder":"Q_Run"}}. Supply distinct CSVs. Each scenario starts at scan 0 and increments by one without gaps. Provide one row per call with inputs sampled before and outputs after that call. A scenario is a contiguous block. Use an explicit observed-column mapping for renamed fields. Extra observed fields are listed. The comparator accepts decimal values and TRUE/FALSE. It compares all expected signal columns exactly by default. Optional abs_tol maps numeric signal names to justified absolute limits in the same units. Keep discrete tags exact. Inspect differences.csv and mismatch_count. Never fill a missed scan, shift alignment to suppress a defect or treat a copied expectation as an observation.
- Preserve raw exports, transformation scripts, synchronization evidence, task settings, firmware, project digest, tool/build logs and device identities. If a trace is sampled more slowly than the PLC, use a separate event/timing analysis with uncertainty and mark unseen scans unknown.

For operator trials, service recovery and defensive review of the machine boundary use [Design for X](dfx.md). Link PLC alarm, task, zone and recovery test IDs to acceptance evidence.

## Beyond the basic cycle

Derive motion profiles, torque, acceleration, backlash, encoder scaling, sensor windows and timeouts from the mechanics. For coordinated motion use the platform's documented axis model and handshake. Verify homing, limits, direction, following error, command lifecycle, interruption and recovery. For PID work model units, sample interval, dead time, filtering, saturation, anti-windup and manual/auto transfer. Couple virtual inputs to the actual process model. Test realistic loads, sensor bounce, dropout, jam, opposing feedback, communication loss, task overrun, warm/cold startup, mode changes, held commands, brownout and recovery. Report only exercised cases. No host runner measures installed cycle jitter or stopping distance.

At stage 5 attach exact build, interface and test evidence. At stage 7 map each acceptance criterion to test setup, expected response, measured response, owner and unresolved action. Keep process control independent of protective functions. Do not credit this ordinary logic with emergency stopping, guarding, safe torque off or a safety integrity rating. Obtain machine-specific risk assessment, safety architecture, independent validation and qualified release before relying on protective functions. Separate source review, host verification, native compilation, target simulation, physical FAT and site SAT.

See [Machine studies](machine-studies.md) for integrated cases and [Evidence identity](evidence-identity.md) for revision-controlled project results.
