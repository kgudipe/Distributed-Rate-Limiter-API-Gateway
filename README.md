# Throttled

Distributed rate limiter and lightweight API gateway built with FastAPI, Redis Lua scripts,
SQLite, nginx, Prometheus, Grafana, and k6.

The gateway enforces a shared budget across multiple replicas. Every rate-limit decision is
performed by an atomic Redis Lua script, so concurrent requests routed to different gateway
instances still observe one source of truth.

## What Runs

- `nginx` on `localhost:8080`, round-robinning across three gateway replicas.
- `gateway-1..3`, each stateless apart from shared Redis and SQLite-backed config.
- `redis`, storing limiter counters and token bucket state.
- `demo-service-a` and `demo-service-b`, small echo upstreams.
- `prometheus` on `localhost:9090`.
- `grafana` on `localhost:3000`, password from `GF_SECURITY_ADMIN_PASSWORD`.

## Quick Start

```bash
cp .env.example .env
docker compose up --build
```

Demo API key:

```bash
export DEMO_KEY=rl_demo_key_00000000000000000000000000000000
curl -i -H "X-API-Key: $DEMO_KEY" http://localhost:8080/api/service-a/hello
```

The seeded `/api/service-a` route uses a token bucket policy of 100 requests per 60 seconds.
The `/api/service-b` route uses a stricter fixed-window policy and an artificially slower upstream.

## Load Test

```bash
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run --rm k6 run /scripts/burst.js
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run --rm k6 run /scripts/sustained.js
```

## Admin API

OpenAPI docs are served at `http://localhost:8080/admin/docs`.

For local development, if `ADMIN_PASSWORD_HASH` is empty, the admin password is `admin`.
Production-like usage should set a bcrypt hash and a strong `JWT_SECRET`.

```bash
curl -s http://localhost:8080/admin/login \
  -H 'content-type: application/json' \
  -d '{"username":"admin","password":"admin"}'
```

## Current Scope

Implemented:

- Atomic Redis Lua limiters: token bucket, fixed window, sliding-window counter.
- API-key authentication with SHA-256 key storage and prefix lookup.
- SQLite config store seeded at startup.
- Longest-prefix route matching and reverse proxying with `httpx`.
- `X-RateLimit-*` and `Retry-After` headers.
- Fail-open/fail-closed Redis outage behavior per policy.
- Prometheus metrics and a provisioned Grafana dashboard.
- Docker Compose stack with three gateway replicas behind nginx.

Still to harden before calling it production:

- More admin CRUD coverage and route-policy editing.
- Circuit breaker state for unhealthy upstreams.
- Full measured results in `docs/results.md` after running k6 on the target machine.

