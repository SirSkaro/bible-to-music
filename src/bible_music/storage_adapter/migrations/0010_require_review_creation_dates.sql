CREATE TEMP TABLE require_dated_reviews (
    all_dated INTEGER NOT NULL
        CONSTRAINT "Open a new workspace database. This database contains reviews without creation dates."
        CHECK (all_dated = 1)
);
INSERT INTO require_dated_reviews
VALUES (NOT EXISTS (SELECT 1 FROM take_reviews WHERE created_at IS NULL));
DROP TABLE require_dated_reviews;

CREATE TABLE dated_take_reviews (
    review_id TEXT PRIMARY KEY NOT NULL,
    take_id TEXT NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    listener TEXT NOT NULL,
    evidence_source TEXT NOT NULL CHECK (evidence_source IN ('FULL_MIX', 'ISOLATED_VOCAL')),
    outcome TEXT NOT NULL CHECK (
        outcome IN ('MATCH', 'OMISSION', 'LYRIC_DIFFERENCES', 'INCONCLUSIVE')
    ),
    created_at TEXT NOT NULL
);

INSERT INTO dated_take_reviews
SELECT review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
       listener, evidence_source, outcome, created_at
FROM take_reviews;

-- Preserve the child table schemas while replacing the parent with foreign keys enabled.
CREATE TEMP TABLE saved_review_words AS SELECT * FROM take_review_words;
CREATE TEMP TABLE saved_review_findings AS SELECT * FROM take_review_findings;
CREATE TEMP TABLE saved_finding_words AS SELECT * FROM take_review_finding_words;
CREATE TEMP TABLE saved_finding_observed_words AS SELECT * FROM take_review_finding_observed_words;

DELETE FROM take_review_finding_observed_words;
DELETE FROM take_review_finding_words;
DELETE FROM take_review_findings;
DELETE FROM take_review_words;
DROP TABLE take_reviews;
ALTER TABLE dated_take_reviews RENAME TO take_reviews;

INSERT INTO take_review_words SELECT * FROM saved_review_words;
INSERT INTO take_review_findings SELECT * FROM saved_review_findings;
INSERT INTO take_review_finding_words SELECT * FROM saved_finding_words;
INSERT INTO take_review_finding_observed_words SELECT * FROM saved_finding_observed_words;

DROP TABLE saved_finding_observed_words;
DROP TABLE saved_finding_words;
DROP TABLE saved_review_findings;
DROP TABLE saved_review_words;

CREATE INDEX take_reviews_revision_history
    ON take_reviews (take_id, audio_revision, created_at DESC, review_id);
