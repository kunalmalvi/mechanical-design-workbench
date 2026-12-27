# Machine elements, controls and electrical evidence

## Trace demand to real components

For each function, map requirement, operating case, mating dimensions, ratings, verified product source, selected variant, margin, CAD occurrence, drawing and inspection point. Check peak and continuous operation over the full speed and ambient range. Use current primary manufacturer catalogs, verified supplier documentation and actual controlled standards. Record exact part suffixes, source page/table, region, date and rating assumptions. A generic envelope remains an unresolved purchase. Never fill an unknown grade, part number, rating, price or safety rating with an example.

- Resolve bearing reactions in both planes from all gear, belt, process, weight, thrust and overhung loads. Determine fixed/floating roles, support stiffness, axial thermal travel, preload, misalignment and installation methods. Add housings, shoulders, spacers, lock devices, seals and lubrication where needed.
- For shafts, check section forces and moments, local stress concentrations, fatigue cycle, notches, mean stress, deflection, slope, critical speed and balance. Trace keys, splines and couplings for torque, fit, contact pressure and retention. Verify seated parts clear fillets and reliefs and can actually be removed.
- Determine gear geometry, actual contact ratio, tooth load, bending, pitting and lubrication using the applicable verified method. Assess backlash, torsion, radial reactions, reversing duty and noise. Include belt tension, wrap, take-up and shaft side loads or chain articulation, slack control and guarding.
- Check fastener load path, slip, opening, proof load, thread engagement, stripping, preload scatter, locking and service clearance. Specify torque only from supported friction, coating and tightening data. Do not force dowels, washers, keys or any other detail into joints where the function is already satisfied by a different design.
- For pneumatics include compressibility, absolute pressure, valve conductance, line volume, air consumption, exhaust and safe retained-load behavior. Treat hydraulic oil, pneumatic gas and coolant separately. For each circuit identify pressure boundaries, relief paths, energy storage, filtration, thermal duty and fault response.

## Digital controls

Build a plant from identified inertia, damping, compliance, actuator limits, transport delay, feedback resolution and sample time. For a rigid translational axis run servo.py.

```json
{"mass_kg":2,"drag_Ns_m":2,"stiffness_N_m":0,"kp_N_m":200,"kd_Ns_m":38,"ki_N_ms":0,"force_limit_N":10,"dt_s":0.001,"duration_s":2,"step_m":0.01,"band_m":0.0002}
```

The model integrates a linear plant exactly between samples for held force. It combines position error, velocity feedback and optional integral gain in N/(m·s) with conditional integration. Add disturbance_N and disturbance_s for a sustained external force. Inspect response.csv and frequency.csv. Require discrete pole magnitudes below one for the unsaturated model. The margin estimates sample frequencies up to Nyquist and can miss crossings. Review all crossings, directional gain changes and unwrapped phase. Null is unresolved. Check transient tracking error, settling observation window, saturation, heating and load rejection. Extend the plant for flexible shafts, sensor dynamics, backlash, multiaxis couplings and delays. Test adverse combinations of load, friction and delay. Do not transfer simulated gains directly to a machine.

Build an explicit state-transition table for initial checks, homing, ready, automatic operation, controlled stop, setup, fault and recovery. For each state define permitted commands, guards, output invariants, watchdog, timeouts, feedback disagreement, reset and restart behavior. Verify initial and fault states, concurrent events and loss/restoration of power or communications. Reset must not unexpectedly initiate hazardous movement. Keep safety functions independently engineered and validated.

For control logic, I/O, HMI, fieldbus or PLC tests follow [PLC workflows](plc.md). Design and run a portable offline sequence if the platform is open. For target implementation, confirm target PLC model, compiler, runtime version, task period, actual I/O map, active levels, units and communication protocol. Generate Structured Text, LinuxCNC HAL, firmware or other native source only for the specified architecture. Compile in an isolated offline target if supported. Test every transition against traces including stuck sensors, timeout, missing feedback, invalid state and reconnect. Label uncompiled code and untested paths. Never download to a controller, enable an axis or energize hardware as part of offline design verification.

## Electrical and ECAD

Establish mains, earthing, environment, fault current, isolation, load schedule, duty, segregation, EMC, panel cooling, protective coordination, conductor derating, braking and control supply. Verify each against applicable local regulations and manufacturer data. Define connector and pin IDs, keyed mating, signal levels, cable shielding, grounding, bend radius and clearance to moving parts. Maintain an interface matrix shared by CAD, schematics, I/O, software and BOM. Check the required safety function and its performance target from the actual risk assessment. A standard PLC program, rule-check report or generic performance level cannot establish a safety certification.

For a supplied or generated KiCad project run ecad.py on a working copy:

```json
{"schematic":"panel.kicad_sch","board":"panel.kicad_pcb","basis_files":["panel.kicad_pro"]}
```

Include only existing files. Track custom rules, hierarchical sheets, relevant symbol and footprint libraries in basis_files. Pass either source by itself for partial checks. For parity supply both with the same base path and name. Require KiCad CLI supporting JSON output, ERC, DRC and the selected options. Review the raw JSON, ignored checks, rules, warnings, schematic parity, unconnected items and command logs. A successful runner can contain design violations. Check issue_count and ignored_rule_count. Verify board outline, creepage, return paths, thermal limits, component models, tolerances, mounting and connector alignment separately. Use a suitable circuit simulator and models for analog or power behavior. Verify fabrication outputs in an independent viewer. Identify any missing solver, simulation, rule coverage or compilation explicitly.

Check actual jurisdiction, scope, revision and applicability before citing [IEC 60204-1](https://webstore.iec.ch/en/publication/71256), [ISO 13849-1](https://www.iso.org/standard/73481.html) or other machinery requirements. Consult the [KiCad CLI manual](https://docs.kicad.org/master/en/cli/cli.html) alongside the installed command help for version-specific options.
