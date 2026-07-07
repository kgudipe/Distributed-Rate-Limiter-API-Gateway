# Distributed Rate Limiter / API Gateway — Architecture & Project Plan

> **Project codename:** `throttled` (pick your own — short, memorable repo names get remembered)
> **Author:** Koushik Gudipelly
> **Target roles this project supports:** Backend / Distributed Systems / Platform Engineering
> **Total monthly cost:** **$0** (verified per-service in Section 13)

---

## 1. Project Overview

### Purpose
Build a production-grade **distributed rate limiter and lightweight API gateway** that sits in front of upstream services and enforces per-client rate limits **correctly across multiple gateway replicas** — not just in-memory per process. The system demonstrates real distributed-systems engineering: atomic shared state, race-condition-free counting, observability, and measured behavior under load.

### Why this project exists (recruiter framing)
Your resume already proves you can *use* Kafka, Redis, and Kubernetes at Bank of America. This project proves you can *build* the infrastructure primitives those systems rely on. The interview talking points it generates — "how do you avoid race conditions across replicas?", "what happens when Redis goes down?", "token bucket vs sliding window?" — are exactly the questions asked in backend system-design rounds.

### Goals
1. Enforce rate limits accurately across **N gateway replicas** sharing state in Redis (zero over-limit leakage under concurrent load).
2. Support **multiple algorithms**: Token Bucket, Sliding Window Counter, Fixed Window (for comparison/benchmarks).
3. Act as a **reverse proxy / gateway**: route requests to configured upstream services with per-route, per-API-key policies.
4. Full **observability**: Prometheus metrics, Grafana dashboards, structured logs.
5. **Measured results**: k6 load-test reports proving correctness at 500+ req/s (e.g., "0 over-limit requests leaked across 3 replicas at 500 req/s").
6. Graceful degradation: configurable fail-open / fail-closed behavior when Redis is unavailable.

### Success Metrics (put these numbers in your README and resume)
| Metric | Target |
|---|---|
| Over-limit leakage across 3 replicas | **0 requests** (atomicity proof) |
| Added latency per request (p99, limiter check only) | **< 5 ms** |
| Sustained throughput (local, 3 replicas) | **≥ 500 req/s** |
| Redis outage behavior | Documented fail-open/fail-closed, no crash |
| Test coverage on core limiter logic | **≥ 85%** |

### Non-Goals (explicitly out of scope — say so in the README, it signals maturity)
- Not a full Kong/Envoy replacement (no plugin system, no gRPC proxying, no service mesh).
- No multi-region replication or Redis Cluster sharding (single Redis, documented as a scaling discussion instead).
- No billing/quota management UI — admin API + Grafana is the interface.
- No TLS termination management (assume a platform LB or nginx handles TLS in real deployments).

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    subgraph Clients
        C1[k6 Load Generator]
        C2[curl / API consumers]
    end

    subgraph "Docker Compose Network"
        LB[nginx\nround-robin load balancer]

        subgraph "Gateway Replicas (FastAPI)"
            G1[gateway-1]
            G2[gateway-2]
            G3[gateway-3]
        end

        R[(Redis 7\nshared limiter state\nLua scripts)]
        DB[(SQLite / Postgres\npolicies, API keys, routes)]

        subgraph Upstreams
            U1[demo-service-a\necho API]
            U2[demo-service-b\nslow API]
        end

        P[Prometheus\nscrapes /metrics]
        GF[Grafana\ndashboards]
    end

    C1 --> LB
    C2 --> LB
    LB --> G1 & G2 & G3
    G1 & G2 & G3 -->|atomic INCR/Lua| R
    G1 & G2 & G3 -->|policy lookup, cached| DB
    G1 & G2 & G3 -->|proxy if allowed| U1 & U2
    P --> G1 & G2 & G3
    GF --> P
