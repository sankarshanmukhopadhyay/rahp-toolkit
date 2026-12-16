import copy
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import explanatory_report as er
import jsonschema

def fixture(outcome):
    result = {"schema":"rahp-assurance-run-state/v1","terminal":True,"assessment_id":"test-only","outcome":outcome,"source_pins":[{"repository":"example/target","revision":"a"*40}],"evidence":[]}
    status = {"PASS":"verified_control","FAIL":"observed_defect","INDETERMINATE":"evidence_gap","NOT_APPLICABLE":"not_applicable"}[outcome]
    refs = ["R1"] if outcome in ("PASS","FAIL") else []
    result["evidence"] = [{"requirement_id":r} for r in refs]
    row = dict(id="R1",evidence_status=status,evidence_refs=refs,harm_status="potential" if outcome!="NOT_APPLICABLE" else "not_applicable",mitigation_status="proposed" if outcome!="NOT_APPLICABLE" else "not_applicable")
    row.update({k:"Illustrative context and rationale" for k in er.DIMENSIONS})
    report = dict(schema="rahp-explanatory-report/v1",assessment_id=result["assessment_id"],result_sha256=er.digest(result),outcome=outcome,source_pins=result["source_pins"],scope_note="Synthetic fixture, not assurance evidence.",findings=[row])
    return report,result,["R1"]

class ReportTests(unittest.TestCase):
    def test_outcomes(self):
        for outcome in ("PASS","FAIL","INDETERMINATE","NOT_APPLICABLE"):
            with self.subTest(outcome=outcome):
                self.assertIn(outcome, er.render(*fixture(outcome)))
    def test_reject(self):
        for kind in ("missing","blank","digest","outcome","foreign","duplicate","omitted","harm","verified","reference","nonterminal"):
            report,result,ids=fixture("INDETERMINATE")
            row=report["findings"][0]
            if kind=="missing": del row["mitigation"]
            elif kind=="blank": row["verification"]="   "
            elif kind=="digest": report["result_sha256"]="b"*64
            elif kind=="outcome": report["outcome"]="PASS"
            elif kind=="foreign": report["source_pins"]=[{"repository":"other/repo","revision":"b"*40}]
            elif kind=="duplicate": report["findings"].append(copy.deepcopy(row))
            elif kind=="omitted": ids.append("R2")
            elif kind=="harm": row["harm_status"]="observed"
            elif kind=="verified": row["mitigation_status"]="verified"
            elif kind=="reference": row["evidence_refs"]=["unknown"]
            else: result["terminal"]=False
            with self.subTest(kind=kind), self.assertRaises((ValueError,jsonschema.ValidationError)):
                er.render(report,result,ids)
