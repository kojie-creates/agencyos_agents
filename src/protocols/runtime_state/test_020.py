"""QA for WQ-UNI-020."""
import sys

for m in list(sys.modules.keys()):
    if any(x in m for x in ('hndl', 'crypto_agility', 'crypto_lifecycle')):
        del sys.modules[m]

from runtime.compliance.invariant.hndl_risk_enforcer import check_encryption_risk, flag_long_lived_quantum_vulnerable_data, RiskLevel

MULT = {"RSA-2048": 3, "RSA-4096": 2, "EC-P256": 3, "EC-P384": 2, "X25519": 3}

tests = [
    ('AES-256', 3650, RiskLevel.NONE),
    ('RSA-2048', 3650, RiskLevel.NONE),   # 10950 >= 1825
    ('RSA-2048', 200, RiskLevel.MEDIUM),   # 600 >= 365
    ('EC-P256', 400, RiskLevel.LOW),       # 1200 >= 1095
    ('EC-P256', 100, RiskLevel.HIGH),      # 300 >= 30
    ('EC-P384', 100, RiskLevel.HIGH),      # 200 >= 30
    ('EC-P384', 200, RiskLevel.MEDIUM),    # 400 >= 365
    ('X25519', 15, RiskLevel.HIGH),        # 45 >= 30
    ('X25519', 5, RiskLevel.CRITICAL),     # 15 < 30
    ('RSA-4096', 730, RiskLevel.LOW),      # 1460 >= 1095
    ('EC-P384', 10, RiskLevel.CRITICAL),   # 20 < 30
    ('RSA-2048', 5, RiskLevel.CRITICAL),   # 15 < 30
]

all_ok = True
for algo, ret, expected in tests:
    r = check_encryption_risk('d', algo, ret)
    ok = r.risk_level == expected
    if not ok:
        all_ok = False
        eff = ret * MULT.get(algo, 0)
        print(f'FAIL: {algo} {ret}d eff={eff} -> got {r.risk_level.value}, exp {expected.value}')
    else:
        print(f'PASS: {algo} {ret}d -> {r.risk_level.value}')

# flag filter test
inventory = [
    {'data_id': 'safe', 'algorithm': 'AES-256', 'retention_period_days': 3650},
    {'data_id': 'ec-p256-400', 'algorithm': 'EC-P256', 'retention_period_days': 400},
    {'data_id': 'ec-p384-200', 'algorithm': 'EC-P384', 'retention_period_days': 200},
    {'data_id': 'x25519-15', 'algorithm': 'X25519', 'retention_period_days': 15},
    {'data_id': 'rsa-5', 'algorithm': 'RSA-2048', 'retention_period_days': 5},
    {'data_id': 'unknown', 'algorithm': 'BLAKE3', 'retention_period_days': 3650},
]
results = flag_long_lived_quantum_vulnerable_data(inventory)
levels = {r.risk_level for r in results}
ids = {r.data_id for r in results}
print(f'\nFlag results: {sorted(ids)} (levels: {sorted(l.value for l in levels)})')
for r in results:
    if r.risk_level in (RiskLevel.NONE, RiskLevel.LOW):
        print(f'FAIL: {r.data_id} returned {r.risk_level.value} but should be >= MEDIUM')
        all_ok = False
# ec-p384-200 should be MEDIUM (eff=400>=365) -> returned
assert 'ec-p384-200' in ids, f'ec-p384-200 not in results: {ids}'
# ec-p256-400 should be LOW (eff=1200>=1095) -> NOT returned (filtered out)
assert 'ec-p256-400' not in ids, f'ec-p256-400 should not be returned: {ids}'
print('PASS: flag filter correctly excludes LOW')

if all_ok:
    print('\nWQ-UNI-020 QA: ALL CHECKS PASSED')
else:
    print('\nWQ-UNI-020 QA: SOME CHECKS FAILED')
    sys.exit(1)
