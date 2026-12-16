---
layout: default
title: Human-explainable assessment reporting
parent: Implement RAHP
---
# Human-explainable assessment reporting

For new substantive explanatory reports, use the additive [v1 schema](../method/schema/explanatory-report.schema.json). Each finding MUST explain the finding, practical meaning, risk and harm, mitigation, verification, and accountability. Include uncertainty and distinguish proposed mitigation from existing controls and demonstrated effectiveness. Illustrative scenarios are not observed harm. A competent reviewer must judge substantive quality; validation cannot establish truth or readability.

The reference CLI validates exact canonical controller identity, result digest, source pins, outcome, and a caller-supplied complete finding-ID inventory, then renders Markdown from the same structured record. The caller must derive the inventory from authoritative assessment scope, not from the proposed report. This bounded initial contract supports terminal canonical controller results, not normalized-result or specialist-result adapters. Runtime assertions require referenced controller evidence; the validator checks identity, not evidence sufficiency. It conservatively rejects verified-control assertions outside PASS and observed-defect assertions outside FAIL. No result schema or engine semantics change.

```sh
python3 tools/explanatory_report.py --report report.json --result result.json --required-ids required.json --out report.md
python3 -m unittest discover -s tests -p 'test_explanatory_report.py'
```

The test fixtures exercise all four outcomes and missing/contradictory data. Publication owners must invoke the gate before publication and review the actual explanations. Historical reports are not retrospectively invalidated. No external write, assurance import or risk acceptance is authorized.
