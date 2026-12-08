import sys
sys.path.insert(0, '.')
from tools.ticketing.client import default_client
client = default_client()

def route_to_engineering(wq_id, title, constraints_extra=""):
    client.update_ticket(wq_id, stage='product_steward', current_owner='harness-B-certframe')
    client.record_handoff(
        wq_id,
        from_stage='product_steward',
        to_stage='product_steward',
        from_owner='product steward',
        to_owner='harness-B-certframe',
        packet={
            'signal': 'implementation',
            'primary_owner': 'engineering',
            'supporting_roles': [],
            'task_goal': title,
            'inputs': [
                'context/compliance/ (SOC 2 TSC)',
                'team/core_execution_loop.md',
                'context/agents/engineering.md',
            ],
            'constraints': [
                'Domain: SOC 2 Trust Services Criteria — do NOT modify US financial FINRA/SR 11-7 or HIPAA paths',
            ] + ([constraints_extra] if constraints_extra else []),
            'stop_condition': 'Engineering has produced implementation artifact and handed off to QA',
            'handoff_to': 'engineering',
        },
        created_by='harness-B-certframe',
    )
    client.append_note(wq_id, author='harness-B-certframe', kind='routing',
        body='PS routing: implementation signal, routed direct to engineering.')

# WQ-UNI-103
client.update_ticket('WQ-UNI-103', stage='product_steward', current_owner='harness-B-certframe')
client.record_handoff(
    'WQ-UNI-103', from_stage='product_steward', to_stage='product_steward',
    from_owner='product steward', to_owner='harness-B-certframe',
    packet={
        'signal': 'implementation',
        'primary_owner': 'engineering',
        'supporting_roles': [],
        'task_goal': 'Define personnel competence requirements and awareness program for ISO 42001 Clauses 7.2/7.3',
        'inputs': ['context/compliance/', 'context/agents/engineering.md', 'team/core_execution_loop.md'],
        'constraints': [
            'Domain: ISO 42001 AI management system only — no US financial or HIPAA paths',
            'Control mapping: ISO 42001 Clause 7.2 (Competence) + 7.3 (Awareness)',
            'Artifact type: governance documentation',
            'May reference WQ-UNI-102 risk assessment output when available (102 is foundation)',
        ],
        'stop_condition': 'Engineering has produced implementation artifact and handed off to QA',
        'handoff_to': 'engineering',
    },
    created_by='harness-B-certframe',
)
client.append_note('WQ-UNI-103', author='harness-B-certframe', kind='routing',
    body='PS routing: implementation signal, routed direct to engineering (no architect stage).')

# WQ-UNI-105
client.update_ticket('WQ-UNI-105', stage='product_steward', current_owner='harness-B-certframe')
client.record_handoff(
    'WQ-UNI-105', from_stage='product_steward', to_stage='product_steward',
    from_owner='product steward', to_owner='harness-B-certframe',
    packet={
        'signal': 'implementation',
        'primary_owner': 'engineering',
        'supporting_roles': [],
        'task_goal': 'Define vendor risk management procedures satisfying SOC 2 TSC CC9.2',
        'inputs': ['context/compliance/', 'team/core_execution_loop.md', 'context/agents/engineering.md'],
        'constraints': [
            'Domain: SOC 2 CC9.2 Vendor & Third-Party Risk — no US financial or HIPAA paths',
            'Control mapping: SOC 2 CC9.2',
            'Artifact type: vendor risk management procedure document',
            'May share infra with WQ-UNI-106 availability work (vendor catalog reuse)',
        ],
        'stop_condition': 'Engineering has produced implementation artifact and handed off to QA',
        'handoff_to': 'engineering',
    },
    created_by='harness-B-certframe',
)
client.append_note('WQ-UNI-105', author='harness-B-certframe', kind='routing',
    body='PS routing: implementation signal, routed direct to engineering. CC9.2 may share infra with availability (106).')

