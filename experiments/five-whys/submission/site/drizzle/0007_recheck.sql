-- Copy V16 application data before issuing codes. Existing immutable backups are retained.
CREATE TABLE before17_jobs AS SELECT * FROM jobs;
--> statement-breakpoint
CREATE TABLE before17_errors AS SELECT * FROM errors;
--> statement-breakpoint
CREATE TABLE before17_visits AS SELECT * FROM visits;
--> statement-breakpoint
CREATE TABLE before17_visit_days AS SELECT * FROM visit_days;
--> statement-breakpoint
CREATE TABLE before17_heartbeat AS SELECT * FROM heartbeat;
--> statement-breakpoint
CREATE TABLE before17_worker_events AS SELECT * FROM worker_events;
--> statement-breakpoint
CREATE TABLE before17_request_quota AS SELECT * FROM request_quota;
--> statement-breakpoint
CREATE TABLE before17_recovery AS SELECT * FROM recovery;
--> statement-breakpoint
CREATE TABLE recheck_invite (
  slot INTEGER PRIMARY KEY CHECK (slot BETWEEN 1 AND 10),
  code TEXT NOT NULL UNIQUE CHECK(length(code)=32),
  original TEXT UNIQUE,
  confirmed REAL,
  run TEXT UNIQUE,
  launches INTEGER NOT NULL DEFAULT 0,
  duplicates INTEGER NOT NULL DEFAULT 0,
  version INTEGER NOT NULL DEFAULT 0
);
--> statement-breakpoint
INSERT INTO recheck_invite(slot,code) VALUES (1,lower(hex(randomblob(16)))),
(2,lower(hex(randomblob(16)))),
(3,lower(hex(randomblob(16)))),
(4,lower(hex(randomblob(16)))),
(5,lower(hex(randomblob(16)))),
(6,lower(hex(randomblob(16)))),
(7,lower(hex(randomblob(16)))),
(8,lower(hex(randomblob(16)))),
(9,lower(hex(randomblob(16)))),
(10,lower(hex(randomblob(16))));
--> statement-breakpoint
CREATE TABLE recheck_score (
  slot INTEGER NOT NULL REFERENCES recheck_invite(slot),
  revision INTEGER NOT NULL CHECK(revision>=1),
  request TEXT NOT NULL,
  created REAL NOT NULL,
  scores TEXT NOT NULL CHECK(json_valid(scores)),
  comment TEXT NOT NULL,
  run TEXT NOT NULL,
  PRIMARY KEY(slot,revision), UNIQUE(slot,request)
);
