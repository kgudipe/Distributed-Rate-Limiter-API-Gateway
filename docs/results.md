# Results

Run these after the stack is up:

```bash
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run --rm k6 run /scripts/burst.js
docker compose -f docker-compose.yml -f docker-compose.loadtest.yml run --rm k6 run /scripts/sustained.js
```

Record the local machine, Docker version, and observed p99 limiter latency here before using the
numbers in a resume or README.

| Scenario | Target | Observed |
|---|---:|---:|
| Over-limit leakage across 3 replicas | 0 | TBD |
| Sustained throughput | >= 500 req/s | TBD |
| Limiter p99 latency | < 5 ms | TBD |