```

### Request flow (plain English)
1. A client sends `GET /api/service-a/hello` with header `X-API-Key: <key>`.
2. **nginx** round-robins the request to one of 3 identical **gateway replicas** — this is what makes the "distributed" claim real. Any replica may serve any request from the same client.
3. The gateway replica:
   a. Resolves the API key → tenant → rate-limit policy (from a small **in-process cache**, backed by the config DB; cache TTL ~30 s).
   b. Executes an **atomic Lua script in Redis** implementing the configured algorithm (e.g., token bucket). Lua runs atomically inside Redis, so two replicas checking the same key at the same instant can never both see "1 token left" and both pass — this is the core correctness mechanism.
   c. If **allowed** → proxies the request to the upstream service, adds `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset` response headers.
   d. If **denied** → returns `429 Too Many Requests` with `Retry-After`.
4. Every decision increments **Prometheus counters** (allowed/denied per key, per route, per algorithm) and records latency histograms.
5. **Grafana** visualizes allow/deny rates, latency, and per-tenant consumption in real time — this dashboard is your demo video.

---

## 3. Tech Stack (every row is $0)

| Layer | Technology | Why chosen | Free-tier limits |
|---|---|---|---|
| Language / runtime | **Python 3.12** | Matches your resume stack (FastAPI expertise); asyncio fits I/O-bound proxying | Open source, free forever |
| Gateway framework | **FastAPI 0.115+ / uvicorn** | Async, Pydantic validation, auto OpenAPI docs; consistent with your BofA/Deloitte experience | Open source, free |
| HTTP proxy client | **httpx (async)** | Async streaming proxy to upstreams, connection pooling | Open source, free |
| Shared limiter state | **Redis 7 (OSS, Docker)** | Atomic Lua scripting = race-free distributed counting; industry standard | Self-hosted in Docker: unlimited & free. Optional hosted: **Redis Cloud free tier — 30 MB, 30 connections, no credit card** |
| Config / policy store | **SQLite (dev) → Postgres 16 via Neon (optional hosted)** | Policies/API keys are tiny, read-heavy, cached in-process; SQLite is zero-ops | SQLite: free forever. **Neon free tier: 0.5 GB storage, no credit card** (only needed if you host live) |
| Load balancer | **nginx (Docker)** | Proves requests spray across replicas; 5-line config | Open source, free |
| Metrics | **Prometheus (Docker)** | Pull-based scraping of `/metrics`; the standard | Open source, self-hosted, free |
| Dashboards | **Grafana OSS (Docker)** | Recruiter-facing visual proof; screenshot/video material | Open source, self-hosted, free |
| Structured logging | **structlog** | You already use it in Resume Analyzer — consistency across your portfolio | Open source, free |
| Load testing | **k6 (Grafana k6 OSS)** | Scriptable JS scenarios, burst patterns, clean HTML/text summaries | Open source CLI, free (ignore k6 Cloud) |
| Container orchestration (local) | **Docker Compose v2** | One-command demo: `docker compose up` brings up 9 containers | Docker Engine free; Docker Desktop free for personal use |
| CI/CD | **GitHub Actions** | Lint + tests + build on every push; badge in README | **Free: unlimited minutes for public repos** (2,000 min/mo private) |
| Code hosting | **GitHub public repo** | Recruiters must see this; public = free unlimited Actions | Free |
| Test framework | **pytest + pytest-asyncio + fakeredis** | Unit tests without a live Redis; integration tests against Docker Redis | Open source, free |
| Container registry (optional) | **GitHub Container Registry (ghcr.io)** | Publish gateway image; nice touch | Free for public packages |
| Optional live hosting | **Render free tier** (1 web service + Redis Cloud free) | Only if you want a live admin API; not required (per demo strategy: video + metrics) | Render free: 512 MB RAM, 750 instance-hrs/mo, sleeps after 15 min idle, **no credit card required** |
| Diagrams | **Mermaid (in README)** | Renders natively on GitHub | Free |
| Demo recording | **OBS Studio** or Loom free | Screen-record the Grafana dashboard during a k6 burst | OBS: open source. Loom free: 25 videos ≤ 5 min |

> **Design principle:** the *primary* deployment target is `docker compose up` on any laptop. Hosted services are optional garnish, so free-tier caps can never break the core demo.

---

## 4. System Design Details

### Client ↔ Server communication
- **Data plane (the gateway itself):** plain HTTP/1.1 reverse proxying. Client → nginx → gateway replica → upstream. Responses stream back through the gateway (httpx streaming, so large upstream responses don't buffer fully in memory).
- **Control plane (admin API):** REST + JSON on the same FastAPI app under `/admin/*`, protected by an admin JWT (separate from data-plane API keys).
- **Metrics plane:** each replica exposes `/metrics` in Prometheus exposition format; Prometheus scrapes every 5 s.

### Rendering strategy
There is deliberately **no custom frontend** (CSR/SSR/SSG not applicable). Grafana OSS *is* the UI. This is a conscious, defensible choice: for infrastructure tooling, operators live in dashboards, and building a bespoke React admin panel would dilute the systems focus. (If you later want a small React admin page for policies, it's listed as an optional Phase 4 item — Vite + CSR, hosted free on Vercel.)

### Rate-limiting algorithms (the intellectual core)
Implement all three; benchmark them against each other in the README:

| Algorithm | How | Pros | Cons |
|---|---|---|---|
| **Fixed Window** | `INCR key:window_ts` + `EXPIRE` | Simplest, cheapest | Burst at window edges (2x leak at boundary) |
| **Sliding Window Counter** | Weighted sum of current + previous window counts | Smooths boundary bursts, O(1) memory | Approximation (documented error bound) |
| **Token Bucket** | Lua script: refill tokens by elapsed time, then consume | Allows controlled bursts, industry default | Slightly more state (tokens + last_refill per key) |

All three are implemented as **Redis Lua scripts** (`EVALSHA`) so check-and-decrement is a single atomic operation. This is the answer to the #1 interview question this project generates: *"why doesn't GET-then-SET race across replicas?"* — because there is no GET-then-SET; the read-modify-write happens inside one atomic Lua execution.

### Caching strategy (two distinct layers — be precise about this in interviews)
1. **Policy cache (in-process, per replica):** API key → policy lookups hit a small `cachetools.TTLCache` (TTL 30 s, max 10k entries). Policies change rarely; a 30 s staleness window is acceptable and eliminates a DB read per request. Cache invalidation: admin API writes bump a `policies:version` key in Redis; replicas check it lazily.
2. **Limiter state (Redis, shared):** never cached in-process — correctness requires a single source of truth. Every request pays one Redis round trip (~0.2–0.5 ms on localhost, single-digit ms on a LAN).

### Scaling within free-tier limits
- **Horizontal:** gateway replicas are stateless (all shared state in Redis) — scale by editing one number in `docker-compose.yml` (`deploy.replicas` or duplicated services). Demo with 3; show 5 in the load test section.
- **Redis ceiling:** each active key uses ~100–200 bytes. Redis Cloud's free 30 MB comfortably holds ~100k active rate-limit keys — far beyond demo needs. Self-hosted Docker Redis has no cap.
- **Vertical realism:** on a laptop, 3 uvicorn replicas + Redis sustain 500–1,500 req/s; that's the honest number to report, with a "how this scales to 50k req/s" *discussion* section (Redis pipelining, local token caching with periodic sync, Redis Cluster sharding by key hash) — showing you know the next steps is worth as much as building them.

### Failure modes (document these — this is senior-signal material)
| Failure | Behavior | Configurable? |
|---|---|---|
| Redis down | `fail_open=true` → allow all traffic, log + metric; `fail_open=false` → 503 | Yes, per policy |
| Upstream down | 502 from gateway with structured error body; circuit-break after N failures (Phase 3) | Phase 3 |
| Policy DB down | Serve from in-process cache until TTL expiry, then fail per `fail_open` | Built-in |
| Replica crash | nginx health checks (`/healthz`) eject it from rotation | Built-in |

---

## 5. Data Model

The config store is deliberately small — the hot path never touches it uncached.

```mermaid
erDiagram
    TENANT ||--o{ API_KEY : owns
    TENANT ||--o{ POLICY : defines
    POLICY ||--o{ ROUTE_POLICY : "applied via"
    ROUTE ||--o{ ROUTE_POLICY : "governed by"
    API_KEY }o--|| POLICY : "default policy"

    TENANT {
        int id PK
        string name
        string contact_email
        datetime created_at
    }

    API_KEY {
        int id PK
        int tenant_id FK
        string key_hash "SHA-256, never store raw"
        string key_prefix "first 8 chars, for lookup/display"
        int default_policy_id FK
        bool active
        datetime created_at
        datetime last_used_at
    }

    POLICY {
        int id PK
        int tenant_id FK
        string name
        string algorithm "token_bucket | sliding_window | fixed_window"
        int limit "max requests"
        int window_seconds "window / refill period"
        int burst "token bucket capacity"
        bool fail_open
        datetime updated_at
    }

    ROUTE {
        int id PK
        string path_prefix "/api/service-a"
        string upstream_url "http://demo-a:8000"
        bool strip_prefix
        int timeout_ms
        bool active
    }

    ROUTE_POLICY {
        int id PK
        int route_id FK
        int policy_id FK
        int priority "lower wins"
    }
```

**Key indexes**
- `api_key(key_prefix)` — B-tree; lookup path is prefix match then hash-verify (avoids indexing the full hash and leaks nothing).
- `route(path_prefix)` — loaded fully into memory at startup + on version bump (there will be < 100 routes; longest-prefix match done in-process).
- `policy(tenant_id)`, `route_policy(route_id, priority)` — composite for resolution order.
- **Redis key layout (not in SQL, but part of the data model):**
  - `rl:{policy_id}:{api_key_id}` → algorithm state (hash: `tokens`, `last_refill` or counters)
  - `policies:version` → integer, bumped on any admin write (cache invalidation signal)

---

## 6. API Design

### Data plane (the gateway itself)
| Method | Path | Auth | Behavior |
|---|---|---|---|
| ANY | `/api/{route_prefix}/{path...}` | `X-API-Key` header | Rate-limit check → proxy to upstream. Success: upstream response + `X-RateLimit-*` headers. Denied: `429` + `Retry-After` |
| GET | `/healthz` | none | Liveness: `{"status":"ok"}` |
| GET | `/readyz` | none | Readiness: checks Redis PING + policy cache loaded |
| GET | `/metrics` | none (internal network only) | Prometheus exposition format |

**429 response shape**
```json
{
  "error": "rate_limit_exceeded",
  "limit": 100,
  "window_seconds": 60,
  "retry_after_seconds": 12,
  "policy": "free-tier-default"
}
```

### Control plane (admin API, all under `/admin`, JWT-protected)
| Method | Path | Auth | Request → Response |
|---|---|---|---|
| POST | `/admin/login` | basic (admin user) | `{username, password}` → `{access_token, expires_in}` |
| GET | `/admin/tenants` | admin JWT | → `[{id, name, key_count, ...}]` |
| POST | `/admin/tenants` | admin JWT | `{name, contact_email}` → `201 {id,...}` |
| POST | `/admin/tenants/{id}/keys` | admin JWT | `{default_policy_id}` → `201 {raw_key}` ⚠️ raw key returned **once**, only hash stored |
| DELETE | `/admin/keys/{id}` | admin JWT | → `204` (revocation, takes effect ≤ 30 s via cache TTL) |
| GET | `/admin/policies` | admin JWT | → `[{id, name, algorithm, limit, window_seconds, ...}]` |
| POST | `/admin/policies` | admin JWT | `{name, algorithm, limit, window_seconds, burst, fail_open}` → `201` |
| PUT | `/admin/policies/{id}` | admin JWT | partial update → `200`; bumps `policies:version` |
| GET | `/admin/routes` / POST / PUT / DELETE | admin JWT | CRUD for upstream routes; version bump on write |
| GET | `/admin/usage/{api_key_id}` | admin JWT | → current window consumption read live from Redis |

FastAPI auto-generates OpenAPI docs at `/admin/docs` — screenshot this for the README.

---

## 7. Authentication & Authorization

Two completely separate concerns (state this distinction in interviews — people conflate them):

### 1. Data-plane auth: API keys (who is the *client being rate-limited*)
- Keys generated server-side: `rl_` + 32 random URL-safe chars (`secrets.token_urlsafe`).
- **Only the SHA-256 hash is stored**; the raw key is shown once at creation. Lookup: index on 8-char prefix → verify full hash (constant-time compare).
- Sent via `X-API-Key` header. Invalid/missing key → `401` before any Redis work.
- Roles are implicit: an API key is bound to a tenant + policy; keys have no admin power whatsoever.

### 2. Control-plane auth: admin JWT (who can *change configuration*)
- Single admin user for MVP (username + bcrypt-hashed password from env vars), issued a short-lived **HS256 JWT (30 min expiry)** on `/admin/login`. Stateless — no session store needed.
- Roles: MVP has one role (`admin`). Phase 4 option: `viewer` (GET-only) vs `admin` (writes) via a `role` claim — trivially checked in a FastAPI dependency.
- No third-party auth provider needed at all (Auth0/Clerk would be overkill and adds signup friction to your demo). **Cost: $0 by construction.**

### Session strategy
- Admin JWT: stateless bearer token, no refresh token for MVP (re-login after 30 min is fine for an admin tool). Documented upgrade path: refresh tokens in Redis with rotation.
- Data plane: API keys are long-lived credentials; no sessions by design (rate limiters must be stateless per request).

---

## 8. Project Structure

```
throttled/
├── README.md                  # Hero section: demo GIF, metrics table, architecture diagram
├── docker-compose.yml         # Full stack: nginx, 3x gateway, redis, prometheus, grafana, 2x demo upstreams
├── docker-compose.loadtest.yml# Overlay adding the k6 container
├── .github/
│   └── workflows/
│       └── ci.yml             # lint (ruff) → typecheck (mypy) → tests → build image
├── gateway/
│   ├── Dockerfile
│   ├── pyproject.toml         # deps: fastapi, uvicorn, httpx, redis, sqlalchemy, structlog, cachetools
│   ├── app/
│   │   ├── main.py            # FastAPI app factory, lifespan (load routes, Lua SHA registration)
│   │   ├── config.py          # pydantic-settings; all env vars typed here
│   │   ├── proxy.py           # streaming reverse-proxy logic (httpx)
│   │   ├── middleware.py      # request ID, timing, structlog context
│   │   ├── limiter/
│   │   │   ├── base.py        # RateLimiter protocol: check(key, policy) -> Decision
│   │   │   ├── token_bucket.py
│   │   │   ├── sliding_window.py
│   │   │   ├── fixed_window.py
│   │   │   └── lua/           # *.lua scripts, loaded + EVALSHA'd at startup
│   │   │       ├── token_bucket.lua
│   │   │       ├── sliding_window.lua
│   │   │       └── fixed_window.lua
│   │   ├── admin/
│   │   │   ├── router.py      # /admin endpoints
│   │   │   ├── auth.py        # JWT issue/verify, bcrypt
│   │   │   └── schemas.py     # Pydantic request/response models
│   │   ├── db/
│   │   │   ├── models.py      # SQLAlchemy: Tenant, ApiKey, Policy, Route, RoutePolicy
│   │   │   ├── session.py
│   │   │   └── seed.py        # demo tenants/keys/policies for instant demo
│   │   ├── cache.py           # TTLCache + policies:version invalidation
│   │   └── metrics.py         # prometheus_client counters/histograms
│   └── tests/
│       ├── unit/              # fakeredis: algorithm math, refill logic, edge cases
│       ├── integration/       # real Redis (Docker): atomicity under asyncio.gather storms
│       └── conftest.py
├── loadtest/
│   ├── burst.js               # k6: 0→500 req/s spike, assert zero over-limit leaks
│   ├── sustained.js           # k6: steady 200 req/s for 5 min, latency percentiles
│   └── README.md              # how to run + past results
├── ops/
│   ├── nginx.conf             # upstream pool of 3 gateway replicas, /healthz checks
│   ├── prometheus.yml         # scrape configs
│   └── grafana/
│       ├── provisioning/      # auto-load datasource + dashboards on container start
│       └── dashboards/
│           └── ratelimiter.json
├── demo-upstreams/
│   └── echo/                  # tiny FastAPI echo + artificial-latency service
├── docs/
│   ├── architecture.md        # this document
│   ├── algorithms.md          # the three algorithms, math + tradeoffs
│   └── results.md             # load-test evidence: tables, Grafana screenshots
└── .env.example               # every env var, no values
```

---

## 9. Environment & Secrets

| Variable | Used by | Purpose |
|---|---|---|
| `REDIS_URL` | gateway | e.g. `redis://redis:6379/0` |
| `DATABASE_URL` | gateway | `sqlite:///./data/config.db` (dev) or Neon Postgres URL (hosted) |
| `ADMIN_USERNAME` | gateway | admin login |
| `ADMIN_PASSWORD_HASH` | gateway | bcrypt hash (never the raw password) |
| `JWT_SECRET` | gateway | HS256 signing key (32+ random bytes) |
| `JWT_EXPIRY_MINUTES` | gateway | default 30 |
| `FAIL_OPEN_DEFAULT` | gateway | `true`/`false` fallback when policy unspecified |
| `LOG_LEVEL` | gateway | `INFO` locally, `DEBUG` when debugging |
| `POLICY_CACHE_TTL_SECONDS` | gateway | default 30 |
| `GF_SECURITY_ADMIN_PASSWORD` | grafana | Grafana login for local dashboards |

**Free secret management**
- **Local:** `.env` file (gitignored) + committed `.env.example` with names only. Docker Compose reads it natively.
- **CI:** GitHub Actions **encrypted secrets** (free, unlimited) for anything CI needs; tests mostly use throwaway values.
- **Hosted (optional):** Render environment variables (free, encrypted at rest).
- Rule stated in README: *no secret ever committed; raw API keys never stored anywhere.* Recruiters do notice hygiene.

---

## 10. Deployment Plan

### Primary deployment: Docker Compose (local — this IS the product demo)

**Step 1 — one-command bring-up**
```bash
git clone https://github.com/<you>/throttled && cd throttled
cp .env.example .env          # fill in JWT_SECRET, admin creds
docker compose up --build
```
Compose starts: nginx (`:8080`), gateway ×3, Redis, SQLite volume (auto-seeded with demo tenants/keys/policies), 2 demo upstreams, Prometheus (`:9090`), Grafana (`:3000`, dashboards auto-provisioned).

**Step 2 — verify distribution**
```bash
# same key, many requests — watch them spray across replicas and share one budget
for i in $(seq 1 120); do
  curl -s -H "X-API-Key: $DEMO_KEY" localhost:8080/api/service-a/hello -o /dev/null \
       -w "%{http_code} "; done
# expect: 100x "200" then 20x "429" (policy: 100 req/min) — regardless of which replica served each
```

**Step 3 — load test + record**
```bash
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run k6 run /scripts/burst.js
```
Screen-record Grafana during this (OBS/Loom): allowed vs denied lines diverging at the limit is your money shot.

### Optional hosted demo (still $0, still no credit card)
Only worth doing if you want a clickable admin API for recruiters:
1. **Redis Cloud free** (30 MB): create DB → copy `REDIS_URL`.
2. **Neon free** (0.5 GB Postgres): create project → copy `DATABASE_URL` (swap SQLite).
3. **Render free web service:** connect the GitHub repo, Docker deploy of `gateway/`, set env vars. Note: free Render gives you **one** always-running-ish instance — so the hosted version demonstrates the gateway *features*, while the *distributed* proof remains the local Compose + k6 evidence. Say exactly that in the README; it's honest and shows judgment.
4. Keep Prometheus/Grafana local, or add **Grafana Cloud free tier** (10k metric series, 14-day retention, no card) if you want a hosted dashboard link.

### CI/CD (GitHub Actions, free on public repos)
`ci.yml` on every push/PR:
1. `ruff check` + `ruff format --check`
2. `mypy gateway/app`
3. `pytest` unit tests (fakeredis)
4. `pytest -m integration` against a Redis **service container** (free in Actions)
5. `docker build` the gateway image; on tags, push to **ghcr.io** (free for public)
6. README badges: build status + coverage (Codecov free for public repos, or coverage.py badge)

---

## 11. Development Roadmap

### Phase 1 — Correct core (MVP) · ~2 weekends
- [ ] Repo scaffold, `pyproject.toml`, ruff/mypy/pytest config, CI skeleton
- [ ] FastAPI app factory + `/healthz` `/readyz` + structlog middleware
- [ ] Fixed-window limiter as Lua script + Python wrapper
- [ ] Token-bucket limiter (Lua) — the flagship algorithm
- [ ] SQLite models + seed script (demo tenant, 2 keys, 2 policies)
- [ ] API-key auth dependency (hash lookup, TTL cache)
- [ ] Minimal reverse proxy (httpx streaming) to one demo upstream
- [ ] Unit tests w/ fakeredis: refill math, boundary conditions, expiry
- [ ] docker-compose: 1 gateway + redis + upstream
- **Exit criteria:** single replica enforces limits correctly; CI green.

### Phase 2 — Make it *distributed* and *observable* · ~2 weekends
- [ ] Scale to 3 replicas + nginx round-robin in Compose
- [ ] Integration test: `asyncio.gather` storm of concurrent requests across replicas → assert allowed ≤ limit (the atomicity proof, as a test)
- [ ] Sliding-window counter algorithm + `algorithms.md` writeup
- [ ] Prometheus metrics: `requests_total{decision,algorithm,route}`, latency histograms, Redis RTT
- [ ] Grafana dashboard (provisioned JSON): allow/deny rate, p50/p99 added latency, per-key consumption
- [ ] k6 `burst.js` + `sustained.js`; capture first results into `docs/results.md`
- **Exit criteria:** the README metric "0 over-limit leaks across 3 replicas at 500 req/s" is measured and true.

### Phase 3 — Production-grade behavior · ~2 weekends
- [ ] Admin API: tenants/keys/policies/routes CRUD + JWT auth
- [ ] Policy cache invalidation via `policies:version`
- [ ] Fail-open / fail-closed on Redis outage + chaos test (`docker stop redis` mid-load-test — record it!)
- [ ] `X-RateLimit-*` + `Retry-After` headers, structured 429 body
- [ ] Per-route policies, longest-prefix route matching
- [ ] Upstream timeout handling + basic circuit breaker (fail fast after N consecutive upstream errors)
- **Exit criteria:** chaos-test video; admin OpenAPI docs screenshot.

### Phase 4 — Polish & recruiter surface · ~1 weekend
- [ ] README hero: demo GIF, architecture Mermaid, results table, "design decisions" section
- [ ] `docs/results.md`: k6 tables + Grafana screenshots + honest limitations
- [ ] 2–3 min demo video (Compose up → curl → k6 burst → Grafana → kill Redis)
- [ ] Optional: hosted Render + Redis Cloud admin demo
- [ ] Optional: `viewer` role, ghcr.io image, benchmark comparison of the 3 algorithms
- [ ] Resume bullets updated with the *measured* numbers

**Total: ~6–7 weekends part-time.** Phases 1–2 alone already make it resume-worthy; don't block on Phase 4 perfection.

---

## 12. Risks & Free-Tier Limitations

| Risk | Impact | Mitigation |
|---|---|---|
| **Render free service sleeps after 15 min idle** | Hosted demo has 30–50 s cold start; WebSocket-free so no dropped connections here | README note ("free tier — first load is slow"); demo strategy is local-first anyway. Avoid keep-alive pingers — they burn the 750 hrs/mo budget |
| **Render free = 1 instance** | Can't demonstrate *distributed* behavior in hosted env | Explicitly scoped: hosted = feature demo, local Compose + k6 = distribution proof. Stated in README |
| **Redis Cloud 30 MB cap** | ~100k active keys max; eviction if exceeded | Demo uses < 100 keys. Set `maxmemory-policy` alarm expectations; self-hosted Redis has no cap |
| **Neon free autosuspends after inactivity** | First admin query after idle takes ~1 s to wake | Harmless: hot path never touches Postgres (cached); note it in docs |
| **GitHub Actions 2,000 min/mo (private repos)** | CI throttled if repo is private | Keep the repo **public** (you want recruiters reading it) → unlimited minutes |
| **Laptop-scale throughput numbers** | 500–1,500 req/s isn't "web scale" | Report honestly + add a "scaling to 50k req/s" design discussion (local token caches, Redis Cluster, pipelining). Honest numbers + a scaling narrative beat inflated claims |
| **Groq-style rate limits** | N/A — this project makes zero third-party API calls at runtime | One of the reasons this project is bulletproof at $0 |
| **Docker Desktop licensing** | Free only for individuals/small business | You qualify (personal use). Linux users: plain Docker Engine, no license question at all |

### What would force spending money (none apply to the demo)
- Real production traffic from real users (bandwidth, always-on compute)
- Multi-region Redis / Redis Cluster (Redis Cloud paid tiers)
- Retention of months of Prometheus metrics (needs bigger disk or Grafana Cloud paid)

---

## 13. Cost Summary

| Item | Provider | Monthly cost |
|---|---|---|
| Code hosting + CI + registry | GitHub (public repo) | $0 |
| Local runtime (nginx, gateway ×3, Redis, Prometheus, Grafana, upstreams) | Docker on your machine | $0 |
| Load testing | k6 OSS | $0 |
| Hosted Redis (optional) | Redis Cloud free 30 MB | $0 |
| Hosted Postgres (optional) | Neon free 0.5 GB | $0 |
| Hosted gateway (optional) | Render free 750 hrs | $0 |
| Hosted dashboards (optional) | Grafana Cloud free 10k series | $0 |
| Demo recording | OBS Studio / Loom free | $0 |
| **Total** | | **$0 / month** |

No credit card is required by any service above. Upgrade triggers (real users, multi-region, long metric retention) are production concerns that a portfolio project will never hit.

---

## Appendix A — Token Bucket Lua (the heart of the system, ~20 lines)

```lua
-- KEYS[1] = rl:{policy_id}:{key_id}
-- ARGV: capacity, refill_rate_per_sec, now_ms, cost
local bucket = redis.call('HMGET', KEYS[1], 'tokens', 'last_refill_ms')
local capacity = tonumber(ARGV[1])
local rate = tonumber(ARGV[2])
local now = tonumber(ARGV[3])
local cost = tonumber(ARGV[4])

local tokens = tonumber(bucket[1]) or capacity
local last = tonumber(bucket[2]) or now

-- refill based on elapsed time, capped at capacity
tokens = math.min(capacity, tokens + (now - last) / 1000.0 * rate)

local allowed = 0
if tokens >= cost then
  tokens = tokens - cost
  allowed = 1
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'last_refill_ms', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(capacity / rate * 2000))

local retry_after_ms = 0
if allowed == 0 then
  retry_after_ms = math.ceil((cost - tokens) / rate * 1000)
end
return {allowed, tostring(tokens), retry_after_ms}
```

Because this executes atomically inside Redis, N replicas can call it concurrently on the same key with zero race conditions — the single sentence that answers 80% of the interview questions this project will generate.

---

## Appendix B — Resume bullets this project should produce (fill in your measured numbers)

```
Distributed Rate Limiter / API Gateway | Python, FastAPI, Redis, Docker, Prometheus
• Built a distributed API gateway enforcing token-bucket, sliding-window, and
  fixed-window rate limits atomically across N replicas via Redis Lua scripting,
  with zero over-limit leakage at X req/s (k6-verified).
• Designed a two-tier caching strategy (in-process policy cache + shared Redis
  state) achieving < X ms p99 limiter overhead per request.
• Implemented configurable fail-open/fail-closed degradation under Redis outage,
  chaos-tested live; full observability via Prometheus + Grafana dashboards.
• Shipped with CI (GitHub Actions), 85%+ test coverage, and reproducible
  one-command Docker Compose deployment.
```
