import http from 'k6/http';
import { check } from 'k6';
import { Rate } from 'k6/metrics';

export const overLimitLeakage = new Rate('over_limit_leakage');

const baseUrl = __ENV.BASE_URL || 'http://localhost:8080';
const demoKey = __ENV.DEMO_KEY || 'rl_demo_key_00000000000000000000000000000000';

export const options = {
  scenarios: {
    burst: {
      executor: 'ramping-arrival-rate',
      startRate: 50,
      timeUnit: '1s',
      preAllocatedVUs: 100,
      maxVUs: 250,
      stages: [
        { target: 500, duration: '15s' },
        { target: 500, duration: '30s' },
        { target: 0, duration: '5s' },
      ],
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.05'],
    http_req_duration: ['p(99)<250'],
    over_limit_leakage: ['rate==0'],
  },
};

export default function () {
  const res = http.get(`${baseUrl}/api/service-a/hello`, {
    headers: { 'X-API-Key': demoKey },
  });
  check(res, {
    'allowed or denied by limiter': (r) => r.status === 200 || r.status === 429,
  });
  overLimitLeakage.add(res.status !== 200 && res.status !== 429);
}

