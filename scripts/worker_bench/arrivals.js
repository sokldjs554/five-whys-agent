import http from 'k6/http';
import exec from 'k6/execution';

const cfg = JSON.parse(open(__ENV.CONFIG));
export const options = {
  scenarios: { inquiries: {
    executor: 'constant-arrival-rate', rate: cfg.rate, timeUnit: cfg.unit,
    duration: cfg.duration, preAllocatedVUs: 8, maxVUs: 12,
  } },
  noConnectionReuse: true,
};
export default function () {
  const i = exec.scenario.iterationInTest;
  if (i >= cfg.count) return;
  const question = cfg.questions[i % cfg.questions.length];
  const start = Date.now();
  const res = http.post(cfg.urls[i % cfg.urls.length] + '/desk/jobs',
    JSON.stringify({question, engine: cfg.engine}),
    { headers: {'Content-Type':'application/json'}, timeout:'10s' });
  console.log(JSON.stringify({i, start, status:res.status, id:res.status === 202 ? res.json('id') : null}));
}
