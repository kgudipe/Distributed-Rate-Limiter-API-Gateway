# Load Tests

Run from the repository root after `docker compose up --build`:

```bash
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run --rm k6 run /scripts/burst.js
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run --rm k6 run /scripts/sustained.js
```

The burst scenario drives traffic through nginx, so requests are distributed across all three
gateway replicas while sharing one Redis-backed limiter state.

