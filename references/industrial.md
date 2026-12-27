# Industrial process models

Use process.py for the five model names below and cam.py for cam synthesis. Every numeric example is a regression input, never a machine rating or an approved setpoint. Require actual material curves, pressure limits, support conditions, tool geometry, duty, loss and supplier data before making a selection. Keep SI and mm conversions explicit. Verify load direction and required margin independently.

## Flat rolling

```json
{"model":"rolling","entry_mm":3,"exit_mm":2.5,"width_mm":40,"radius_mm":100,"mean_plane_flow_MPa":150,"pressure_factor":1.1,"lever_fraction":0.5,"roll_rpm":60,"bite_mu":0.08,"efficiency":0.9}
```

Use only for symmetric, flat, constant-width no-tension passes. Enter a plane-strain mean flow stress for the actual strain history. Combine it with an independently justified pressure factor, projected contact length √(RΔh − Δh²/4) and width. The torque is per roll and the input power covers two driven rolls. The bite criterion uses friction minus tan(entry angle). A negative margin invalidates the assumed self-feeding pass even if the calculated motor power looks adequate. Recalculate draft, work hardening, pass schedule and traction. For actual mills add roll flattening, entry/exit tension, spread, mill stretch, crown, roll bending, drive transients, chock reactions and unloaded gap control. Use dedicated hot or section rolling models where necessary. See [IIT Bombay rolling analysis](https://www.me.iitb.ac.in/~ramesh/courses/ME230/Rolling.pdf).

## Multi-pass round wire drawing

```json
{"model":"drawing","entry_mm":6,"exit_mm":3,"final_m_s":4,"reduction_limit":0.25,"passes":[{"mean_flow_MPa":150,"exit_flow_MPa":180,"half_angle_deg":8,"mu":0.03,"redundant_factor":1.05,"back_MPa":0,"efficiency":0.85}]}
```

Choose the smallest count for equal logarithmic strains at the specified maximum area reduction. Review passes.csv for Av continuity, draw pull and exit stress ratio. The screening work model multiplies mean flow stress by redundant factor, true area strain and (1 + μ cot α), then adds back stress. Supply one pass record per die for production studies. A single repeated record assumes identical properties. Replace with measured pass-dependent flow and lubricant data, actual die increments and any anneal boundaries. Check fracture reserve against justified limits. Reconcile die and interstand forces, tension difference across each capstan, wrap traction, slip, dancer dynamics, spool inertia, cooling and wire snap hazards. Do not sum gross powers containing shared tension work. See [forming lecture on drawing](https://www.idc-online.com/technical_references/pdfs/mechanical_engineering/Bar_Wire_and_tube_drawing.pdf).

## Hydraulic and press cycles

```json
{"model":"cylinder","bore_mm":50,"rod_mm":30,"stroke_mm":100,"pump_efficiency":0.9,"ambient_C":25,"heat_rejection_W_K":60,
 "phases":[{"name":"advance","direction":"extend","travel_mm":100,"duration_s":2,"supply_MPa":5,"return_MPa":1,"seal_N":100,"required_N":2000},
 {"name":"return","direction":"retract","travel_mm":100,"duration_s":2,"supply_MPa":5,"return_MPa":1,"seal_N":100,"required_N":2000}]}
```

Represent an ordered cycle beginning and ending fully retracted. Use chamber pressures in MPa and specify the pressurized direction for zero-travel dwell. The inlet and exhaust areas swap on retraction. Check cycle.csv for actual force reserve and both flows. The matched supply model assumes zero dwell flow and no leakage. Add valve losses, relief bypass, holding, standby, friction and cooling explicitly for real heat estimates. The optional equilibrium uses one linear heat rejection coefficient. For transient thermal behavior use thermal.py.

Resolve approach, engagement, forming, breakout, dwell, decompression and return with the actual force-versus-position curve and sufficient steps. Verify eccentricity, tooling, platen tilt, frame stiffness, tie preload, rod stability, end conditions, cylinder integrity, pressure intensification, trapped volumes, surge, valve response, suction margin, leakage, fluid compatibility, accumulator isolation and controlled loss of energy. Size components against verified pressure, temperature and fatigue ratings. Use pressure-safe restraint and an engineered isolation concept. No generic pressure ceiling or overload procedure. See [Parker cylinder engineering guidance](https://www.parker.com/parkerimages/cylinder/miller/cat/App_Eng_3-02.pdf).

## Screw-driven CNC axes and rotary drives

```json
{"model":"screw","lead_mm":10,"travel_speed_mm_s":100,"translating_kg":100,"acceleration_mm_s2":1000,"ratio":2,"motor_inertia_kg_m2":0.0005,"external_N":1000,"screw_inertia_kg_m2":0.0001,"screw_efficiency":0.9,"gear_efficiency":0.9}
```

Set ratio to motor speed divided by driven speed. This forward motoring model adds external thrust, translating inertia, rotating screw inertia and motor rotor inertia once. Include actual guide friction, gravity and preload in external_N. Check critical speed, support span, buckling, bearings, lubrication, positioning error, lost motion and tool-tip compliance. Calculate actual cutting force using feed geometry, changing tooth engagement, work material and tool data. Check excitation orders, chatter and the structural loop from cutting edge to workholding. See [THK drive selection](https://www.thk.com/in/en/products/ball_screw/selection/0014/).

```json
{"model":"drive","ratio":5,"efficiency":0.8,"bearing_type":"ball","dynamic_rating_N":5000,"segments":[
 {"duration_s":30,"output_rpm":200,"demand_Nm":40,"equivalent_bearing_N":500,"bearing_rpm":1000},
 {"duration_s":30,"output_rpm":200,"demand_Nm":-20,"equivalent_bearing_N":500,"bearing_rpm":1000}]}
```

Use signed torque and speed segments, including transient demand. Apply gearbox losses by power direction. The solver exports peak and duration-weighted RMS motor torque, energy and mechanical braking demand. At zero speed verify the holding mechanism and actual efficiency separately. Omit both bearing fields and segment bearing data for torque only. For optional basic rolling-bearing life, provide supplier-derived equivalent dynamic loads under each reaction case. Each segment consumes revolutions × (P/C)^p / 10⁶ of the basic life, with p=3 for ball and 10/3 for roller. Check static capacity, reliability, lubrication, contamination, minimum loading, preload and misalignment separately. See [Schaeffler engineering reference](https://www.schaeffler.com/remotemedien/media/_shared_media/08_media_library/01_publications/schaeffler_2/catalogue_1/downloads_6/stt_de_en.pdf).

## Chain formers and radial cam machines

Run cam.py with ezdxf, and CadQuery plus cad.py for STEP export.

```json
{"base_radius_mm":40,"roller_radius_mm":5,"lift_mm":12,"rpm":60,"rise_deg":120,"high_dwell_deg":60,"return_deg":120,"moving_kg":0.5,"spring_N_mm":3,"preload_N":12,"pressure_limit_deg":30,"bore_mm":15,"thickness_mm":10,"samples":720,"export_step":true}
```

The radial model starts on +Y with a counterclockwise cam and a translating roller on the centerline. Rise and return follow 35u⁴ − 84u⁵ + 70u⁶ − 20u⁷ with dwell in the remaining interval. Derive pressure angle, signed pitch curvature, inward roller offset and ideal spring contact. Inspect cam.csv, contact margin, lift, jerk, clearance and max_mid_chord_error_mm. The STEP and DXF profiles are sampled polygons. Increase resolution, check chord and machining error independently, then use a qualified continuous production profile. The solver withholds profiles for detected undercut, separation, excessive angle or undersampling. Check for global interference independently.

For chain machines define master-shaft phase intervals for feed, grip, cut, bend, interlock, weld and eject as appropriate. Calculate cutting, plastic bending, springback, tool contact and weld duty from actual stock and process tests. Combine station forces and motor demand by angle. Include timing uncertainty, follower dynamics, backlash, roller bearing and spring fatigue and tool-change access. Verify simultaneous swept volumes. No universal phase buffer prevents collision. See [CMU mechanisms](https://www.cs.cmu.edu/~rapidproto/mechanisms/chpt6.html).

See [Machine studies](machine-studies.md) for integrated cases and [Evidence identity](evidence-identity.md) for revision-controlled project results.
