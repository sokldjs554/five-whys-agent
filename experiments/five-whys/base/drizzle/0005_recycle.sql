CREATE TABLE recovery (
  entry TEXT PRIMARY KEY NOT NULL,
  batch_id TEXT NOT NULL,
  kind TEXT NOT NULL,
  job TEXT NOT NULL,
  visitor TEXT NOT NULL,
  category TEXT NOT NULL,
  actor TEXT NOT NULL,
  removed REAL NOT NULL,
  payload TEXT NOT NULL,
  events TEXT,
  cache_result TEXT,
  restored REAL,
  restore_key TEXT
);
--> statement-breakpoint
CREATE INDEX recovery_list ON recovery(visitor,restored,removed);
--> statement-breakpoint
CREATE INDEX recovery_job ON recovery(job,restored,kind);
--> statement-breakpoint
CREATE INDEX recovery_batch ON recovery(batch_id);
--> statement-breakpoint
ALTER TABLE request_quota ADD COLUMN recovery_entry TEXT;
