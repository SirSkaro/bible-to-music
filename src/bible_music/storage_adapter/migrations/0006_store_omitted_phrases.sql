ALTER TABLE take_review_findings RENAME TO legacy_take_review_findings;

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

INSERT INTO take_review_findings (review_id, position, start_ms, end_ms, precision)
SELECT review_id, position, start_ms, end_ms, precision FROM legacy_take_review_findings;

INSERT INTO take_review_finding_words (
    review_id, finding_position, position, text, source_word_index, placement_index
)
SELECT review_id, position, 0, omitted_word, source_word_index, placement_index
FROM legacy_take_review_findings;

DROP TABLE legacy_take_review_findings;
