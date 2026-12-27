-- ============================================================================
-- Create health check metrics tables in agencyos_auth database
-- ============================================================================

CREATE TABLE IF NOT EXISTS health_check_logs (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    status VARCHAR(50) NOT NULL,
    status_code INTEGER,
    response_time_ms DECIMAL(10, 3),
    error_message TEXT,
    checked_at TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS health_check_summary (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    consecutive_status INT DEFAULT 0,
    last_healthy_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(service_name)
);

CREATE TABLE IF NOT EXISTS service_metrics (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    cpu_percent DECIMAL(5, 2),
    memory_percent DECIMAL(5, 2),
    collected_at TIMESTAMPTZ DEFAULT NOW(),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Indexes for query performance
CREATE INDEX IF NOT EXISTS idx_health_check_logs_service ON health_check_logs(service_name, checked_at DESC);
CREATE INDEX IF NOT EXISTS idx_health_check_summary_service ON health_check_summary(service_name);
CREATE INDEX IF NOT EXISTS idx_service_metrics_service ON service_metrics(service_name, collected_at DESC);
