# Next Session Projects - ADR Implementation Queue

## Priority 1: Intake Gate Integration to Topology (ADR-019) - 30 minutes

### Goal
Wire existing intake_gateway.py service to centralized routing topology

### Steps
1. Add intake gate queue binding to setup_rabbitmq.py topology script
2. Verify ADR-017 scoped credentials configured in .env file
3. Test external API to RabbitMQ ingestion flow

### Files to Modify
- src/setup_rabbitmq.py - Add "intake_events" queue binding
- src/services/intake_gateway/IntakeGatewayService.py - Verify exchange name

---

## Priority 2: EvidenceStore Implementation (ADR-004) - 2-3 hours

### Goal
Implement evidence store service with proof chain hashing for regulatory compliance

### Steps
1. Create evidence_store.py service interface (store_evidence function)
2. Implement hash chain generation using SHA-256 of inputs and attachments
3. Add compliance proof storage to Supabase EvidenceLedger table
4. Wire evidence store to runner_service state transitions

### Files to Create
- src/services/evidence_store/evidence_store.py
- src/services/evidence_store/entry_point.py

---

## Priority 3: Trace Consumer Service Implementation (ADR-018) - 1-2 hours

### Goal
Deploy trace consumer service for audit trail ingestion from RabbitMQ

### Steps
1. Create trace_consumer_service.py consuming from agents_traces queue
2. Implement TraceEvent schema validation per ADR-007
3. Wire to Supabase traces table with user_id enforcement (Option D)
4. Add to docker-compose.yml as separate service if not already deployed

### Files to Create/Modify
- src/services/trace_consumer_service/trace_consumer.py
- src/services/trace_consumer_service/entry_point.py

---

## Combined Effort: Approximately 5-6 Hours

Expected Outcome: Full compliance and audit trail operationalization.
