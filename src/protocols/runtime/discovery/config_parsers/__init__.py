"""
Config parsers for ConfigAuditScanner.

Each module in this directory implements parsing for one configuration
management backend. All parsers implement a common interface:
    parse(content: str, source_path: str) -> list[DiscoveredAgent]

Module layout:
    signature.py      -- SHA-256 canonical signature generation
    terraform.py      -- Terraform / OpenTofu parser
    helm.py           -- Helm / Kustomize parser
    ansible.py        -- Ansible playbook parser
    cloudformation.py -- CloudFormation parser (deferred)
"""

from .signature import compute_agent_signature

__all__ = [
    "compute_agent_signature",
]
