"""
Emergency Revocation Audit Monitor
Per ADR-039: Incident Response Revocation
Monitor and track all emergency token revocation events.
"""
import os
import sys
from datetime import datetime, timedelta
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))



async def get_emergency_revocations(since: Optional[datetime] = None) -> list:
    """
    Get all emergency revocation events from Supabase.
    
    Args:
        since: Filter events after this datetime (default: 24 hours ago)
        
    Returns:
        List of emergency revocation audit events
    """
    supabase = None
    try:
        from dotenv import load_dotenv
        load_dotenv()
        
        from supabase import Client
        supabase = Client(
            url=os.getenv("SUPABASE_URL"),
            anon=os.getenv("SUPABASE_ANON_KEY")
        )
        
        audit_table = supabase.table("audit_events")
        
        # Build query
        if since:
            events = (audit_table
                .select("*")
                .eq("event_type", "EMERGENCY_REVOKED")
                .gte("created_at", since.isoformat() + "Z")
            )
        else:
            events = (audit_table
                .select("*")
                .eq("event_type", "EMERGENCY_REVOKED")
                .order("created_at", desc=True)
            )
        
        result = await events.execute()
        
        return [dict(record) for record in result.data]
    
    finally:
        if supabase:
            await supabase.close()


async def get_emergency_revocations_since_hours(hours: int) -> list:
    """Get emergency revocations from the last N hours."""
    since = datetime.utcnow() - timedelta(hours=hours)
    return await get_emergency_revocations(since=since)


async def summarize_emergency_revocations(hours: int = 24) -> dict:
    """
    Generate a summary report of emergency revocations.
    
    Args:
        hours: Time window in hours
        
    Returns:
        Summary dictionary with statistics
    """
    events = await get_emergency_revocations_since_hours(hours)
    
    if not events:
        return {
            "time_window": f"Last {hours} hours",
            "total_events": 0,
            "affected_actors": [],
            "tokens_revoked": 0,
            "by_actor": {},
            "severity_breakdown": {}
        }
    
    # Count by actor
    by_actor = {}
    for event in events:
        actor_id = event.get("actor_id") or event.get("metadata", {}).get("actor_id")
        if actor_id:
            if actor_id not in by_actor:
                by_actor[actor_id] = {
                    "event_count": 0,
                    "token_ids": []
                }
            by_actor[actor_id]["event_count"] += 1
            by_actor[actor_id]["token_ids"].append(event.get("token_id"))
    
    # Count tokens per actor
    for actor_id in by_actor:
        by_actor[actor_id]["total_tokens_revoked"] = len(set(by_actor[actor_id]["token_ids"]))
    
    # Severity breakdown
    severity_breakdown = {}
    for event in events:
        severity = event.get("severity", "MEDIUM")
        if severity not in severity_breakdown:
            severity_breakdown[severity] = {
                "count": 0,
                "actors": [],
                "token_ids": []
            }
        severity_breakdown[severity]["count"] += 1
        severity_breakdown[severity]["actors"].append(event.get("actor_id") or event.get("metadata", {}).get("actor_id"))
        severity_breakdown[severity]["token_ids"].append(event.get("token_id"))
    
    return {
        "time_window": f"Last {hours} hours (from {datetime.utcnow() - timedelta(hours=hours)}) to {datetime.utcnow().isoformat()}Z",
        "total_events": len(events),
        "affected_actors": list(set(e.get("actor_id") or e.get("metadata", {}).get("actor_id") for e in events)),
        "tokens_revoked": sum(len(e.get("token_ids", [])) for e in events),
        "by_actor": by_actor,
        "severity_breakdown": severity_breakdown,
        "events": events[-10:]  # Last 10 events
    }


async def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description="Monitor emergency token revocations")
    parser.add_argument("--hours", "-h", type=int, default=24, help="Time window (default: 24 hours)")
    parser.add_argument("--actor-id", "-a", help="Filter by specific actor ID")
    parser.add_argument("--output", "-o", help="Output file path (JSON)")
    
    args = parser.parse_args()
    
    events = await get_emergency_revocations_since_hours(args.hours)
    
    if args.actor_id:
        events = [e for e in events if e.get("actor_id") == args.actor_id]
        events = [e for e in events if (not e.get("metadata", {}).get("operator_id")) or 
                 e["metadata"]["operator_id"] == args.actor_id]
    
    if not events:
        print(f"No emergency revocations found in the last {args.hours} hours")
        return
    
    summary = await summarize_emergency_revocations(args.hours)
    
    # Print summary
    print("\n" + "=" * 70)
    print("EMERGENCY REVOCATION AUDIT REPORT")
    print("=" * 70)
    print(f"\nTime Window: {summary['time_window']}")
    print(f"Total Events:     {summary['total_events']}")
    print(f"Affected Actors:  {len(summary['affected_actors'])}")
    print(f"Tokens Revoked:   {summary['tokens_revoked']}")
    
    print("\n--- Severity Breakdown ---")
    for severity in ["CRITICAL", "HIGH", "MEDIUM"]:
        if severity in summary["severity_breakdown"]:
            data = summary["severity_breakdown"][severity]
            print(f"  {severity}:     {data['count']} events, {len(set(data['actors']))} affected actors")
    
    print("\n--- Top Offenders ---")
    sorted_actors = sorted(summary["by_actor"].items(), 
                          key=lambda x: x[1]["event_count"], 
                          reverse=True)
    for actor_id, data in sorted_actors[:5]:
        tokens_revoked = len(set(data["token_ids"]))
        print(f"  {actor_id}:     {data['event_count']} events, {tokens_revoked} tokens")
    
    if args.output:
        output = {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "time_window": summary["time_window"],
            **summary
        }
        
        with open(args.output, 'w') as f:
            json.dump(output, f, indent=2)
        print(f"\nDetailed report saved to {args.output}")
    
    if args.actor_id and not events:
        print(f"\n{'='*70}")
        print(f"No emergency revocations for actor {args.actor_id} in the selected time window")
        print('='*70)


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
