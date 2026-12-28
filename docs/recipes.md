# Worked examples

Run from the repository root after [installation](installation.md). Keep separate output paths for each attempt. These exercises test methods with illustrative inputs. Replace assumptions and criteria for project work.

## Will the parts still fit?

A hole can be larger than its pin and still leave too little room on one side. Use the [two-pin fixture](../assets/cases/design-pattern.json) in the engineering environment to compare three hole sizes. The study checks both pins in the assembly STEP and again in the individual part exports.

```bash
mkdir -p runs
python scripts/machine.py run assets/cases/design-pattern.json runs/pattern --details
python scripts/machine.py verify assets/cases/design-pattern.json runs/pattern --sha256 MANIFEST_SHA256 --details
```

Replace `MANIFEST_SHA256` with the independently retained `manifest_sha256` from the run. Open `runs/pattern/report.html`. Inspect `candidates.csv` and the selected `search/D0002/assembly/mates.csv` and `part_mates.csv`. All values below are in millimetres.

| Bore | Diametral range | Least one-sided gap | Decision |
| ---: | ---: | ---: | --- |
| 10.04 | 0.024 to 0.056 | 0.001 | Below the 0.008 working gap |
| 10.06 | 0.044 to 0.076 | 0.011 | Selected with 0.003 to spare |
| 10.10 | 0.084 to 0.116 | — | Rejected before CAD at the 0.080 upper limit |

Check the selected result by hand. Take half the minimum diametral clearance of 0.044, then subtract the 0.004 modeled offset and the additional 0.007 position allowance. Both pins retain 0.011. The shaft projects 1 mm past each end of the 12 mm bore, so shifting by 0.5 mm either way still leaves 12 mm engaged.

For a recorded workspace, use `workbench.py seed fixture pattern` in the [workspace procedure](../references/workspace.md). Its [independent checks](../assets/handoffs/pattern.json) cover the diameter extremes. Check radial clearance and engagement separately as above. Replace the illustrative dimensions, requirements and bounds with your own. Review [what the model covers](../references/general-design.md#fit-and-gap-checks) and measure actual parts before relying on the predicted fit.

## Explore the mill design study

Use the engineering environment. The example evaluates six catalogue combinations, retains the reasons for rejection, generates the selected roll and bearing geometry and verifies the installed gap. It uses illustrative loads and prices. Run these commands from a fresh checkout.

```bash
mkdir -p runs
python scripts/mill.py assets/cases/mill.json runs/mill
python scripts/wireline.py assets/cases/wireline.json runs/wireline
```

Open runs/mill/viewer.html locally in a WebGL 2 browser. Inspect the exploded view, hide parts and compare the fitted assembly with assembly.step. Read alternatives.csv to understand why an option was rejected. The roll bodies and ring envelopes represent a subsystem. Detailed bearings, chocks, frames, drives and safeguards require further engineering.

The [machine studies guide](../references/machine-studies.md) includes tested input files for swept clearance, MuJoCo, CalculiX contact, bolt preload, an offline PLC fault matrix, stock removal, forming and gyroid sections. It also documents Blender rendering, engineering change review and measured vibration analysis.

## Check a machined plate and a flat panel

Use the engineering environment. The examples are editable inputs. Run the following once from a fresh checkout, choosing a new directory for subsequent runs.

```bash
S="$PWD"
cp -R assets/cases runs-plate
(
  cd runs-plate
  python "$S/scripts/plate.py" locator.json runs/locator
  python "$S/scripts/plate.py" panel.json runs/panel
  python "$S/scripts/cutcheck.py" panel_audit.json runs/inspection
)
```

Open the generated detail.pdf and holes.csv in each part folder. Check the numeric rule results and basis. The CNC example exercises blind holes and counterbores. The flat panel produces a DXF, which the checker reads back as exact curves, extrudes and compares against STEP. A displaced bore can pass area and count checks while breaking an assembly interface. The [manufacturing guide](../references/manufacturing.md) covers supported geometry, process limits and diagnostic examples.

When evaluating a supplier change, keep the approved case fixed and point step at the proposed part. Compare its actual cut file to the original reference independently. A failure requires review. A completed calculation does not grant manufacturing approval.

## Run a mesh refinement study

```bash
mkdir -p runs
python scripts/convergence.py assets/cases/flow.json runs/flow-01
cat runs/flow-01/result.json
```

This core example solves a fully developed channel flow at three grid resolutions and compares bulk velocity against 0.0125 m/s. Check each change and the final reference error in the history. A successful process exit alone does not mean the model met its limits. See the [verification guide](../references/verification.md) for additional cases, expected failures, optional tools and the limits of each method.

## Try a tolerance stack

The example uses dimensions in millimetres. It checks the worst-case **diametral clearance** of a bore and pin.

```bash
mkdir -p runs
cat > runs/fit.json <<'JSON'
{
  "terms": [
    {"name":"bore","coefficient":1,"nominal_mm":10.08,"lower_mm":10.06,"upper_mm":10.10},
    {"name":"pin","coefficient":-1,"nominal_mm":10,"lower_mm":9.99,"upper_mm":10.01}
  ],
  "limits_mm":[0.04,0.12]
}
JSON
python scripts/stack.py runs/fit.json runs/fit-01
cat runs/fit-01/result.json
```

Expect 0.08 mm nominal clearance and 0.05–0.11 mm worst-case clearance. Choose a fresh output directory for every run. The runners preserve the input, result and checksums. Inspect the engineering criteria and warnings before accepting a result.
