ALTER TABLE take_reviews RENAME TO legacy_take_reviews;
ALTER TABLE take_review_words RENAME TO legacy_take_review_words;
ALTER TABLE take_review_findings RENAME TO legacy_take_review_findings;
ALTER TABLE take_review_finding_words RENAME TO legacy_take_review_finding_words;

CREATE TABLE take_reviews (
    review_id TEXT PRIMARY KEY NOT NULL,
    take_id TEXT NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    listener TEXT NOT NULL,
    evidence_source TEXT NOT NULL CHECK (evidence_source IN ('FULL_MIX', 'ISOLATED_VOCAL')),
    outcome TEXT NOT NULL CHECK (
        outcome IN ('MATCH', 'OMISSION', 'LYRIC_DIFFERENCES', 'INCONCLUSIVE')
    )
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

CREATE TABLE take_review_finding_words (
    review_id TEXT NOT NULL,
    finding_position INTEGER NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    text TEXT NOT NULL,
    source_word_index INTEGER NOT NULL CHECK (source_word_index >= 0),
    placement_index INTEGER NOT NULL CHECK (placement_index >= 0),
    PRIMARY KEY (review_id, finding_position, position),
    FOREIGN KEY (review_id, finding_position) REFERENCES take_review_findings (review_id, position)
);

CREATE TABLE take_review_finding_observed_words (
    review_id TEXT NOT NULL,
    finding_position INTEGER NOT NULL,
    word_position INTEGER NOT NULL,
    PRIMARY KEY (review_id, finding_position, word_position),
    FOREIGN KEY (review_id, finding_position) REFERENCES take_review_findings (review_id, position),
    FOREIGN KEY (review_id, word_position) REFERENCES take_review_words (review_id, position)
);

INSERT INTO take_reviews
SELECT review_id, take_id, audio_revision, arrangement_id, arrangement_revision, listener,
       evidence_source, outcome
FROM legacy_take_reviews;

INSERT INTO take_review_words
SELECT review_id, position, text, start_ms, end_ms, precision FROM legacy_take_review_words;

INSERT INTO take_review_findings
SELECT review_id, position, start_ms, end_ms, precision FROM legacy_take_review_findings;

INSERT INTO take_review_finding_words
SELECT review_id, finding_position, position, text, source_word_index, placement_index
FROM legacy_take_review_finding_words;

DROP TABLE legacy_take_review_finding_words;
DROP TABLE legacy_take_review_findings;
DROP TABLE legacy_take_review_words;
DROP TABLE legacy_take_reviews;
