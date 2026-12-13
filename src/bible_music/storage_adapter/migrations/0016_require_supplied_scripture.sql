CREATE TEMP TABLE require_supplied_scripture (
    is_empty INTEGER NOT NULL
        CONSTRAINT "Open a new workspace database. This database contains passage plans without supplied Scripture."
        CHECK (is_empty = 1)
);
INSERT INTO require_supplied_scripture VALUES (NOT EXISTS (SELECT 1 FROM passage_plans));
DROP TABLE require_supplied_scripture;

ALTER TABLE passage_plans ADD COLUMN translation TEXT NOT NULL CHECK (length(trim(translation)) > 0);
ALTER TABLE passage_plans ADD COLUMN source_text TEXT NOT NULL CHECK (length(trim(source_text)) > 0);
ALTER TABLE passage_plans ADD COLUMN source_words TEXT NOT NULL
    CHECK (json_array_length(source_words) = source_stop - source_start);
