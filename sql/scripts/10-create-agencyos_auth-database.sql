-- ============================================================================
-- Create agencyos_auth database for health check metrics
-- ============================================================================

DROP DATABASE IF EXISTS agencyos_auth;
CREATE DATABASE agencyos_auth;

-- Create agencyos role for health monitor service
CREATE ROLE agencyos WITH LOGIN PASSWORD 'LovingParent2026!' NOSUPERUSER;
GRANT CONNECT ON DATABASE agencyos_auth TO agencyos;
