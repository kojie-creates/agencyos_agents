"""Read-only schema check for the live Supabase project.

Run inside a container so the key never leaves the environment:
  Get-Content check_supabase_tables.py | docker compose exec -T compliance_validation python -

Uses the PostgREST root (OpenAPI) listing. It prints table names, column names and
RPC function names only. It never prints the key and never writes anything.
"""
import json
import os
import urllib.request as u

url = os.environ["SUPABASE_URL"].rstrip("/")
key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
req = u.Request(url + "/rest/v1/", headers={"apikey": key, "Authorization": "Bearer " + key})
spec = json.load(u.urlopen(req, timeout=20))
defs = spec.get("definitions", {})
rpcs = sorted(p[len("/rpc/"):] for p in spec.get("paths", {}) if p.startswith("/rpc/"))

# What the CODE queries (name -> columns) vs what the migrations define.
WANT = {
    "csmm_rules": ["rule_id", "description", "category", "is_active"],
    "governance_event_items": ["id", "item_id", "event_id"],
    "governance_rules_violations": ["rule_id", "message_uuid", "field_name", "actual_value", "reason"],
    "csmm_rules_rule_violations": ["violation_id", "transaction_context_id", "source_actor_id",
                                   "target_table", "violating_field", "violation_severity",
                                   "rule_identifier", "violation_description", "payload_snapshot"],
    "canonical_state_machine": ["entity_type", "entity_id", "current_state", "last_updated",
                                "triggering_correlation_id", "triggering_source_uuid"],
    "interaction_log": ["correlation_id", "message_id", "from_service", "service_actor"],
    "csmm_interactions": ["interaction_id", "correlation_id", "source_actor_id", "from_service",
                          "envelope_version", "message_content", "raw_payload"],
    "evidence_store": ["receipt_uuid", "state_transition_id", "source_message_id", "content_hash"],
    "system_actors": ["actor_id", "actor_type", "is_active"],
}

print("project host:", url.split("//")[-1])
for table, cols in WANT.items():
    if table not in defs:
        print(f"[MISSING] {table}")
        continue
    have = set(defs[table].get("properties", {}))
    ok = [c for c in cols if c in have]
    bad = [c for c in cols if c not in have]
    print(f"[exists ] {table}: ok={ok} missing={bad}")
print("other tables:", sorted(set(defs) - set(WANT)))
print("rpc functions:", rpcs)
