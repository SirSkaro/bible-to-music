-- An omitted custom lyric has a placement but no Scripture word position.
CREATE TABLE finding_words_with_optional_source (
    review_id TEXT NOT NULL,
    finding_position INTEGER NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    text TEXT NOT NULL,
    source_word_index INTEGER CHECK (source_word_index >= 0),
    placement_index INTEGER NOT NULL CHECK (placement_index >= 0),
    PRIMARY KEY (review_id, finding_position, position),
    FOREIGN KEY (review_id, finding_position) REFERENCES take_review_findings (review_id, position)
);

INSERT INTO finding_words_with_optional_source
SELECT review_id, finding_position, position, text, source_word_index, placement_index
FROM take_review_finding_words;
DROP TABLE take_review_finding_words;
ALTER TABLE finding_words_with_optional_source RENAME TO take_review_finding_words;

-- Legacy registrations have no producer brief or approval order.
CREATE TABLE approved_arrangements (
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    arrangement_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    structure_authority TEXT NOT NULL,
    structure_direction TEXT NOT NULL,
    genre_authority TEXT NOT NULL,
    genre_direction TEXT NOT NULL,
    prompt_authority TEXT NOT NULL,
    prompt_direction TEXT NOT NULL,
    latitude TEXT NOT NULL,
    refrain TEXT NOT NULL,
    structure TEXT NOT NULL,
    genre TEXT NOT NULL,
    prompt TEXT NOT NULL,
    UNIQUE (arrangement_id, revision),
    FOREIGN KEY (arrangement_id, revision)
        REFERENCES arrangement_revisions (arrangement_id, revision) ON DELETE CASCADE
);

-- Refrain words come from the producer's authorization on the same revision.
CREATE TABLE placements_with_refrains (
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    section TEXT NOT NULL,
    voice TEXT NOT NULL,
    source_start INTEGER,
    source_stop INTEGER,
    origin TEXT NOT NULL CHECK (origin IN ('first_use', 'repeat', 'echo', 'refrain')),
    echo_of INTEGER CHECK ((origin = 'echo') = (echo_of IS NOT NULL)),
    overlaps_with INTEGER,
    CHECK (
        (origin = 'refrain' AND source_start IS NULL AND source_stop IS NULL AND overlaps_with IS NULL)
        OR (origin <> 'refrain' AND source_start IS NOT NULL AND source_stop IS NOT NULL
            AND source_start >= 0 AND source_stop > source_start)
    ),
    PRIMARY KEY (arrangement_id, arrangement_revision, position),
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision)
);

INSERT INTO placements_with_refrains
SELECT arrangement_id, arrangement_revision, position, section, voice, source_start, source_stop,
       origin, echo_of, overlaps_with
FROM arrangement_placements;
DROP TABLE arrangement_placements;
ALTER TABLE placements_with_refrains RENAME TO arrangement_placements;

CREATE TRIGGER track_passage_arrangement AFTER INSERT ON approved_arrangements
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan_id, plan_revision FROM arrangement_revisions
    WHERE arrangement_id = NEW.arrangement_id AND revision = NEW.revision
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;
