CREATE TABLE take_audio_repairs (
    position INTEGER PRIMARY KEY,
    take_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    parent_revision TEXT NOT NULL CHECK (parent_revision <> revision),
    duration_ms INTEGER NOT NULL CHECK (duration_ms > 0),
    join_cues_ms TEXT NOT NULL,
    UNIQUE (take_id, revision),
    FOREIGN KEY (take_id, revision) REFERENCES take_audio_revisions (take_id, revision),
    FOREIGN KEY (take_id, parent_revision) REFERENCES take_audio_revisions (take_id, revision)
);
