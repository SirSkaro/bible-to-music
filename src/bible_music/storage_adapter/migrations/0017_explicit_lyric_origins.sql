CREATE TABLE explicit_arrangement_placements (
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    section TEXT NOT NULL,
    voice TEXT NOT NULL,
    source_start INTEGER NOT NULL CHECK (source_start >= 0),
    source_stop INTEGER NOT NULL CHECK (source_stop > source_start),
    origin TEXT NOT NULL CHECK (origin IN ('first_use', 'repeat', 'echo')),
    echo_of INTEGER CHECK ((origin = 'echo') = (echo_of IS NOT NULL)),
    overlaps_with INTEGER,
    PRIMARY KEY (arrangement_id, arrangement_revision, position),
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision)
);

INSERT INTO explicit_arrangement_placements
SELECT arrangement_id, arrangement_revision, position, section, voice, source_start,
       source_stop, CASE
           WHEN echo_of IS NOT NULL THEN 'echo'
           WHEN repeat = 1 THEN 'repeat'
           ELSE 'first_use'
       END, echo_of, overlaps_with
FROM arrangement_placements;

DROP TABLE arrangement_placements;
ALTER TABLE explicit_arrangement_placements RENAME TO arrangement_placements;
