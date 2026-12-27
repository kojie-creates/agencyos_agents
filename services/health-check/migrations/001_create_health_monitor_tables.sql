-- Health Monitoring Tables for Supabase
-- Migration: 001_create_health_monitor_tables.sql
-- Description: Creates tables for service health monitoring, uptime tracking, and metrics

-- Drop existing tables if they exist (for migration safety)
DROP TABLE IF EXISTS health_check_logs;
DROP TABLE IF EXISTS health_check_summary;
DROP TABLE IF EXISTS service_metrics;
DROP TABLE IF EXISTS uptime_events;
DROP TABLE IF EXISTS health_check_config;

-- Configuration table for health check settings
CREATE TABLE health_check_config (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) UNIQUE NOT NULL,
    health_endpoint VARCHAR(255) DEFAULT '/health',
    check_interval_seconds INTEGER DEFAULT 30,
    timeout_seconds INTEGER DEFAULT 10,
    healthy_threshold INTEGER DEFAULT 2,
    unhealthy_threshold INTEGER DEFAULT 2,
    expected_status_code INTEGER DEFAULT 200,
    method VARCHAR(10) DEFAULT 'GET',
    headers TEXT DEFAULT '{}',
    body TEXT DEFAULT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    notes TEXT
);

-- Service metrics: port, process ID, memory usage, CPU usage
CREATE TABLE service_metrics (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    port INTEGER,
    pid INTEGER,
    memory_bytes BIGINT,
    memory_percent NUMERIC(5,2),
    cpu_percent NUMERIC(5,2),
    hostname VARCHAR(255),
    container_name VARCHAR(255),
    collected_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    source VARCHAR(50) DEFAULT 'auto',
    notes TEXT,
    UNIQUE(service_name, collected_at)
);

-- Uptime/downtime events tracking
CREATE TABLE uptime_events (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    event_type VARCHAR(20) NOT NULL CHECK (event_type IN ('UP', 'DOWN', 'UNKNOWN')),
    detected_at TIMESTAMP WITH TIME ZONE NOT NULL,
    previous_event_type VARCHAR(20),
    previous_event_at TIMESTAMP WITH TIME ZONE,
    downtime_start_at TIMESTAMP WITH TIME ZONE,
    uptime_start_at TIMESTAMP WITH TIME ZONE,
    notes TEXT,
    PRIMARY KEY (service_name, detected_at)
);

-- Health check logs (detailed results of each health check)
CREATE TABLE health_check_logs (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    check_time TIMESTAMP WITH TIME ZONE NOT NULL,
    status VARCHAR(20) NOT NULL CHECK (status IN ('healthy', 'unhealthy', 'timeout', 'error')),
    status_code INTEGER,
    response_time_ms NUMERIC(10,2),
    response_size_bytes INTEGER,
    response_headers JSONB,
    response_body TEXT,
    error_message TEXT,
    expected_status_code INTEGER DEFAULT 200,
    method VARCHAR(10) DEFAULT 'GET',
    endpoint VARCHAR(255) DEFAULT '/health',
    container_name VARCHAR(255),
    hostname VARCHAR(255),
    check_config_id INTEGER REFERENCES health_check_config(id),
    PRIMARY KEY (id)
);

-- Health check summary (aggregated data for reporting)
CREATE TABLE health_check_summary (
    id SERIAL PRIMARY KEY,
    service_name VARCHAR(255) NOT NULL,
    summary_period_start TIMESTAMP WITH TIME ZONE NOT NULL,
    summary_period_end TIMESTAMP WITH TIME ZONE NOT NULL,
    total_checks INTEGER DEFAULT 0,
    healthy_checks INTEGER DEFAULT 0,
    unhealthy_checks INTEGER DEFAULT 0,
    timeout_checks INTEGER DEFAULT 0,
    error_checks INTEGER DEFAULT 0,
    avg_response_time_ms NUMERIC(10,2),
    min_response_time_ms NUMERIC(10,2),
    max_response_time_ms NUMERIC(10,2),
    availability_percent NUMERIC(6,2),
    last_healthy_at TIMESTAMP WITH TIME ZONE,
    last_unhealthy_at TIMESTAMP WITH TIME ZONE,
    current_status VARCHAR(20),
    uptime_minutes NUMERIC(10,2),
    downtime_minutes NUMERIC(10,2),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(service_name, summary_period_start, summary_period_end),
    PRIMARY KEY (id)
);

-- Create indexes for better query performance
CREATE INDEX idx_health_check_logs_service_name ON health_check_logs(service_name);
CREATE INDEX idx_health_check_logs_check_time ON health_check_logs(check_time);
CREATE INDEX idx_health_check_logs_status ON health_check_logs(status);
CREATE INDEX idx_health_check_logs_container_name ON health_check_logs(container_name);
CREATE INDEX idx_health_check_summary_service_name ON health_check_summary(service_name);
CREATE INDEX idx_health_check_summary_period ON health_check_summary(summary_period_start, summary_period_end);
CREATE INDEX idx_uptime_events_service_name ON uptime_events(service_name);
CREATE INDEX idx_uptime_events_detected_at ON uptime_events(detected_at);
CREATE INDEX idx_service_metrics_service_name ON service_metrics(service_name);
CREATE INDEX idx_service_metrics_collected_at ON service_metrics(collected_at);

-- Grant public read access to all tables (adjust as needed)
GRANT SELECT ON ALL TABLES IN SCHEMA public TO authenticated;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO authenticated;

-- Create a view for current health status of all services
CREATE OR REPLACE VIEW v_service_health_status AS
SELECT 
    service_name,
    CASE 
        WHEN healthy_checks > unhealthy_checks THEN 'healthy'
        WHEN unhealthy_checks >= healthy_checks THEN 'unhealthy'
        ELSE 'unknown'
    END AS current_status,
    CASE 
        WHEN healthy_checks > unhealthy_checks THEN TRUE
        WHEN unhealthy_checks >= healthy_checks THEN FALSE
        ELSE NULL
    END AS is_healthy,
    CASE 
        WHEN healthy_checks > unhealthy_checks THEN 
            EXTRACT(EPOCH FROM (NOW() - COALESCE(last_healthy_at, NOW() - (unhealthy_checks::numeric - healthy_checks::numeric) * (SELECT avg(check_interval_seconds) FROM health_check_config WHERE is_active = TRUE))) / 60)
        ELSE NULL
    END AS estimated_uptime_minutes,
    total_checks,
    healthy_checks,
    unhealthy_checks,
    availability_percent
FROM health_check_summary
WHERE summary_period_end = NOW() - INTERVAL '1 hour';

-- Create a view for recent health check events
CREATE OR REPLACE VIEW v_health_check_events AS
SELECT 
    hcl.service_name,
    hcl.check_time,
    hcl.status,
    hcl.response_time_ms,
    hcl.status_code,
    u.service_name AS uptime_service,
    u.event_type,
    u.detected_at AS uptime_detected_at,
    u.previous_event_type,
    u.downtime_start_at,
    u.uptime_start_at
FROM health_check_logs hcl
LEFT JOIN uptime_events u ON hcl.service_name = u.service_name 
    AND hcl.check_time BETWEEN u.detected_at AND COALESCE(
        (SELECT detected_at FROM uptime_events u2 
         WHERE u2.service_name = u.service_name 
         AND u2.event_type = 'UP' 
         AND u2.detected_at > u.detected_at 
         ORDER BY u2.detected_at LIMIT 1), 
        NOW()
    )
ORDER BY hcl.check_time DESC
LIMIT 100;