# WQ-UNI-107
client.update_ticket('WQ-UNI-107', stage='product_steward', current_owner='harness-B-certframe')
client.record_handoff(
    'WQ-UNI-107', from_stage='product_steward', to_stage='product_steward',
    from_owner='product steward', to_owner='harness-B-certframe',
    packet={
        'signal': 'implementation',
        'primary_owner': 'engineering',
        'supporting_roles': [],
        'task_goal': 'Define key destruction and secure data disposal procedures satisfying SOC 2 TSC C1.2',
        'inputs': ['context/compliance/', 'team/core_execution_loop.md', 'context/agents/engineering.md'],
        'constraints': [
            'Domain: SOC 2 C1.2 Secure Disposal — no US financial FINRA/SR 11-7 or crypto primitive paths',
            'Control mapping: SOC 2 C1.2 (secure disposal of confidential information)',
            'Artifact type: key destruction + data disposal procedure',
            'Build on existing UCL-003 (AES-256-GCM encryption) control surface',
        ],
        'stop_condition': 'Engineering has produced implementation artifact and handed off to QA',
        'handoff_to': 'engineering',
    },
    created_by='harness-B-certframe',
)
client.append_note('WQ-UNI-107', author='harness-B-certframe', kind='routing',
    body='PS routing: implementation signal, routed direct to engineering. UCL-003 (AES-256-GCM) is existing baseline.')

print('WQ-UNI-103, 105, 107 routed to engineering')

# WQ-UNI-106 → architect (structural_design)
client.update_ticket('WQ-UNI-106', stage='architect', current_owner='harness-B-certframe')
client.record_handoff(
    'WQ-UNI-106', from_stage='product_steward', to_stage='architect',
    from_owner='product steward', to_owner='architect',
    packet={
        'signal': 'structural_design',
        'primary_owner': 'architect',
        'supporting_roles': [],
        'task_goal': 'Define system availability SLA commitments and recovery testing procedures for SOC 2 TSC A1.1/A1.3',
        'inputs': ['context/compliance/', 'team/core_execution_loop.md', 'context/agents/architect.md'],
        'constraints': [
            'Domain: SOC 2 A1.1/A1.3 Availability — no US financial or HIPAA paths',
            'Control mapping: SOC 2 A1.1 (availability commitments) + A1.3 (recovery testing)',
            'Artifact type: SLA + recovery testing governance artifact',
            'May coordinate with CC9.2 vendor risk (WQ-UNI-105) on shared infra assumptions',
        ],
        'stop_condition': 'Architect has defined structural constraints and handed off to Engineering',
        'handoff_to': 'architect',
    },
    created_by='harness-B-certframe',
)
client.append_note('WQ-UNI-106', author='harness-B-certframe', kind='routing',
    body='PS routing: structural_design signal, routed to architect. Availability SLAs may share infra with vendor risk (105).')
print('WQ-UNI-106 routed to architect')

# WQ-UNI-108 → architect (structural_design)
client.update_ticket('WQ-UNI-108', stage='architect', current_owner='harness-B-certframe')
client.record_handoff(
    'WQ-UNI-108', from_stage='product_steward', to_stage='architect',
    from_owner='product steward', to_owner='architect',
    packet={
        'signal': 'structural_design',
        'primary_owner': 'architect',
        'supporting_roles': [],
        'task_goal': 'Define privacy governance artifact covering SOC 2 TSC P1.x Privacy Criteria',
        'inputs': ['context/compliance/', 'team/core_execution_loop.md', 'context/agents/architect.md'],
        'constraints': [
            'Domain: SOC 2 P1.x Privacy — no US financial FINRA/SR 11-7 or HIPAA/HITRUST paths',
            'Control mapping: SOC 2 P1.x (notice, choice, collection, use/retention, disclosure, accuracy, access, interception, secondary use)',
            'Artifact type: privacy governance artifact',
            'May intersect with Harness C HITRUST log-retention (WQ-UNI-109) via privacy/retention policy surface — coordinate at Architect stage',
        ],
        'stop_condition': 'Architect has defined structural constraints and handed off to Engineering',
        'handoff_to': 'architect',
    },
    created_by='harness-B-certframe',
)
client.append_note('WQ-UNI-108', author='harness-B-certframe', kind='routing',
    body='PS routing: structural_design signal, routed to architect. P1.x privacy may intersect with Harness C HITRUST log-retention (109).')
print('WQ-UNI-108 routed to architect')

print('\nAll 6 tickets routed:')
print('  WQ-UNI-102 → architect (structural_design)')
print('  WQ-UNI-103 → engineering (implementation)')
print('  WQ-UNI-105 → engineering (implementation)')
print('  WQ-UNI-106 → architect (structural_design)')
print('  WQ-UNI-107 → engineering (implementation)')
print('  WQ-UNI-108 → architect (structural_design)')