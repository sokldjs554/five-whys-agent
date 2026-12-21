CREATE TABLE pretrash_snapshot (
  section TEXT NOT NULL,
  part INTEGER NOT NULL,
  content TEXT NOT NULL,
  captured REAL NOT NULL,
  PRIMARY KEY(section,part)
);
