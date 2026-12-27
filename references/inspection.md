# Drawing, prototype and simulation review

## Establish evidence

Record file identity, part and assembly ID, revision, issue status, sheet count, test ID, machine configuration, serial number, units, coordinate systems and the intended acceptance criterion. Work on copies. Preserve raw results and immutable references. Use the available document or video understanding tools to interpret the actual material alongside the extraction below. Never infer observation from a filename. When data conflicts, quote the relevant dimensions, sheet location or timestamps, show the consequence and identify which source governs or needs clarification.

## Drawings

Run evidence.py with `{"file":"drawing.pdf","pages":[1,2],"dpi":180}`. Use PyMuPDF. Optional clip_pt gives [left,top,right,bottom] in displayed PDF points from the upper left. Re-render dense callouts at higher resolution. Inspect rendered pages and details visually alongside the positioned words. For scanned pages use OCR on the rendered page and confirm against the image. Resolve diameter vs radius, decimal separators, leaders, tolerance signs, surface symbols, GD&T frames and superscripts visually. Do not scale an image for a missing production dimension.

Use `{"file":"plate.dxf"}` with ezdxf for top-level layout, handle, entity, text, circles, block and dimension inspection. Check dimension text overrides against actual geometry with block transforms, OCS, unit scaling, viewports and dimension styles accounted for. Compare STEP using cad.py. Verify drawing revision and applicable projection before reconciling parts. Check the following.

- Title block, material condition, treatment, coating, finish, general tolerances, units, views, detail scales, missing sections, contradictory or duplicate dimensions.
- Datum sequence and accessibility, functional interfaces, pattern location, true position and modifiers, envelope, fits and inspection feasibility. Check both mating parts and common datums.
- Hole depth vs thread engagement, drill tip, counterbores, relief, tool access, fillets, minimum walls, bend allowances, weld definitions, distortion and edge break.
- Assembly balloons, quantities, purchased item revision, orientation, lubrication, fasteners, torque and locking requirements, access and service paths.

Return a prioritized register with ID, file, sheet and zone, observed requirement, consequence, proposed correction, evidence needed and owner if known. Attach marked views if useful. Label transcription uncertainty.

## Prototype and simulation video

Use FFmpeg and FFprobe with evidence.py. Start with a sparse survey, e.g. `{"file":"test.mp4","start_s":0,"end_s":12,"stride":12,"max_frames":40}`. Inspect actual images. Repeat around events with stride 1. Use probe.json, frames.csv and decode.log. Times are presentation timestamps relative to the first decoded video frame. Check sampling gaps, edits, duplicates, variable frame rate, playback speed, rotation and cap_reached. Follow the visible sequence through start, steady motion, transients and stop. Use audio separately when relevant. A rendered solver animation has a different clock from physical time.

For a single distinct visible color marker, add e.g. `"marker":{"rgb":[255,0,0],"tolerance":45,"min_pixels":20,"roi_px":[10,20,300,160]}`. Confirm RGB distance, connected region, pixel area and centroid against multiple actual frames. Use a fixed ROI in displayed pixels. Reject missing, ambiguous, occluded or implausibly jumping tracks. Add mm_per_px only with a measured reference in the same plane and fixed, aligned camera. Otherwise keep pixels. Report observed span, sampling interval, calibration method and uncertainty. A limited segment may miss the true extremes. Use a calibrated homography or stereo setup for perspective or out-of-plane motion. Never infer physical loading, vibration frequency beyond sampling limits, internal clearance, exact temperature or root cause from appearance alone.

For experimental comparison align clocks and frames, define events, preserve timestamps and use repeated cycles. State how derivatives were filtered. Compare observed vs predicted travel, period, phase, amplitude, RMS error, hysteresis and uncertainty. Treat blur, aliasing and rolling shutter explicitly. Pair suspect frames with alternatives and the next discriminating check.

## Review solver deliverables

Request raw input, material and boundary definitions, mesh statistics, time steps, convergence logs, reactions, field units and export scaling when absent. Inspect actual output for distorted shapes, deformed scale, clipped legend, extrapolation, averaging, singularities, mode normalization, field range, divergence and discontinuities. Identify whether a plot shows a peak, range, RMS or signed component. Reconcile force, energy, mass and measured channels independently. State what a screenshot alone cannot establish. Use references/analysis.md for reruns.
