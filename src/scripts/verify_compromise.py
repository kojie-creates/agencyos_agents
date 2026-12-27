"""
Compromise Verification Script
Per ADR-039: Incident Response Revocation
Help operators identify and collect evidence of credential compromise.
"""
import sys
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.db.client import get_db_client
from src.data.models.actor import Actor


async def collect_evidence(actor_id: str) -> dict:
    """
    Collect evidence of potential compromise for an actor.
    
    Args:
        actor_id: The actor ID to investigate
        
    Returns:
        Dictionary containing collected evidence
    """
    db = get_db_client()
    audit_table = await db.get_table_by_name("audit_events")
    
    # 1. Fetch actor details
    actor = await db.query(Actor).filter(Actor.id == actor_id).first()
    
    evidence = {
        "actor_info": None,
        "recent_auth_events": [],
        "token_activity": [],
        "suspicious_patterns": []
    }
    
    if not actor:
        return {"error": f"Actor {actor_id} not found"}
    
    # Populate actor info
    evidence["actor_info"] = {
        "id": actor.id,
        "name": getattr(actor, "name", None),
        "status": actor.status.value if hasattr(actor, "status") else None,
        "created_at": actor.created_at.isoformat() + "Z" if actor.created_at else None,
        "last_login": await get_last_login_time(db, actor_id)
    }
    
    # 2. Get recent authentication events
    evidence["recent_auth_events"] = await get_recent_auth_events(audit_table, actor_id)
    
    # 3. Analyze token activity
    evidence["token_activity"] = await analyze_token_activity(db, actor_id)
    
    # 4. Identify suspicious patterns
    evidence["suspicious_patterns"] = await identify_suspicious_patterns(evidence)
    
    return evidence


async def get_last_login_time(db, actor_id: str) -> Optional[str]:
    """Get the most recent login time for an actor."""
    from src.data.models.login_event import LoginEvent
    events = await db.query(LoginEvent).filter(LoginEvent.actor_id == actor_id).order_by(
        LoginEvent.event_type,  # Prefer LOGIN_START
        LoginEvent.created_at.desc()
    ).limit(10).all()
    
    for event in events:
        if "login" in event.event_type.lower():
            return event.created_at.isoformat() + "Z"
    
    return None


async def get_recent_auth_events(audit_table, actor_id: str, hours: int = 24) -> list:
    """Get authentication-related audit events for an actor."""
    from src.data.models.audit_event import AuditEventType
    
    # Query auth-related events within time window
    cutoff_time = datetime.utcnow() - timedelta(hours=hours)
    
    query = (audit_table
        .select("id, event_type, metadata, created_at")
        .eq("actor_id", actor_id)
        .is_in("event_type", [
            AuditEventType.LOGIN_START.value,
            AuditEventType.LOGIN_SUCCESS.value,
            AuditEventType.LOGIN_FAILURE.value,
            AuditEventType.TOKEN_GENERATED.value,
            AuditEventType.SESSION_CREATED.value
        ])
        .gte("created_at", cutoff_time.isoformat())
    )
    
    results = await query.all()
    
    return [
        {
            "id": r.id,
            "event_type": r.event_type,
            "metadata": r.metadata,
            "created_at": r.created_at.isoformat() + "Z"
        }
        for r in results
    ]


async def analyze_token_activity(db, actor_id: str) -> list:
    """Analyze token usage patterns for an actor."""
    from src.data.models.token import Token
    
    tokens = await db.query(Token).filter(Token.actor_id == actor_id).all()
    
    analysis = []
    now = datetime.utcnow()
    
    for token in tokens:
        entry = {
            "token_id": token.id,
            "status": token.status.value,
            "issued_at": token.issued_at.isoformat() + "Z" if token.issued_at else None,
            "expires_at": token.expires_at.isoformat() + "Z" if token.expires_at else None,
            "revocation_reason": getattr(token, "revocation_reason", None),
            "usage_anomalies": []
        }
        
        # Check for usage anomalies
        issued_ago = now - token.issued_at if token.issued_at else timedelta(days=365)
        
        # Token created very recently but being used (potential compromise indicator)
        if issued_ago < timedelta(hours=1):
            entry["usage_anomalies"].append({
                "type": "recent_creation",
                "description": f"Token issued less than 1 hour ago ({issued_ago})"
            })
        
        # Token not yet expired but past expected expiry window
        if token.expires_at:
            expiry_window = now - token.expires_at
            if timedelta(hours=48) < expiry_window < timedelta(days=7):
                entry["usage_anomalies"].append({
                    "type": "extended_usage",
                    "description": f"Token in use {expiry_window} past expected expiry (may indicate prolonged unauthorized access)"
                })
        
        analysis.append(entry)
    
    return analysis


