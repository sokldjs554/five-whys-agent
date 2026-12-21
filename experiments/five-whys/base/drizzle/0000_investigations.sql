CREATE TABLE jobs (
 id TEXT PRIMARY KEY NOT NULL, visitor TEXT NOT NULL, created REAL NOT NULL,
 question TEXT NOT NULL, service TEXT NOT NULL, period TEXT NOT NULL, engine TEXT NOT NULL,
 status TEXT NOT NULL, claimed REAL, finished REAL, lease TEXT, progress TEXT,
 model TEXT, calls INTEGER DEFAULT 0 NOT NULL, result TEXT,
 rating INTEGER, issue INTEGER DEFAULT 0 NOT NULL, comment TEXT, reviewed REAL
);
--> statement-breakpoint
CREATE INDEX job_status ON jobs(status,created);
--> statement-breakpoint
CREATE INDEX job_history ON jobs(visitor,created);
--> statement-breakpoint
CREATE INDEX job_created ON jobs(created);
--> statement-breakpoint
CREATE TABLE visits (id TEXT PRIMARY KEY NOT NULL, seen REAL NOT NULL);
--> statement-breakpoint
CREATE TABLE errors (created REAL NOT NULL, code INTEGER NOT NULL);
--> statement-breakpoint
CREATE TABLE heartbeat (id INTEGER PRIMARY KEY NOT NULL, seen REAL NOT NULL);
