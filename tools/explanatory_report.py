#!/usr/bin/env python3
"""Validate and render an additive, evidence-bound explanatory report.
No result mutation, external writes, risk acceptance or independent review.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path
import jsonschema

SCHEMA = Path(__file__).resolve().parents[1] / "method/schema/explanatory-report.schema.json"
DIMENSIONS = ("finding", "practical_meaning", "risk_and_harm", "mitigation", "verification", "accountability")

def digest(result):
    return hashlib.sha256(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()

def validate(report, result, required_ids):
    jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text())).validate(report)
    if result.get("schema") != "rahp-assurance-run-state/v1" or result.get("terminal") is not True:
        raise ValueError("terminal canonical controller result required")
    for field in ("assessment_id", "outcome", "source_pins"):
        if report[field] != result.get(field):
            raise ValueError("result binding mismatch: " + field)
    if report["result_sha256"] != digest(result):
        raise ValueError("result digest mismatch")
    ids = [row["id"] for row in report["findings"]]
    if not required_ids or len(ids) != len(set(ids)) or set(ids) != set(required_ids):
        raise ValueError("finding coverage mismatch")
    if len(required_ids) != len(set(required_ids)):
        raise ValueError("duplicate required finding identity")
    evidence = {row.get("requirement_id") for row in result.get("evidence", []) if isinstance(row, dict)}
    for row in report["findings"]:
        refs = set(row["evidence_refs"])
        if not refs.issubset(evidence):
            raise ValueError("unknown runtime evidence reference")
        if row["evidence_status"] in ("observed_defect", "verified_control") or row["harm_status"] == "observed" or row["mitigation_status"] == "verified":
            if not refs:
                raise ValueError("runtime assertion without evidence")
        if row["evidence_status"] == "evidence_gap" and (row["harm_status"] == "observed" or row["mitigation_status"] == "verified"):
            raise ValueError("evidence gap cannot establish harm or effective mitigation")
        if row["evidence_status"] == "verified_control" and result["outcome"] != "PASS":
            raise ValueError("verified control requires PASS in this bounded report contract")
        if row["evidence_status"] == "observed_defect" and result["outcome"] != "FAIL":
            raise ValueError("observed defect requires FAIL in this bounded report contract")
        if (row["evidence_status"] == "not_applicable") != (result["outcome"] == "NOT_APPLICABLE"):
            raise ValueError("applicability mismatch")

def render(report, result, required_ids):
    validate(report, result, required_ids)
    def cell(value):
        return html.escape(value).replace("|", "&#124;").replace("\n", " ").replace("\r", " ")
    lines = ["# Human-explainable assessment report", "", "**Outcome:** " + report["outcome"], "", cell(report["scope_note"]), "",
             "| ID / evidence status | Finding | Practical meaning | Risk and harm | Mitigation | Verification | Accountability |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in report["findings"]:
        lines.append("| " + " | ".join(cell(x) for x in [row["id"] + " / " + row["evidence_status"] + " / harm: " + row["harm_status"] + " / mitigation: " + row["mitigation_status"]] + [row[k] for k in DIMENSIONS]) + " |")
    return "\n".join(lines) + "\n"

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("report", "result", "required-ids", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args()
    report, result, ids = [json.loads(x.read_text()) for x in (a.report, a.result, a.required_ids)]
    output = render(report, result, ids)
    a.out.write_text(output, encoding="utf-8")

if __name__ == "__main__":
    main()
