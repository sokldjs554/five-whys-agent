ALTER TABLE jobs ADD COLUMN category TEXT;
--> statement-breakpoint
ALTER TABLE jobs ADD COLUMN release TEXT;
--> statement-breakpoint
ALTER TABLE jobs ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0;
--> statement-breakpoint
ALTER TABLE jobs ADD COLUMN failure TEXT;
--> statement-breakpoint
ALTER TABLE jobs ADD COLUMN ack TEXT;
--> statement-breakpoint
ALTER TABLE jobs ADD COLUMN replay_of TEXT;
--> statement-breakpoint
ALTER TABLE heartbeat ADD COLUMN boot TEXT;
--> statement-breakpoint
ALTER TABLE heartbeat ADD COLUMN since REAL;
--> statement-breakpoint
CREATE TABLE worker_events (occurred REAL NOT NULL, event TEXT NOT NULL, job TEXT, previous REAL);
--> statement-breakpoint
CREATE INDEX worker_events_time ON worker_events(occurred);
--> statement-breakpoint
CREATE TABLE visit_days (visitor TEXT NOT NULL, day TEXT NOT NULL, first_seen REAL NOT NULL, PRIMARY KEY(visitor, day));
