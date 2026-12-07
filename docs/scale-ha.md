# Scale & High Availability Guide

## 1. Zero-Downtime Migrations
Run Alembic migrations as a pre-deploy job before rolling `reno-ai-api` pods:
```bash
alembic upgrade head
```
All migrations from `0065` through `0075` are additive (`ADD COLUMN` with `server_default` or `CREATE TABLE`), so older pods can continue serving traffic during the rollout.

## 2. Horizontal Scaling
- `reno-ai-api` is stateless (sessions live in PostgreSQL; secrets are encrypted with `ENCRYPTION_KEY`) and scales horizontally with `deploy/k8s/reno-ai.yaml` (`HorizontalPodAutoscaler`, 2–10 replicas).
- `reno-ai-web` is stateless Next.js 16 and scales horizontally behind your ingress/load balancer.
- `apps/whatsapp` holds stateful `whatsmeow` WebSocket sessions per channel; run as a single-replica `StatefulSet` backed by PostgreSQL `WHATSAPP_STORE_URL`.

## 3. Metrics & Health
- Health endpoint: `GET /health`
- Prometheus metrics: `GET /api/phase9/metrics` (`reno_agents_total`, `reno_conversations_total`, `reno_messages_total`, `reno_abuse_events_total`).