async def identify_suspicious_patterns(evidence: dict) -> list:
    """Identify suspicious patterns in collected evidence."""
    patterns = []
    
    # Pattern 1: Multiple failed login attempts
    failed_logins = [e for e in evidence["recent_auth_events"] 
                     if e["event_type"].lower().replace("_", " ") == "login failure"]
    if len(failed_logins) >= 5:
        patterns.append({
            "type": "brute_force_attempt",
            "severity": "HIGH",
            "description": f"{len(failed_logins)} failed login attempts detected",
            "recommendation": "Block actor account and initiate investigation"
        })
    
    # Pattern 2: Geographic impossibility
    locations = set()
    for event in evidence["recent_auth_events"]:
        if event["metadata"] and "location" in event["metadata"]:
            locations.add(event["metadata"]["location"])
    
    unique_locations = len(locations)
    if unique_locations > 3:
        patterns.append({
            "type": "geographic_impossibility",
            "severity": "HIGH",
            "description": f"Logins from {unique_locations} different locations: {list(locations)}",
            "recommendation": "Actor may be compromised; consider immediate revocation"
        })
    
    # Pattern 3: Access to unauthorized resources
    if evidence["recent_auth_events"]:
        resources_accessed = []
        for event in evidence["recent_auth_events"]:
            if event["event_type"].lower().replace("_", " ").startswith(("data", "resource", "file")):
                resource_key = list(event.get("metadata", {}).keys())[0]
                resources_accessed.append(f"{resource_key}: {event['metadata'].get(resource_key, 'unknown')}")
        
        if len(resources_accessed) > 5:
            patterns.append({
                "type": "excessive_data_access",
                "severity": "MEDIUM",
                "description": f"Accessed {len(resources_accessed)} different resources: {', '.join(resources_accessed[:5])}...",
                "recommendation": "Review access scope against actor's assigned permissions"
            })
    
    return patterns


async def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Verify actor compromise and collect evidence")
    parser.add_argument("--actor-id", "-a", required=True, help="Actor ID to investigate")
    parser.add_argument("--hours", "-h", type=int, default=24, help="Time window for evidence (default: 24)")
    parser.add_argument("--output", "-o", help="Output file path (JSON)")
    
    args = parser.parse_args()
    
    # Collect evidence
    evidence = await collect_evidence(args.actor_id)
    
    if "error" in evidence:
        print(json.dumps({"error": evidence["error"]}, indent=2))
        sys.exit(1)
    
    # Add summary analysis
    analysis = evidence.get("suspicious_patterns", [])
    high_severity = sum(1 for p in analysis if p.get("severity") == "HIGH")
    medium_severity = sum(1 for p in analysis if p.get("severity") == "MEDIUM")
    
    overall_risk = "CRITICAL" if high_severity > 2 else ("HIGH" if high_severity >= 1 or medium_severity >= 2 else "LOW")
    
    evidence["analysis_summary"] = {
        "total_evidence_items": len(evidence["recent_auth_events"]) + len(evidence["token_activity"]),
        "suspicious_patterns_found": len(analysis),
        "high_severity_patterns": high_severity,
        "medium_severity_patterns": medium_severity,
        "overall_risk_assessment": overall_risk,
        "recommended_action": (
            "IMMEDIATE_REVOCATION" if overall_risk in ("CRITICAL", "HIGH") else
            "INVESTIGATE_BEFORE_REVOCATION" if overall_risk == "MEDIUM" else
            "NO_IMMEDIATE_ACTION_REQUIRED"
        )
    }
    
    # Output results
    output = {
        "actor_id": args.actor_id,
        "investigated_at": datetime.utcnow().isoformat() + "Z",
        **evidence
    }
    
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        with open(args.output, 'w') as f:
            json.dump(output, f, indent=2)
        print(f"Evidence saved to {args.output}")
    else:
        print(json.dumps(output, indent=2))


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
