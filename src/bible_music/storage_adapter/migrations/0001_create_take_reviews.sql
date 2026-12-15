CREATE TABLE take_reviews (
    review_id TEXT PRIMARY KEY NOT NULL,
    take_id TEXT NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    listener TEXT NOT NULL,
    evidence_source TEXT NOT NULL CHECK (evidence_source IN ('FULL_MIX', 'ISOLATED_VOCAL')),
    outcome TEXT NOT NULL CHECK (outcome IN ('MATCH', 'OMISSION', 'INCONCLUSIVE'))
);

CREATE TABLE take_review_words (
    review_id TEXT NOT NULL REFERENCES take_reviews (review_id),
    position INTEGER NOT NULL CHECK (position >= 0),
    text TEXT NOT NULL,
    start_ms INTEGER,
    end_ms INTEGER,
    precision TEXT,
    PRIMARY KEY (review_id, position),
    CHECK (
        (start_ms IS NULL AND end_ms IS NULL AND precision IS NULL)
        OR (
            start_ms IS NOT NULL AND end_ms IS NOT NULL AND 0 <= start_ms AND start_ms < end_ms
            AND precision IS NOT NULL AND precision IN ('PRECISE', 'APPROXIMATE', 'INFERRED')
        )
    )
);

CREATE TABLE take_review_findings (
    review_id TEXT NOT NULL REFERENCES take_reviews (review_id),
    position INTEGER NOT NULL CHECK (position >= 0),
    omitted_word TEXT NOT NULL,
    source_word_index INTEGER NOT NULL CHECK (source_word_index >= 0),
    placement_index INTEGER NOT NULL CHECK (placement_index >= 0),
    start_ms INTEGER,
    end_ms INTEGER,
    precision TEXT,
    PRIMARY KEY (review_id, position),
    CHECK (
        (start_ms IS NULL AND end_ms IS NULL AND precision IS NULL)
        OR (
            start_ms IS NOT NULL AND end_ms IS NOT NULL AND 0 <= start_ms AND start_ms < end_ms
            AND precision IS NOT NULL AND precision IN ('PRECISE', 'APPROXIMATE', 'INFERRED')
        )
    )
);
