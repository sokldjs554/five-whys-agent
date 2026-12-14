-- Keep the existing 60-second submission limit independent of the removal of recent jobs.
CREATE TABLE request_quota (visitor TEXT NOT NULL, expires REAL NOT NULL);
