# Open-source CLI execution

## Environment and isolation

Start from the active skill root S. Use caseio.py in the same scripts directory as all case runners. Write {} into probe.json and run `python3 "$S/scripts/toolchain.py" probe.json discovery`. Record the interpreter, executable paths, package versions, missing commands and solver distribution. Discovery does not prove a calculation ran. Prefer an actual working installation. Use only relevant dependencies and set up missing ones in a project-local environment when available. Keep executable payloads and build environments out of shared deliverables.

- For Python, create a fresh venv with access to already-installed engineering libraries if appropriate. Install missing packages with the active interpreter and its normal package manager. Tested combinations include CadQuery 2.7, NumPy 2, SciPy, ezdxf, PyMuPDF, ReportLab, SKiDL 3.1 and PlatformIO Core 6.2. Capture resolved versions. Set PYTHONPATH to the skill scripts directory for project-specific code.
- Prefer the operating system's supported signed packages for FreeCAD, KiCad with symbols and footprints, Gmsh, calculix-ccx, ngspice and OpenFOAM. If only user-space installs are available, use a private download and extraction directory with compatible architecture and libraries. Verify packages and versions. Never bypass TLS or repository signature checks. Check ldd for missing dependencies on Linux. Keep all PATH and library changes local to the job.
- For example, with Debian package indices available, use apt-get download for the required packages, dpkg-deb -x into a common private prefix and explicit PATH, LD_LIBRARY_PATH and data paths in that shell. For private apt indices use Dir::State::lists pointing to a fresh lists directory with partial inside it. When the runtime supplies SSL_CERT_FILE use that trusted file for Acquire::https::CaInfo. Verify package availability against the active release. Resolve missing CalculiX from an official compatible release in an isolated prefix with its matching dependencies. Do not modify system repositories.
- For a relocated ngspice package set SPICE_SCRIPTS to a working copy of the scripts directory and resolve model paths in spinit to the actual packaged files. For OpenFOAM load the matching shell environment, or set WM_PROJECT_DIR, FOAM_ETC, WM_PROJECT_VERSION and library paths for the installed build. For KiCad point KICAD10_SYMBOL_DIR and KICAD10_FOOTPRINT_DIR or their version equivalents at the installed libraries. Supply an appropriate fp-lib-table in a private project configuration. Preserve the user's existing configuration.
- Obtain Renode from its official release for the host. For a portable build verify the published checksum and expose the executable directory only to the project. Configure PLATFORMIO_CORE_DIR for isolated toolchains. Re-run discovery with the same environment that runs the workload. If an external program is unavailable, distinguish prepared inputs from tested results and use a suitable independent calculation in parallel.

Review project scripts, includes, build hooks, macros, dictionary code and library paths before execution. Treat uploaded projects as untrusted. Run only reviewed engineering inputs on working copies. Do not upload firmware, connect to live machinery, issue control commands to equipment or send fabrication orders.

## PLC tools

See [PLC workflows](plc.md) for a tested MatIEC build path, the host runner, project XML review, I/O and trace exchange. The PLC helpers use standard-library Python. Host execution also needs iec2c, its matching runtime headers and GCC or Clang.

For high-fidelity cases, solver profiles, offline interoperation and evidence limits, see [verification studies](verification.md).

## CadQuery and FreeCAD

Use cad.py for parametric export and interference, reconcile.py for traceable mass, and freecad_check.py with `{"step":"assembly.step"}`. The latter imports through FreeCADCmd, writes solids.FCStd, reopens it and checks the geometry of an independent STEP export from the reopened file as well as solid count and volume with CadQuery. This is a static geometry transfer. Both applications use OpenCascade. Verify positioning, features and dimensional identity separately. For editable native history, construct the FreeCAD feature tree parametrically and test regeneration.

## SKiDL and KiCad CLI

Run netlist.py for flat, explicit pin connectivity using SKiDL. Set the KiCad symbol paths and provide a compatible footprint library. Each component needs ref, library, symbol, value and footprint. A net maps a name to an array of distinct Ref.Pin strings. Use one entry per physical terminal. For example:

```json
{"components":[{"ref":"R1","library":"Device","symbol":"R","value":"1k","footprint":"Resistor_SMD:R_0805_2012Metric"},{"ref":"R2","library":"Device","symbol":"R","value":"2k","footprint":"Resistor_SMD:R_0805_2012Metric"},{"ref":"J1","library":"Connector_Generic","symbol":"Conn_01x03","value":"Conn_01x03","footprint":"Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical"}],"nets":{"IN":["J1.1","R1.1"],"SENSE":["J1.2","R1.2","R2.1"],"GND":["J1.3","R2.2"]}}
```

