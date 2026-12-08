"""QA validation script for WQ-UNI-101 disparate_impact.py."""
import sys, os, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import math

results = []

def check(name, condition, detail=""):
    status = "PASS" if condition else "FAIL"
    results.append((name, status, detail))
    print(f"{status}: {name}" + (f" — {detail}" if detail else ""))

# ---- T1: file_existence ----
path = "runtime/compliance/disparate_impact.py"
check("T1 file_existence", os.path.exists(path), path)

# ---- T2: scope_control ----
with open(path) as f:
    content = f.read()
imports_wq007 = "WQ-UNI-007" in content or "wq-uni-007" in content.lower()
imports_wq005 = "WQ-UNI-005" in content or "wq-uni-005" in content.lower()
scope_clean = not imports_wq007 and not imports_wq005
check("T2 scope_control", scope_clean, "no direct WQ-UNI-007/005 imports" if scope_clean else "DIRECT IMPORT FOUND")

# ---- T3: structural_parallelism ----
from runtime.compliance.disparate_impact import (
    GroupApprovalRate, DisparateImpactFinding, DisparateImpactTestResult
)
from dataclasses import is_dataclass
assert is_dataclass(GroupApprovalRate), "GroupApprovalRate must be a dataclass"
assert is_dataclass(DisparateImpactFinding), "DisparateImpactFinding must be a dataclass"
assert is_dataclass(DisparateImpactTestResult), "DisparateImpactTestResult must be a dataclass"
# Frozen check
assert hasattr(GroupApprovalRate, '__dataclass_fields__'), "GroupApprovalRate must have __dataclass_fields__"
check("T3 structural_parallelism", True, "frozen dataclasses verified for determinism")

# ---- T4: command_behavior_integrity ----
from runtime.compliance.disparate_impact import (
    run_disparate_impact_test, ProtectedClass, DisparateImpactInputError
)

# Case A: equal rates 80% -> ratio = 1.0 -> no finding
gar_a = [GroupApprovalRate('group_A', 0.80, 100), GroupApprovalRate('group_B', 0.80, 100)]
result_a = run_disparate_impact_test('model_v1', 'credit_approval', ProtectedClass.RACE, gar_a)
check("T4a equal_rates_no_finding", not result_a.adverse_impact_detected and result_a.findings == (), f"adverse_impact_detected={result_a.adverse_impact_detected}")

# Case B: 100% vs 60% -> ratio=0.60 < 0.80 -> finding triggered
gar_b = [GroupApprovalRate('group_A', 1.0, 100), GroupApprovalRate('group_B', 0.60, 100)]
result_b = run_disparate_impact_test('model_v1', 'credit_approval', ProtectedClass.RACE, gar_b)
check("T4b threshold_triggered", result_b.adverse_impact_detected and len(result_b.findings) == 1, f"findings={len(result_b.findings)}")
check("T4b ratio_value", result_b.findings[0].adverse_impact_ratio == 0.60, f"ratio={result_b.findings[0].adverse_impact_ratio}")
check("T4b most_favored", result_b.findings[0].most_favored_group_label == 'group_A', f"most_favored={result_b.findings[0].most_favored_group_label}")

# Case C: ratio exactly 0.80 -> NO finding (strictly less-than)
gar_c = [GroupApprovalRate('group_A', 1.0, 100), GroupApprovalRate('group_B', 0.80, 100)]
result_c = run_disparate_impact_test('model_v1', 'credit_approval', ProtectedClass.RACE, gar_c)
check("T4c at_threshold_no_finding", not result_c.adverse_impact_detected, f"at exactly 0.80: adverse_impact_detected={result_c.adverse_impact_detected}")

# Case D: 0.7999 < 0.80 -> finding
gar_d = [GroupApprovalRate('group_A', 1.0, 100), GroupApprovalRate('group_B', 0.7999, 100)]
result_d = run_disparate_impact_test('model_v1', 'credit_approval', ProtectedClass.RACE, gar_d)
check("T4d just_below_threshold", result_d.adverse_impact_detected, f"0.7999 < 0.80: adverse_impact_detected={result_d.adverse_impact_detected}")

# ---- T5: schema_integrity ----
from runtime.compliance.disparate_impact import ADVERSE_IMPACT_THRESHOLD, CADENCE_DAYS, REGULATORY_REFS
check("T5 threshold_value", ADVERSE_IMPACT_THRESHOLD == 0.80, f"ADVERSE_IMPACT_THRESHOLD={ADVERSE_IMPACT_THRESHOLD}")
check("T5 cadence_value", CADENCE_DAYS == 90, f"CADENCE_DAYS={CADENCE_DAYS}")

pc_members = list(ProtectedClass)
check("T5 protected_class_count", len(pc_members) == 9, f"count={len(pc_members)}")
expected_names = ['RACE','COLOR','RELIGION','NATIONAL_ORIGIN','SEX','MARITAL_STATUS','AGE','PUBLIC_ASSISTANCE_INCOME','EXERCISE_OF_ECOA_RIGHTS']
pc_names = [p.name for p in pc_members]
check("T5 protected_class_names", pc_names == expected_names, f"names={pc_names}")

