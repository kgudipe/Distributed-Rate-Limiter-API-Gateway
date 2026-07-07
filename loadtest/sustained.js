import http from 'k6/http';
import { check } from 'k6';

const baseUrl = __ENV.BASE_URL || 'http://localhost:8080';
const demoKey = __ENV.DEMO_KEY || 'rl_demo_key_00000000000000000000000000000000';

export const options = {
  scenarios: {
    sustained: {
      executor: 'constant-arrival-rate',
      rate: 200,
      timeUnit: '1s',
      duration: '2m',
      preAllocatedVUs: 100,
      maxVUs: 200,
    },
  },
  thresholds: {
    http_req_failed: ['rate<0.05'],
    http_req_duration: ['p(99)<250'],
  },
};

export default function () {
  const res = http.get(`${baseUrl}/api/service-a/hello`, {
    headers: { 'X-API-Key': demoKey },
  });
  check(res, {
    'allowed or rate limited': (r) => r.status === 200 || r.status === 429,
  });
}

