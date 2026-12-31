# A cantilever under changing forces

Use `member` to compare straight, slender, solid rectangular bars with an ideal clamp and a centroidal force at the free end. It follows one physical corner at a time. An alternating load can produce the same absolute peak at every step while reversing the sign of stress at that corner.

Start with the [five-section study](../assets/cases/design-member.json). In a workspace, `seed arm member` creates an editable copy. Confirm the force axes, support, complete duty, load factors, material condition, section and acceptance limits before ranking alternatives.

## Select the model

| Input | Meaning |
| --- | --- |
| `basis` | Record the source of the load history, support model, material values, concentration factors, margins and exclusions. |
| `length_mm`, `width_mm`, `depth_mm` | X span, Y width and Z depth. With an assembly, replace all three with `occurrence` in validation. The reopened part must have six plane faces and fill its global bounding box. Verify that the assumed fixed face is at minimum X. |
| `history_N` | One to 20,000 ordered rows of signed `[Fx, Fy, Fz]` in fixed global axes. Negative Fx compresses the bar. Supply actual simultaneous loads, including preload. Preserve extrema, reversals and dwell effects relevant to the model. |
| `E_MPa`, `proportional_MPa`, `yield_MPa` | Positive modulus, proportional limit and yield strength on a consistent temperature and material basis. Justify isotropy and the same stress limits in both directions. |
| `factor`, `Kt`, `Kts` | Design factor on yield demand and compressive force, elastic concentration for normal stress, and shear concentration. Each is at least one. Supply credible bounds for all applicable sites. |
| `max_slope_rad` | Positive small-slope limit up to 0.1 rad. This software ceiling does not establish that a particular rotation is acceptable. |
| `fatigue`, `fea` | Optional, independent requests. The example uses both. Inspect their status before interpreting missing outputs. |

The core profile takes direct dimensions and can calculate fatigue. A generated occurrence needs the engineering profile. The FEA comparison requires CalculiX `ccx` on PATH. For a standalone run use `python scripts/member.py INPUT.json NEW_FOLDER` with a resolved case containing numeric dimensions. For a design study put the model in an analysis `case` with `solver` set to `member`.

Use another model for torsion, eccentricity, off-axis sections, applied end moments, distributed loading, compliant supports, follower loads, impact, vibration or local buckling. Address imperfections, residual stresses, material scatter and manufacturing variation separately. A CAD box supplies dimensions only. It does not establish restraint, material grade, load paths or notch properties.

## Check the equations

Let L, b and h denote span, width and depth. Area A = bh. Use Iy = bh³/12 for Fz and Iz = hb³/12 for Fy. The elastic critical load is π² E min(Iy, Iz)/(2L)². Check the service load before computing deflection. Require factored compression strictly below the critical load. When compression or the eigenvalue check is present, require critical load divided by area at or below the proportional limit. An out-of-range column needs a different stability model.

For each plane, let F be its signed transverse force, P = −Fx, t = PL²/(EI) and q = √|t|. The small-slope equilibrium equation is EI v″(x) = F(L − x) + P(v(L) − v(x)). The root has zero displacement and slope.

| Axial load | v(L) divided by FL³/(EI) | Tip slope divided by FL²/(EI) |
| --- | --- | --- |
| Compression | (tan(q)/q − 1)/t | (sec(q) − 1)/t |
| Zero | 1/3 | 1/2 |
| Tension | (tanh(q)/q − 1)/t | (sech(q) − 1)/t |

The implementation uses a series near zero. Check root equilibrium with Mz = Fy L + P vy and My = −(Fz L + P vz). At each signed corner (y,z), nominal longitudinal stress is Fx/A − Mz y/Iz + My z/Iy. `YpZm` means positive Y and negative Z relative to the section center. Indices start at zero.

The static check combines Kt times the largest absolute normal stress with a rectangular shear estimate. In each plane take the larger of |F| and |F + P v′(L)|. Multiply the resultant by 1.5 Kts/A. Use √(σ² + 3τ²) with those separate maxima for a conservative section screen within this beam model. They can occur at different points. Check the proportional limit directly and the yield limit with `factor`. A slope or proportional-limit violation blocks fatigue and the solver comparison.

## Count damage at a fixed site

