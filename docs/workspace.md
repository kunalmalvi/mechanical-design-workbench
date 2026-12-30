# Use the browser workspace

[Open the workbench](https://kunalmalvi.github.io/mechanical-design-workbench/) · [Handbook](index.md) · [Local engineering workflow](../references/workspace.md)

You can explore a problem without an account, AI service or installed engineering software. The [AI skill and Python tools](agents.md) take over when you need to inspect project files, create CAD or run a detailed simulation.

## Make a plan

1. Describe your project in the box on the [home page](https://kunalmalvi.github.io/mechanical-design-workbench/). A rough idea is enough. You can also choose **Design something**, **Check a design** or **Fix a problem** to start with guidance.
2. Pick **Build my plan**. Check the suggested goal and topics. English keywords suggest possible areas to investigate. Pick topics yourself for any project or language. Add or remove a topic to change the questions and next steps. **Suggest again** replaces the topic selection using the current description.
3. Fill in what you know, including units. Unanswered questions stay open. Switch to **Engineering detail** to see technical checks. The workspace organizes your inputs without confirming that a requirement is correct.
4. Visit [Calculators](https://kunalmalvi.github.io/mechanical-design-workbench/#calculators) or [Compare](https://kunalmalvi.github.io/mechanical-design-workbench/#compare) and use **Add to my plan** to attach results. Each attachment records the numbers at that point. Remove obsolete copies after changes.
5. Review the full brief. **Save plan** exports a readable text file. **Copy AI brief** prepares the same text for a [configured agent](agents.md). Sending the text to another service is your decision.

## Leave and return

**Save draft** writes a local JSON file of the current brief, selected topics, visible answers, explanation level and attached notes. Use **Open draft** on the home page to resume. The draft excludes unselected topics, unattached calculator inputs and the editable comparison table. Choose **New project** on the plan page before starting unrelated work. Save first.

Entries live in page memory. Closing or reloading can discard them. The app has no analytics, database, project upload or cloud backup. It loads its scripts, type and illustrations from the site. Browser features, extensions, downloads, clipboard and external links have their own privacy settings. Only open drafts you trust. The file limit is 1 MB. Inspect all imported text before sharing it with another person or an AI agent.

## Explore a number

- Replace every example value relevant to your problem. The unit beside a measurement specifies how the number is read. To preserve the same quantity when changing units, use **Convert units** first. A pound of mass and a pound-force measure different things.
- For supported calculations, a chart varies one input while holding others fixed. Select a row to use that value. **Restore example** restores the starting numbers for the active tool.
- Fit uses independent dimensional limits. Check both gap extremes. A positive gap alone cannot guarantee an acceptable fit. Static force, power, mass and cost estimates apply only under the stated assumptions. Values use floating-point arithmetic and display up to eight significant digits.
- In the [interactive lab](https://kunalmalvi.github.io/mechanical-design-workbench/#lab), use the sliders to explore four example models. Expand the assumptions to see the equation and original study input. These examples choose the first option meeting the modeled limits.

## Watch a moving assembly

[Open the motion comparison](https://kunalmalvi.github.io/mechanical-design-workbench/#motion). Press **Play** and try **Closest sample** for each post position. The arm and post meet midway through the original move. Moving the post farther from the pivot keeps the parts apart in this rigid-body model. The interval display shows the smallest recorded sample in that interval. Use the conservative path bound for the clearance decision.

The hosted site uses the same STEP tessellations, poses and interval evidence for both views. With WebGL 2, drag to rotate the 3D assembly or select **Top view** to see the tip trajectory. Browsers without WebGL 2 open the top view automatically. Red indicates a flagged interval. The closest sample jumps to the recorded time. These controls replay the [swing study](../assets/cases/design-swing.json). To evaluate another assembly, [run your own model](../references/mechanisms.md).

## Compare alternatives

Give two to four alternatives distinct names. Each row is one numerical measurement with the same unit and basis across all options. Enter the unit in the row label. A preference for **Lower** sets an optional maximum. **Higher** sets an optional minimum. Equality satisfies a limit. Use one row for each bound if a measure has both a minimum and a maximum.

Select one row as the priority. Only eligible options compete on that value. Ties and cases where nothing qualifies are shown explicitly. A blank measurement stops the comparison. A blank limit adds no constraint. The tool cannot infer omitted safety, cost or engineering requirements. Preserve qualitative requirements separately in the plan.

## What the illustration shows

The home page uses an original, illustrative planetary gearbox. Select a label or move the separation slider to inspect the arrangement. It does not represent a calculated design or a manufacturable gear profile. The same workspace accepts other projects without selecting any machine family.

## Run the site locally

Use the current source checkout for the updated browser tools. From its root, run the following command and open [the local workspace](http://127.0.0.1:8000/).

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory docs
```

Only serve the documentation folder. Stop with Ctrl+C. The browser tools require JavaScript. No build step or remote script is required. Use version 6.3.0 or later for this interface.
