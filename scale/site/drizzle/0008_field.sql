CREATE TABLE field_sessions (
 visitor TEXT NOT NULL, code TEXT PRIMARY KEY NOT NULL,
 cohort TEXT NOT NULL CHECK(cohort IN ('study','concurrent')),
 started REAL NOT NULL, until REAL NOT NULL, stopped REAL
);
--> statement-breakpoint
CREATE UNIQUE INDEX field_current ON field_sessions(visitor) WHERE stopped IS NULL;
--> statement-breakpoint
CREATE INDEX field_time ON field_sessions(visitor,started,until);
--> statement-breakpoint
CREATE TABLE field_days (
 visitor TEXT NOT NULL, cohort TEXT NOT NULL, day TEXT NOT NULL, seen REAL NOT NULL,
 PRIMARY KEY(visitor,cohort,day)
);
--> statement-breakpoint
CREATE INDEX field_daily ON field_days(cohort,day);
--> statement-breakpoint
CREATE TABLE field_pulses (minute INTEGER PRIMARY KEY NOT NULL);
--> statement-breakpoint
ALTER TABLE errors ADD COLUMN source TEXT;