1. Supply a fatigue `basis`, `ultimate_MPa` at least as high as yield, `Kf` between one and Kt, integer `repeats` and a `damage_limit` in (0, 1]. Give at least two `curve_MPa_cycles` pairs of increasing positive fully reversed stress amplitude in MPa and decreasing positive cycles to failure. Account for surface, size, environment, manufacturing and reliability consistently. Avoid applying a notch correction twice.
2. Supply at least three states with actual variation. Close all three force components before repeating. Each study load represents a separate history. Combine sequential duties in the history itself. Up to two million transitions are counted as one finite sequence with shared endpoints. Arbitrary splits lose residual cycles.
3. Count rainflow ranges and means independently at each root corner. Retain the first start and end index of each identical range and mean, and separate full and half counts. For nominal range R and mean m, use corrected amplitude (Kf R/2)/(1 − max(0, Kt m)/ultimate). No life credit is taken for compressive mean stress.
4. Interpolate life on log stress and log cycles. The default `below_curve` policy is `stop`. Use `bound` only with a justified assumption that smaller amplitudes have at least the life at the first point. Those cycles are charged at that point and flagged. High amplitudes outside the curve always stop the run.
5. Sum n/N by site and compare the largest site total with the damage limit. Include residual half cycles. This is a longitudinal stress-life screen. It cannot establish multiaxial fatigue life, strain-life, crack growth, mean relaxation or load sequence interactions. A different critical site or significant alternating shear needs a separate assessment.

## Check the finite element evidence

Set `fea.elements` to two through five increasing element counts from 5 through 500. Supply Poisson ratio `nu` between −1 and 0.499, and positive `max_error_ratio` and `max_change_ratio` below one. Choose tolerances in advance. CalculiX expands quadratic B32 beams, with section directions Y and Z. Each level uses two separate jobs.

- `tip_NN` applies the simultaneous forces from the first state of maximum analytical lateral travel using geometric nonlinearity. Check the signed Y and Z tip components at full load. The study needs nonzero transverse travel.
- `eigen_NN` applies a separate unit compressive load to the straight member. Compare the smaller of the two positive buckling factors with Euler load in N. This eigenproblem does not include the bent preload state.

Divide the norm of the tip difference by analytical lateral travel. Divide the absolute eigenvalue difference by analytical critical load. Apply the same denominators to the change between the last two meshes. Both final errors and both changes must meet the declared limits. `UNRESOLVED` requires model review. Agreement covers these two responses only. Check additional load states, mesh families, restraint sensitivity and local stresses independently.

The larger of final discrepancy and last mesh change supplies the numerical allowance in mm or N. For the buckling ratio the calculation also checks sensitivity to a reduced critical load. These estimates do not bound stress, fatigue damage or modeling error. A small change on two grids alone cannot prove convergence.

## Read the evidence

For design expressions use `critical_N`, `max_compression_N`, `max_lateral_mm`, `max_slope_rad`, `peak_normal_MPa`, `combined_bound_MPa`, `buckling_ratio`, `slope_ratio`, `elastic_stress_ratio` or `yield_ratio`. With fatigue, `max_damage` and `damage_ratio` are dimensionless. A requested but blocked stage has no reported response. Diagnose the earlier failure first.

| Record | Review |
| --- | --- |
| `member_checks.csv` | Demand divided by its limit, comparison operator and outcome for each applicable check |
| `member_states.csv` | Force vector, moments, signed corner stresses, lateral motion and stress bounds for each input state |
| `member_cycles.csv` and `corner_damage.csv` | Counts, amplitudes, low-end assumptions, interpolated lives and site totals |
| `member_fea.csv` and `member_solver.json` | Mesh values, normalized discrepancies, state index and executable digest |
| `.inp`, `.log` and `.dat` | Solver inputs, diagnostics and responses for every requested mesh and job |

Keep the original receipt separately. Verification recomputes the analytical model, regenerates decks in memory, parses saved solver outputs and checks the tables. A fresh native run is needed to independently reproduce the solver results. Replay alone cannot authenticate the origin of untrusted solver files.

### Background reading

- [University of Arizona, column buckling](https://wp.optics.arizona.edu/optomech/wp-content/uploads/sites/53/2016/10/OPTI_222_W18.pdf#page=2) and [Suko and Adams, equation for transverse displacement under axial force](https://www.caee.ca/1CCEEpdf/18%20-%20Inelastic%20Response%20of%20Tall%20Steel%20Frames...%20M.%20Suko%20%26%20P.F.%20Adams.pdf#page=4)
- [Penn State, fatigue design procedure](https://www.me.psu.edu/sommer/me360/n06_fatigue.pdf) and [Rice University, fatigue and cycle counting](https://www.clear.rice.edu/mech403/HelpFiles/FatigueWhitePaper.pdf#page=6)
- [US Naval Academy, fatigue and cumulative damage](https://usna.edu/NAOE/_files/documents/Courses/EN380/Course_Notes/Ch12_Fatigue.pdf#page=6)
