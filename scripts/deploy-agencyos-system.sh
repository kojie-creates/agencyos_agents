#!/usr/bin/env bash
# ============================================================================
# deploy-agencyos-system.sh - AgencyOS deployment, v4.3
# Usage: ./deploy-agencyos-system.sh [RABBITMQ_CONTAINER]
#
# Required in ENV_FILE (default ./.env). Names only, never values:
#   RABBITMQ_DEFAULT_USER  RABBITMQ_DEFAULT_PASS
#   RABBITMQ_USER          RABBITMQ_PASSWORD
#   RABBITMQ_VHOST
#   AGENT_N_USERNAME + AGENT_<slug>_PASSWORD (N pairs, matched by file order)
# Optional overrides (env): VHOST, COMPOSE_FILE, ENV_FILE, RABBITMQ_MGMT_URL,
#   UI_URL, PERM_CONFIGURE, PERM_WRITE, PERM_READ, EXCHANGE_TYPE, BINDING_KEY
# ============================================================================

set -euo pipefail

SCRIPT_VERSION="4.3"
RABBITMQ_CONTAINER="${1:-agent_runner_rabbitmq}"
VHOST="${VHOST:-agencyos}"
COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
ENV_FILE="${ENV_FILE:-.env}"
MGMT_URL="${RABBITMQ_MGMT_URL:-http://localhost:15672}"
UI_URL="${UI_URL:-http://localhost:8090}"
UI_SERVICE="agencyos-ui"

# Permissions per user: configure, write, read (regexes). Defaults match the
# old script (full access). Tighten these once queue/exchange names are final.
PERM_CONFIGURE="${PERM_CONFIGURE:-.*}"
PERM_WRITE="${PERM_WRITE:-.*}"
PERM_READ="${PERM_READ:-.*}"

# Topology
EXCHANGE="agencyos.events"
EXCHANGE_TYPE="${EXCHANGE_TYPE:-topic}"
QUEUE="audit_queue"
BINDING_KEY="${BINDING_KEY:-agencyos.events.*}"

# Password variable names read from .env (indirect expansion via ${!VAR}).
ADMIN_PASS_VAR="RABBITMQ_DEFAULT_PASS"
CLIENT_PASS_VAR="RABBITMQ_PASSWORD"

CORE_SERVICES=(message_bus_client trace_consumer authorization_engine
               runner_service intake_gateway knowledge_linker state_service_rpc)
# authorization_engine is a one-shot initializer (exits 0 after setup);
# it must not be in the --wait set or `compose up --wait` reports failure.
LONG_RUNNING_SERVICES=(message_bus_client trace_consumer
                       runner_service intake_gateway knowledge_linker state_service_rpc)

# ----------------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------------
log()  { printf '%s\n' "$*"; }
die()  { printf '[ERROR] %s\n' "$*" >&2; exit 1; }

rmqctl() { docker exec "$RABBITMQ_CONTAINER" rabbitmqctl "$@"; }
dc()     { docker compose -f "$COMPOSE_FILE" "$@"; }

# Exact-line membership test against captured output (avoids grep -q + pipefail).
has_line() { grep -qxF -- "$1" <<<"$2"; }

user_exists() {
    local out
    out=$(rmqctl list_users --silent)
    awk -F'\t' -v u="$1" '$1==u{f=1} END{exit !f}' <<<"$out"
}

