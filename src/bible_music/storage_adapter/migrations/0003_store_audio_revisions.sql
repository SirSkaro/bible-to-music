CREATE TEMP TABLE require_empty_legacy_takes (
    is_empty INTEGER NOT NULL
        CONSTRAINT "Open a new workspace database. This database contains takes with external WAV paths."
        CHECK (is_empty = 1)
);
INSERT INTO require_empty_legacy_takes VALUES (NOT EXISTS (SELECT 1 FROM registered_takes));
DROP TABLE require_empty_legacy_takes;

DROP TABLE registered_takes;

CREATE TABLE registered_takes (
    take_id TEXT PRIMARY KEY NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision),
    FOREIGN KEY (take_id, audio_revision)
        REFERENCES take_audio_revisions (take_id, revision) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE take_audio_revisions (
    take_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    wav BLOB NOT NULL CHECK (typeof(wav) = 'blob' AND length(wav) > 0),
    PRIMARY KEY (take_id, revision),
    FOREIGN KEY (take_id) REFERENCES registered_takes (take_id) DEFERRABLE INITIALLY DEFERRED
);
