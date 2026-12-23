// A read-only view of the seeded examples. Never saved as an answer or a cache hit.
import { logIndex25 } from "./index25.mjs";

export function briefFor(plan, service, revision) {
  if (!plan?.intent || plan.kind !== "order" || plan.hold || plan.pending.length ||
      plan.intent.mixed || plan.intent.compare || plan.time.times.length ||
      revision !== logIndex25.revision) return [];
  const relevant = plan.intent.timeline || plan.intent.why ? ["sql","pool","proxy"]
    : plan.symptom==="gateway" ? ["proxy"]
    : plan.symptom==="pool" ? ["pool"]
    : plan.symptom==="sql" ? ["sql"] : [];
  const groups=new Map();
  for(const [id,ts,src,level,component,message] of logIndex25.rows) {
    if(ts < logIndex25.start || ts >= logIndex25.end) continue;
    if(service==="API 게이트웨이" && src!=="api-gateway") continue;
    if(service==="주문 서비스" && src!=="order-service") continue;
    const key=src==="mysql" && component==="slowlog" && /orders.*customer_ref/i.test(message) ? "sql"
      : src==="order-service" && component==="db-pool" && /HikariPool.*timed out/i.test(message) ? "pool"
      : src==="api-gateway" && component==="proxy" && /order-service.*504/.test(message) ? "proxy" : "";
    if(!relevant.includes(key))continue;
    if(!groups.has(key)||groups.get(key).ts>ts)
      groups.set(key,{id,ts,service:src,level,message});
  }
  return [...groups.values()].sort((a,b)=>a.ts.localeCompare(b.ts));
}

// The free V21 worker has a single inference slot. Ignore examples, cached
// responses and scope checks in the duration sample. No estimate while cold.
export function queueETA(ahead, typical, elapsed, recent) {
  if(!recent || !typical || ahead<1) return null;
  return Math.max(1,Math.round(ahead*typical-Math.min(typical,elapsed||0)));
}