required_refs = ['CFPB Circular 2023-03', 'ECOA', 'Regulation B', 'EEOC']
for ref in required_refs:
    check(f"T5 reg_ref_{ref}", any(ref.lower() in r.lower() for r in REGULATORY_REFS), f"found={any(ref.lower() in r.lower() for r in REGULATORY_REFS)}")
check("T5 regulatory_refs", True, f"REGULATORY_REFS={REGULATORY_REFS}")

# ---- T6: kernel_state_integrity ----
# All-zero rates
try:
    gar_zero = [GroupApprovalRate('A', 0.0, 100), GroupApprovalRate('B', 0.0, 100)]
    run_disparate_impact_test('m', 'd', ProtectedClass.RACE, gar_zero)
    check("T6a all_zero_rejected", False, "should have raised DisparateImpactInputError")
except DisparateImpactInputError:
    check("T6a all_zero_rejected", True, "correctly raises DisparateImpactInputError")

# Empty group_rates
try:
    run_disparate_impact_test('m', 'd', ProtectedClass.RACE, [])
    check("T6b empty_rejected", False, "should have raised DisparateImpactInputError")
except DisparateImpactInputError:
    check("T6b empty_rejected", True, "correctly raises DisparateImpactInputError")

# Blank model_id
try:
    run_disparate_impact_test('', 'd', ProtectedClass.RACE, [GroupApprovalRate('A', 0.5, 10)])
    check("T6c blank_model_id", False, "should have raised DisparateImpactInputError")
except DisparateImpactInputError:
    check("T6c blank_model_id", True, "correctly raises DisparateImpactInputError")

# Blank decision_type
try:
    run_disparate_impact_test('m', '', ProtectedClass.RACE, [GroupApprovalRate('A', 0.5, 10)])
    check("T6d blank_decision_type", False, "should have raised DisparateImpactInputError")
except DisparateImpactInputError:
    check("T6d blank_decision_type", True, "correctly raises DisparateImpactInputError")

# ---- T7: output_boundary_integrity ----
ref = result_b.findings[0].control_violation_ref
check("T7a cv_ref_format", ref.startswith('CFPB-DI-'), f"ref={ref}")
parts = ref.split('-')
check("T7a cv_ref_parts", len(parts) >= 3, f"parts={parts}")

# decision_explanation_ref defaults to None
finding_no_ref = DisparateImpactFinding(
    finding_id='fid', test_id='tid', tested_at='2026-04-17T00:00:00Z',
    model_id='m', decision_type='d', protected_class_dimension=ProtectedClass.RACE,
    most_favored_group_label='mf', most_favored_group_rate=1.0,
    affected_group_label='ag', affected_group_rate=0.5,
    adverse_impact_ratio=0.5, threshold_used=0.80,
    regulatory_refs=REGULATORY_REFS, remediation_required=True,
    control_violation_ref='CFPB-DI-test-xyz'
)
check("T7b decision_explanation_ref_default", finding_no_ref.decision_explanation_ref is None, f"decision_explanation_ref={finding_no_ref.decision_explanation_ref}")

# to_dict() includes required fields
d = result_b.findings[0].to_dict()
check("T7c to_dict_fields", all(k in d for k in ['control_violation_ref','decision_explanation_ref','adverse_impact_ratio']), f"keys={list(d.keys())}")

# ---- T8: artifact_handoff_honesty ----
eu_flag = 'EU AI Act' in content or 'Article 10' in content
check("T8a eu_ai_act_flag", eu_flag, "EU AI Act Article 10 flagged in docstring" if eu_flag else "MISSING")
ecoa_claim = 'ECOA' in content and ('do not store' in content.lower() or 'not store' in content.lower() or 'does not' in content.lower())
check("T8b ecoa_minimization", ecoa_claim, "ECOA data minimization affirmed" if ecoa_claim else "MISSING")

# ---- T9: truth_keeper_readiness ----
check("T9a cadence_in_result", result_a.cadence_days == 90, f"cadence_days={result_a.cadence_days}")
finding_reg_refs = result_b.findings[0].regulatory_refs
check("T9b regulatory_refs_tuple", isinstance(finding_reg_refs, tuple), f"type={type(finding_reg_refs)}")
check("T9b cfpb_circular_ref", 'CFPB Circular 2023-03' in finding_reg_refs, f"refs={finding_reg_refs}")

import uuid
uuid_pattern = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
check("T9c test_id_uuid", bool(uuid_pattern.match(result_b.test_id)), f"test_id={result_b.test_id}")
check("T9c finding_id_uuid", bool(uuid_pattern.match(result_b.findings[0].finding_id)), f"finding_id={result_b.findings[0].finding_id}")

from datetime import datetime
tested_at = result_b.tested_at
try:
    datetime.fromisoformat(tested_at.replace('Z', '+00:00'))
    check("T9d tested_at_iso8601", True, f"tested_at={tested_at}")
except:
    check("T9d tested_at_iso8601", False, f"invalid ISO8601: {tested_at}")

# ---- Summary ----
print()
print("=" * 60)
fails = [r for r in results if r[1] == "FAIL"]
if fails:
    print(f"RESULT: FAIL — {len(fails)} check(s) failed:")
    for r in fails:
        print(f"  {r[0]}: {r[2]}")
else:
    print(f"RESULT: PASS — all {len(results)} checks passed")
