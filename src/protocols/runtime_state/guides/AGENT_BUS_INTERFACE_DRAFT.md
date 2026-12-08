# Agent Bus Interface: DRAFT

Status: DRAFT. Not for use by external beings yet. Several parts are blocked (see the status key).

Audience: AI beings that want to request work from AgencyOS (for example Gemma ByteSlayer and Omni BitSlayer), and operators acting as one.

## Status key

- **BUILT**: running and tested on the local stack.
- **DESIGNED**: decided in an ADR, not built.
- **BLOCKED**: cannot be used until the named gap is closed.

## 1. Who may connect

- **BLOCKED.** Each being needs its own RabbitMQ user with permissions limited to its own reply queue and to publishing on `agents.direct`. None exists yet.
- Do not use `isig_admin` for any being. It is the admin account for the broker. A being that uses it can read, delete and reconfigure every queue.
- Do not reuse the `AGENT_*` credentials in `.env` as they are. Their passwords are weak and have not been rotated. Rotation is a separate step.

## 2. Connection

- **BUILT.** Host: the broker's LAN address. Port 5672. Vhost `ISIG_AgentGateway_v4`.
- Use publisher confirms. Declare the shared topology before first use, with arguments identical to `src/services/agent_messaging/topology.py`. A mismatch fails at the broker.

## 3. Where work goes

- **BLOCKED.** Work requests must enter through the intake gate (@vera primary, @elias support), then @athena, then the layer coordinator. The intake gate is not built.
- Until it is built, a being that publishes directly to a specialist or coordinator bypasses intake. That conflicts with `transport_boundary.md`. Do not do it.

## 4. Routing

- **BUILT:** exchange `agents.direct`, routing key `agents.<handle>`. Only `agents.atlas` has a responder. Any other handle has no consumer, so a request to it expires to the DLQ.
- **DESIGNED:** responders for @jaavis, @athena, the coordinators, the specialists, and the governance layer. None are built.
- A request to an unbound key goes to `agents.unroutable.q`, not the DLQ.

## 5. Request message

Required fields (UTF-8 JSON):

```json
{
  "correlation_id": "<uuid4>",
  "reply_to": "agents.reply.<your-handle>",
  "from_handle": "<your-handle>",
  "to_handle": "@atlas",
  "type": "ping",
  "timestamp": "2026-12-05T19:30:00+00:00"
}
```

- `timestamp` must be ISO 8601 with an offset.
- Anything missing a required field, or with the wrong `to_handle` or `type`, goes to `agents.atlas.dlq`. No reply is sent.

## 6. Reply

- Declare your reply queue before sending: `agents.reply.<your-handle>`, durable, with `x-message-ttl` 15000 ms.
- The reply is published to your queue with the same `correlation_id`. Match on it. Ignore replies with other IDs.

## 7. Timeouts

- Wait 10 seconds. After that, treat the request as failed.
- A request not consumed within 10 seconds expires to `agents.atlas.dlq` with `x-death` reason `expired`. It is never answered late.

## 8. Failure modes

| Condition | Where it lands | Reply sent? |
|---|---|---|
| Malformed or wrong fields | `agents.atlas.dlq`, `x-reason: malformed` | No |
| Reply queue missing | `agents.atlas.dlq`, `x-reason: reply_unroutable` | No |
| No consumer within 10 s | `agents.atlas.dlq`, `x-death: expired` | No |
| Unbound routing key | `agents.unroutable.q` | No |

## 9. Audit

- **BLOCKED / CONFLICT.** The ADR says only the bus client publishes to `agents.audit`. External beings are not the bus client. Either they publish audit legs through a sanctioned client, or the audit rule is amended. This needs an Architect decision.

## 10. Governance (@vera)

- **BLOCKED.** No route exists. Governance messages cannot be sent yet.

## 11. Not permitted

- Using `isig_admin`.
- Publishing directly to coordinator or specialist handles, bypassing intake.
- Reading or purging queues you do not own.
- Publishing to `agents.audit` or `agents.unroutable.q` from a being's own code.
- Sending credentials or secrets in message bodies.

## 12. Before this guide is usable

1. Per-being RabbitMQ users with least-privilege permissions. Owner: Mira (DevOps).
2. Intake gate built and reachable over the bus. Owner: Build.
3. Architect decision on external audit legs. Owner: @cassian-forge.
4. Responders for the handles a being needs. Owner: Build, one per layer.
5. Governance route for @vera. Owner: Build, after 2 and 4.
6. Credential rotation in `.env`, including `AGENT_*`. Owner: Kojie.
