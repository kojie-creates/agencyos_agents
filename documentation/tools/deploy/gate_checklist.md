# Release / Deployment Gate Checklist

Checklist for operator promoting a verified runpack through dev → staging → prod. Execute in order. Stop on first failure.

## Pre-Deployment

- [ ] All CI jobs green for target commit (test + frontend-tests + build-package)
- [ ] `python tools/deploy/verify_build.py` exits 0
- [ ] Git tree clean at build commit (no uncommitted changes)
- [ ] Build log captured and archived

## Deploy to Dev

- [ ] Copy runpack to dev environment
- [ ] Start services on dev target
- [ ] Run smoke tests: `python tools/deploy/smoke_test.py` exits 0
- [ ] Verify health endpoint returns 200
- [ ] Check logs for startup errors

## Promote to Staging

- [ ] Dev smoke tests passed
- [ ] Copy same runpack to staging environment
- [ ] Start services on staging target
- [ ] Run smoke tests: `python tools/deploy/smoke_test.py` exits 0
- [ ] Verify health endpoint returns 200
- [ ] Run integration test suite against staging
- [ ] Let bake for minimum 15 minutes with monitoring

## Promote to Production

- [ ] Staging smoke tests passed
- [ ] Staging integration tests passed
- [ ] Staging bake period complete with no alerts
- [ ] Copy same runpack to production environment
- [ ] Start services on production target
- [ ] Run smoke tests: `python tools/deploy/smoke_test.py` exits 0
- [ ] Verify health endpoint returns 200
- [ ] Monitor for 5 minutes post-deploy — rollback immediately if alerts fire

## Rollback Triggers

- [ ] Any smoke test fails → rollback to previous known-good runpack
- [ ] Health check fails after deploy → rollback immediately
- [ ] Error rate spike within 5 minutes of deploy → rollback immediately
- [ ] Latency spike >2x baseline within 5 minutes → rollback immediately

## Abort Criteria

- [ ] CI build-package job failed → do not deploy, fix source first
- [ ] verify_build.py failed → do not deploy, fix tooling first
- [ ] Git dirty at build time → do not deploy, commit clean first
- [ ] Runpack directory missing or empty → do not deploy, investigate CI

## Evidence

- [ ] Build log archived (copy from CI job output)
- [ ] Deployment timestamp recorded
- [ ] Deploying operator name recorded
- [ ] Target environment recorded
- [ ] Commit SHA recorded