# Management API call. Credentials go via curl --config on stdin, not argv.
mgmt() {
    local method="$1" path="$2" body="${3:-}" pw
    pw=${!ADMIN_PASS_VAR}
    pw=${pw//\\/\\\\}
    pw=${pw//\"/\\\"}
    local args=(-sS --fail -X "$method" -H 'content-type: application/json'
                --config - "${MGMT_URL}${path}")
    if [[ -n "$body" ]]; then args+=(-d "$body"); fi
    printf 'user = "%s:%s"\n' "$ADMIN_USER" "$pw" | curl "${args[@]}"
}

# ----------------------------------------------------------------------------
# Pre-flight
# ----------------------------------------------------------------------------
preflight() {
    log "[PRE] Checking tools, env file, and containers"
    command -v docker >/dev/null || die "docker not found"
    command -v curl   >/dev/null || die "curl not found"
    [[ -f "$COMPOSE_FILE" ]] || die "compose file not found: $COMPOSE_FILE"
    [[ -f "$ENV_FILE" ]]     || die "env file not found: $ENV_FILE"

    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a

    # Set users from .env after sourcing
    ADMIN_USER="${RABBITMQ_DEFAULT_USER}"
    CLIENT_USER="${RABBITMQ_USER}"

    local missing=()
    [[ -n "${!ADMIN_PASS_VAR:-}" ]] || missing+=("$ADMIN_PASS_VAR")
    [[ -n "${!CLIENT_PASS_VAR:-}" ]] || missing+=("$CLIENT_PASS_VAR")
    if (( ${#missing[@]} )); then
        die "missing in $ENV_FILE: ${missing[*]}"
    fi

    local running
    running=$(docker inspect -f '{{.State.Running}}' "$RABBITMQ_CONTAINER" 2>/dev/null || true)
    [[ "$running" == "true" ]] || die "container not running: $RABBITMQ_CONTAINER"
    log "[OK] Pre-flight passed"
}

wait_for_rabbitmq() {
    log "[WAIT] RabbitMQ readiness"
    local i
    for i in $(seq 1 30); do
        if docker exec "$RABBITMQ_CONTAINER" rabbitmq-diagnostics -q check_running >/dev/null 2>&1; then
            log "[OK] RabbitMQ is running"
            return 0
        fi
        sleep 2
    done
    die "RabbitMQ not ready after 60s"
}

# ----------------------------------------------------------------------------
# Step 1: vhost
# ----------------------------------------------------------------------------
step1() {
    log ""; log "[STEP 1/6] Vhost: $VHOST"
    local vhosts
    vhosts=$(rmqctl list_vhosts --silent)
    if has_line "$VHOST" "$vhosts"; then
        log "[OK] Vhost already exists"
    else
        rmqctl add_vhost "$VHOST" >/dev/null
        log "[OK] Vhost created"
    fi
}

# ----------------------------------------------------------------------------
# Step 2: users, passwords, permissions (idempotent; passwords from env)
# ----------------------------------------------------------------------------
ensure_user() {
    local user="$1" pass_var="$2" action
    if user_exists "$user"; then action=change_password; else action=add_user; fi
    # Password goes over stdin so it never appears in host or docker-exec argv.
    printf '%s' "${!pass_var}" | docker exec -i "$RABBITMQ_CONTAINER" \
        sh -c 'rabbitmqctl "$1" "$2" "$(cat)"' _ "$action" "$user" >/dev/null
    rmqctl set_permissions -p "$VHOST" "$user" \
        "$PERM_CONFIGURE" "$PERM_WRITE" "$PERM_READ" >/dev/null
    log "[OK] $user: $action + permissions"
}

step2() {
    log ""; log "[STEP 2/6] Users and permissions"
    ensure_user "$ADMIN_USER" "$ADMIN_PASS_VAR"
    ensure_user "$CLIENT_USER" "$CLIENT_PASS_VAR"
    rmqctl set_user_tags "$ADMIN_USER" administrator >/dev/null
    log "[OK] $ADMIN_USER tagged administrator"

    # Agent users: AGENT_N_USERNAME paired by file order with AGENT_<slug>_PASSWORD.
    # Fail-closed if the two lists are not the same length.
    local -a agent_user_vars=() agent_pass_vars=()
    local v
    while IFS= read -r v; do agent_user_vars+=("$v"); done < \
        <(grep -E '^AGENT_[0-9]+_USERNAME=' "$ENV_FILE" | cut -d= -f1)
    while IFS= read -r v; do agent_pass_vars+=("$v"); done < \
        <(grep -E '^AGENT_[A-Za-z0-9_]+_PASSWORD=' "$ENV_FILE" | cut -d= -f1)
    if (( ${#agent_user_vars[@]} != ${#agent_pass_vars[@]} )); then
        die "AGENT_*_USERNAME / AGENT_*_PASSWORD count mismatch in $ENV_FILE"
    fi
    local i
    for (( i=0; i < ${#agent_user_vars[@]}; i++ )); do
        ensure_user "${!agent_user_vars[$i]}" "${agent_pass_vars[$i]}"
    done
    log "[OK] Agent users: ${#agent_user_vars[@]}"
}

# ----------------------------------------------------------------------------
# Step 3: topology via management API
# ----------------------------------------------------------------------------
step3() {
    log ""; log "[STEP 3/6] Topology"
    mgmt PUT "/api/exchanges/${VHOST}/${EXCHANGE}" \
        "{\"type\":\"${EXCHANGE_TYPE}\",\"durable\":true}" >/dev/null
    mgmt PUT "/api/queues/${VHOST}/${QUEUE}" '{"durable":true}' >/dev/null
    mgmt POST "/api/bindings/${VHOST}/e/${EXCHANGE}/q/${QUEUE}" \
        "{\"routing_key\":\"${BINDING_KEY}\"}" >/dev/null
    log "[OK] Exchange, queue, binding applied"
}

# ----------------------------------------------------------------------------
# Step 4: verify (fails the script on any miss)
# ----------------------------------------------------------------------------
step4() {
    log ""; log "[STEP 4/6] Verify"
    local fail=0 u perms bindings

    for u in "$ADMIN_USER" "$CLIENT_USER"; do
        if ! user_exists "$u"; then
            log "[FAIL] user missing: $u"; fail=1; continue
        fi
        perms=$(rmqctl list_user_permissions "$u" --silent)
        if awk -F'\t' -v v="$VHOST" '$1==v{f=1} END{exit !f}' <<<"$perms"; then
            log "[OK] $u has permissions on $VHOST"
        else
            log "[FAIL] no permissions on $VHOST: $u"; fail=1
        fi
    done

    if mgmt GET "/api/exchanges/${VHOST}/${EXCHANGE}" >/dev/null 2>&1; then
        log "[OK] exchange $EXCHANGE"
    else
        log "[FAIL] exchange missing: $EXCHANGE"; fail=1
    fi
    if mgmt GET "/api/queues/${VHOST}/${QUEUE}" >/dev/null 2>&1; then
        log "[OK] queue $QUEUE"
    else
        log "[FAIL] queue missing: $QUEUE"; fail=1
    fi
    if bindings=$(mgmt GET "/api/bindings/${VHOST}/e/${EXCHANGE}/q/${QUEUE}" 2>/dev/null) \
       && grep -qF -- "\"routing_key\":\"${BINDING_KEY}\"" <<<"$bindings"; then
        log "[OK] binding $BINDING_KEY"
    else
        log "[FAIL] binding missing: $BINDING_KEY"; fail=1
    fi

    (( fail == 0 )) || die "verification failed"
}

# ----------------------------------------------------------------------------
# Step 5: core services (RabbitMQ is never stopped)
# ----------------------------------------------------------------------------
step5() {
    log ""; log "[STEP 5/6] Core services"
    dc stop "$UI_SERVICE" "${CORE_SERVICES[@]}"
    # --no-deps: compose must never recreate rabbitmq/supabase mid-deploy.
    # A replaced rabbit container starts on a fresh volume = lost broker
    # state (the 08:03 incident). Dependencies are health-checked in pre-flight.
    dc up -d --no-deps --wait --wait-timeout 120 "${LONG_RUNNING_SERVICES[@]}"
    # One-shot: start it, don't --wait (it exits 0 by design after init).
    dc up -d --no-deps authorization_engine
    log "[OK] Core services up"
}

# ----------------------------------------------------------------------------
# Step 6: UI, then confirm it answers
# ----------------------------------------------------------------------------
step6() {
    log ""; log "[STEP 6/6] UI service"
    dc up -d --force-recreate --no-deps --wait --wait-timeout 60 "$UI_SERVICE"
    local i
    for i in $(seq 1 30); do
        if curl -fsS -o /dev/null "$UI_URL"; then
            log "[OK] UI responds at $UI_URL"
            return 0
        fi
        sleep 2
    done
    die "UI did not respond at $UI_URL within 60s"
}

# ----------------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------------
log "=========================================="
log "AGENCYOS DEPLOYMENT v${SCRIPT_VERSION}"
log "RabbitMQ container: $RABBITMQ_CONTAINER"
log "Vhost: $VHOST"
log "Compose file: $COMPOSE_FILE"
log "Started: $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
log "=========================================="

preflight
wait_for_rabbitmq
step1
step2
step3
step4
step5
step6

log ""
log "=========================================="
log "DEPLOYMENT COMPLETE (all checks above passed)"
log "UI: $UI_URL"
log "Logs:   docker compose logs -f $UI_SERVICE"
log "Status: docker compose ps"
log "=========================================="
