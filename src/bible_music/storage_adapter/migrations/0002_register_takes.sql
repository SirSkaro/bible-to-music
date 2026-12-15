CREATE TABLE arrangement_revisions (
    arrangement_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    edition TEXT NOT NULL,
    source_start INTEGER NOT NULL CHECK (source_start >= 0),
    source_stop INTEGER NOT NULL CHECK (source_stop > source_start),
    scripture_words TEXT NOT NULL,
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
    PRIMARY KEY (arrangement_id, revision)
);

CREATE TABLE arrangement_placements (
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    section TEXT NOT NULL,
    voice TEXT NOT NULL,
    source_start INTEGER NOT NULL CHECK (source_start >= 0),
    source_stop INTEGER NOT NULL CHECK (source_stop > source_start),
    repeat INTEGER NOT NULL CHECK (repeat IN (0, 1)),
    PRIMARY KEY (arrangement_id, arrangement_revision, position),
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision)
);

CREATE TABLE registered_takes (
    take_id TEXT PRIMARY KEY NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    wav_location TEXT NOT NULL,
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision)
);
