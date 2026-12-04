BEGIN;

INSERT INTO take_reviews (
    review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
    listener, evidence_source, outcome
) VALUES (
    'review-repeat', 'repeated-chorus',
    '7e050a083c9b5ba155d2826f084f0886ca7f80cb500fcb84aa2cf5b5fc483fc8',
    'repeated-chorus', '1', 'Synthetic replay', 'FULL_MIX', 'OMISSION'
);

INSERT INTO take_review_words (
    review_id, position, text, start_ms, end_ms, precision
) VALUES
    ('review-repeat', 0, 'we', 0, 200, 'PRECISE'),
    ('review-repeat', 1, 'sing', 220, 560, 'PRECISE'),
    ('review-repeat', 2, 'joy', 790, 1100, 'PRECISE'),
    ('review-repeat', 3, 'give', 1140, 1440, 'PRECISE'),
    ('review-repeat', 4, 'thanks', 1480, 1900, 'PRECISE'),
    ('review-repeat', 5, 'give', 1990, 2290, 'PRECISE'),
    ('review-repeat', 6, 'thanks', 2330, 2750, 'PRECISE');

INSERT INTO take_review_findings (
    review_id, position, omitted_word, source_word_index, placement_index,
    start_ms, end_ms, precision
) VALUES ('review-repeat', 0, 'with', 12, 0, 220, 1100, 'INFERRED');

PRAGMA user_version = 1;
COMMIT;
