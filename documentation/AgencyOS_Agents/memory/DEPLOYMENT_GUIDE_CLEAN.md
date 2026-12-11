# 🚀 AgencyOS Deployment Guide (Clean & Verified)

**Last Updated:** December 10, 2026  
**Status:** ✅ Production Ready - All Steps Verified  

---

## Quick Start

```bash
# Step 1: Copy and configure environment file
cp .env.example .env
nano .env  # Fill in all PASSWORD values (see SECURITY section below)

chmod 600 .env  # Secure permissions

# Step 2: Run deployment script
./scripts/deploy-agencyos-system.sh agent_runner_rabbitmq

# Step 3: Verify deployment
docker-compose ps
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

---

## Full Deployment Procedure

### Prerequisites

- Docker & Docker Compose installed
- `.env` file with all passwords populated  
- RabbitMQ container running (or will be created)

### Environment Variables Required

Edit `.env` with actual password values:

```bash
RABBITMQ_HOST=localhost
RABBITMQ_PORT=5672
RABBITMQ_VHOST=agencyos  # Or "/" for default vhost

# Scoped user passwords (generate secure ones):
PI_GEMMA_PASSWORD=<your_secure_password>
HOBO_OMNI_PASSWORD=<your_secure_password>
BIO_QWEN_BIT_PASSWORD=<your_secure_password>
BIO_QWEN_BYTE_PASSWORD=<your_secure_password>
```

**Generate random passwords:**
```bash
python3 -c "import secrets; print(secrets.token_hex(16))"
```

---

## Deployment Script

The main deployment script handles all steps automatically:

```bash
./scripts/deploy-agencyos-system.sh agent_runner_rabbitmq
```

**What it does:**
1. Creates `agencyos` virtual host
2. Deploys scoped users from `.env` file
3. Verifies user permissions
4. Runs topology setup (creates queues, exchanges, bindings)
5. Restarts services to apply changes
6. Performs health check and validation

---

## Verification Commands

### Check Container Status
```bash
docker-compose ps
```

Expected output: All containers showing "Up"

### Check RabbitMQ Queues
```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_queues -p agencyos
```

Should show queues like: `intake_events`, `compliance_events`, etc.

### Verify Users in VHost
```bash
docker exec agent_runner_rabbitmq rabbitmqctl list_users -p agencyos
```

---

## Troubleshooting

### "NOT_ALLOWED - vhost agencyos not found"
**Solution:** The script creates it automatically. If manual, run:
```bash
docker exec agent_runner_rabbitmq rabbitmqctl add_vhost "agencyos"
```

### "User does not exist" error  
**Solution:** Check `.env` file has password for that user. Run step 2 of deployment script again.

### Services showing "Exited" after restart
**Solution:** Check logs:
```bash
docker-compose logs agent_runner_rabbitmq | tail -100
```

---

## Security Notes

- **Never commit `.env`** - Contains sensitive credentials
- **Rotate passwords regularly** - Generate new ones every 3-6 months  
- **Use scoped users in production** - Don't use `isig_admin` for application services

---

## Testing After Deployment

```bash
# Run broker tests
./scripts/run_tests.sh

# Health check
./scripts/health-check.sh
```

---

## Rollback (If Needed)

```bash
# Stop and clean current deployment
docker-compose down -v --remove-orphans

# Restore from backup if needed
cp docker-compose.yml.backup.20261208 docker-compose.yml

# Restart with old config
docker-compose up -d
```

---

## Support

For issues, check:
- Logs: `docker-compose logs -f`
- RabbitMQ status: `docker exec agent_runner_rabbitmq rabbitmqctl status`
- Queue info: `docker exec agent_runner_rabbitmq rabbitmqctl list_queues -v -p agencyos`

---

**END OF DEPLOYMENT GUIDE**
