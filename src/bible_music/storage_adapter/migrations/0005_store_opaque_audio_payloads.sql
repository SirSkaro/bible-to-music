CREATE TEMP TABLE require_empty_legacy_recordings (
    is_empty INTEGER NOT NULL
        CONSTRAINT "Open a new workspace database. This database contains recordings in the previous storage format."
        CHECK (is_empty = 1)
);
INSERT INTO require_empty_legacy_recordings VALUES (NOT EXISTS (SELECT 1 FROM take_audio_revisions));
DROP TABLE require_empty_legacy_recordings;

ALTER TABLE take_audio_revisions DROP COLUMN encoding;
ALTER TABLE take_audio_revisions RENAME COLUMN wav TO payload;
