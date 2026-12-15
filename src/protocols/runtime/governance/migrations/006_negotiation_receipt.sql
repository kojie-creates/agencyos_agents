-- WQ-UNI-3383 Negotiation Protocol — receipt table
-- Design §5.1, §5.2 invariants

DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'negotiation_outcome') THEN
        CREATE TYPE negotiation_outcome AS ENUM (
            'agreed',
            'impasse',
            'timed_out',
            'escalated',
            'withdrawn'
        );
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS negotiation_receipt (
    receipt_id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    negotiation_id          UUID NOT NULL,
    tenant_id               UUID NOT NULL,
    initiator_layer         TEXT NOT NULL CHECK (initiator_layer IN ('Local', 'LAN', 'Enterprise', 'Discovery')),
    initiator_jurisdiction  TEXT NOT NULL,
    responder_layer         TEXT NOT NULL CHECK (responder_layer IN ('Local', 'LAN', 'Enterprise', 'Discovery')),
    responder_jurisdiction  TEXT NOT NULL,
    action_class            TEXT NOT NULL,
    action_id               TEXT NOT NULL,
    outcome                 negotiation_outcome NOT NULL,
    impasse_reason          TEXT CHECK (
        impasse_reason IS NULL
        OR impasse_reason IN (
            'authority_gap',
            'consent_irreconcilable',
            'evidence_insufficient',
            'jurisdiction_exclusive',
            'timeout',
            'policy_cycle',
            'withdrawn',
            'max_rounds'
        )
    ),
    terms_proposed          JSONB NOT NULL,
    terms_agreed            JSONB,
    round_count             INT NOT NULL DEFAULT 0,
    message_count           INT NOT NULL DEFAULT 0,
    duration_ms             INT NOT NULL DEFAULT 0,
    escalation_session_id   UUID,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    recorded_at             TIMESTAMPTZ NOT NULL DEFAULT now(),

    -- Invariants (§5.2)
    CONSTRAINT chk_terms_agreed_iff_agreed CHECK (
        (outcome = 'agreed' AND terms_agreed IS NOT NULL)
        OR (outcome <> 'agreed' AND terms_agreed IS NULL)
    ),
    CONSTRAINT chk_impasse_reason_iff_impasse CHECK (
        (outcome = 'impasse' AND impasse_reason IS NOT NULL)
        OR (outcome <> 'impasse' AND impasse_reason IS NULL)
    ),
    CONSTRAINT chk_duration_nonnegative CHECK (duration_ms >= 0),
    CONSTRAINT chk_round_count_positive CHECK (round_count >= 0),
    CONSTRAINT chk_message_count_positive CHECK (message_count >= 0)
);

-- Indexes for query surface (§5.3)
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_tenant
    ON negotiation_receipt (tenant_id);
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_initiator
    ON negotiation_receipt (initiator_layer, initiator_jurisdiction);
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_responder
    ON negotiation_receipt (responder_layer, responder_jurisdiction);
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_outcome
    ON negotiation_receipt (outcome);
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_action_class
    ON negotiation_receipt (action_class);
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_created_at
    ON negotiation_receipt (created_at);
CREATE INDEX IF NOT EXISTS idx_negotiation_receipt_escalation
    ON negotiation_receipt (escalation_session_id)
    WHERE escalation_session_id IS NOT NULL;
