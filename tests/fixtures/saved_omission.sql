BEGIN;

INSERT INTO take_reviews (
    review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
    listener, evidence_source, outcome, created_at
) VALUES (
    'review-repeat', 'repeated-chorus', 'original',
    'repeated-chorus', '1', 'Synthetic replay', 'FULL_MIX', 'OMISSION',
    '2026-01-01T12:30:00.000000+00:00'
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
    review_id, position, start_ms, end_ms, precision
) VALUES ('review-repeat', 0, 220, 1100, 'INFERRED');

INSERT INTO take_review_finding_words (
    review_id, finding_position, position, text, source_word_index, placement_index
) VALUES ('review-repeat', 0, 0, 'with', 12, 0);

COMMIT;