Read skidl.log and design.net. Confirm pin numbers, no-connects, footprint drill and pad geometry and actual pinout. A root hierarchy tag warning in some SKiDL versions needs review. Keep the required root path intact. Use the [SKiDL API](https://devbisme.github.io/skidl/) directly for hierarchical designs. A netlist is a connectivity artifact. Generate and verify the actual native schematic and routed PCB separately.

See systems.md for ecad.py. Add an explicit plot_layers array such as ["F.Cu","B.Cu","F.Mask","B.Mask","Edge.Cuts"] only if those layers match the board and desired output. Include all required copper, paste, mask, legend, outline and special layers for a fabrication review. Inspect Gerbers and plated and nonplated Excellon results in review_plots. Match board origin, stack order, scale, drill table, filled zones and manufacturing notes. Confirm connected nets and schematic parity and disposition every exception before considering a release.

## ngspice

Run batch.py with `{"file":"filter.cir"}`. Supply a reviewed self-contained netlist with analysis, .print of relevant waveforms and explicit .meas directives with unique names and units. It runs ngspice -n -b -o spice.log job.cir and requires finite measurement results. Keys are lowercase. Inspect console and spice logs, warnings and convergence, operating points, device models, ratings, tolerances, startup and corners. Resolve included models separately in a reviewed project when necessary. Run separate directories for corners. Compare with KCL, KVL or an independent transfer function. See the [ngspice manual](https://ngspice.sourceforge.io/docs.html).

## Gmsh and CalculiX

Prepare the mesh, check node and element sets and run solid.py as described in analysis.md. Then run batch.py with `{"file":"elastic-r1/solid.inp"}` on a self-contained deck. The runner calls ccx -i job, checks completion and parses supported ASCII FRD displacement and stress records. Record solver version, job.inp, job.frd, job.dat, job.sta where generated and console.log. Check solution increments, reactions, constraints, extrapolation and any warnings. Use model units. Inspect the actual load step. Nodal stress and integration-point stress require separate comparisons. The maximum across steps may occur in another load case. For nonlinear, contact, modal and buckling procedures use dedicated controls and parsers matched to the [CalculiX distribution](https://www.calculix.de/).

For automatic refinement generate new case directories for successive element sizes, preserving geometry and load definitions. Check the actual selected faces on each mesh. Run the complete chain for each mesh, compare displacement and relevant nonsingular stress at matching locations, and log numerical changes separately from margins to allowable stress. Only compute FoS with a verified failure criterion, allowable units, condition and design load. Rebuild when geometry changes.

## OpenFOAM

Use a clean self-contained case with 0, constant and system. Select the installed distribution's matching solver and dictionaries. For an already prepared incompressible transient case use a case file like:

```json
{"case_dir":"cavity","solver":"icoFoam","block_mesh":true,"final_time":"0.1","fields":["U","p"]}
```

foam.py copies the case, runs optional blockMesh and optional snappyHexMesh -overwrite, runs checkMesh, solves serially, checks the terminal time and verifies required fields. Supply the exact final directory string. For multiregion heat transfer generate, split and validate regions first, provide regions as names and fields including region prefixes such as air/T and wall/T. Run chtMultiRegionFoam where supported or use [foamMultiRun](https://cpp.openfoam.org/v14/foamMultiRun_8C.html) with matching modules and dictionaries. Never rename an incompatible case to force a run. Check mesh layers, boundary conditions, turbulence closure, CFL, mass and heat balance, fluid-solid flux continuity, residual and quantity histories, mesh and time sensitivity. A final field file alone does not establish convergence.

## PlatformIO and Renode

For a reviewed project use firmware.py with `{"project_dir":"controller","environment":"bench"}`. Supply optional artifact for a different ELF name. Exclude .pio and .git from input provenance. Verify platformio.ini, pinned board, framework, compiler, linker map, flash and RAM usage. The runner builds an isolated copy with pio run and records the resulting ELF hash.

Optionally add emulation or use an existing binary with `{"file":"firmware.elf","emulation":{"platform":"platforms/boards/stm32f4_discovery.repl","virtual_s":0.001,"checks":[{"address":536870912,"expected":35}]}}`. Replace platform, virtual duration, aligned RAM addresses and expected 32-bit values with the actual firmware test contract. Verify reset vectors, clocks, peripheral models and logged warnings. Check mismatch_count, a known failing observation and timeouts. For larger suites use [Renode Robot Framework](https://renode.readthedocs.io/en/latest/introduction/testing.html) with explicit peripheral and fault stimuli. Keep simulated target observations separate from measurements on a physical controller. Physical HIL requires actual connected hardware, suitable isolation and a separately authorized test setup.

See [Machine studies](machine-studies.md) for integrated cases and [Evidence identity](evidence-identity.md) for revision-controlled project results.
