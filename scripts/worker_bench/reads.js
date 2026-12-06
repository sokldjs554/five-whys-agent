import http from 'k6/http';
import exec from 'k6/execution';
const urls = JSON.parse(__ENV.URLS);
const rate = Number(__ENV.RATE);
export const options = {scenarios: {reads: {
  executor: 'constant-arrival-rate', rate, timeUnit: '1s',
  duration: '3s', preAllocatedVUs: 10, maxVUs: 20,
}}};
export default function () {
  const i = exec.scenario.iterationInTest;
  if (i >= 3 * rate) return;
  const res = http.get(urls[i % urls.length]);
  console.log(JSON.stringify({i,status:res.status,ms:res.timings.duration,valid:res.status === 200 && res.json('id') === __ENV.JOB_ID}));
}
