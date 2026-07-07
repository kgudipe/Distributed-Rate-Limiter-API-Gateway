# Architecture

See `Distributed Rate Limiter Architecture.md` for the full design brief. This implementation
follows the same core model: stateless FastAPI gateway replicas, Redis as shared limiter state,
SQLite as the small config store, nginx for round-robin distribution, and Prometheus/Grafana for
observability.

The important correctness property is that limiter state is never cached inside a gateway process.
Each request executes one Redis Lua script, so read-modify-write behavior happens atomically inside
Redis even when nginx sends concurrent requests for the same API key to different replicas.

