BEGIN;

INSERT INTO arrangement_revisions (
    arrangement_id, revision, plan_id, plan_revision, edition, source_start,
    source_stop, scripture_words,
    structure_authority, structure_direction, genre_authority, genre_direction,
    prompt_authority, prompt_direction, latitude, refrain, structure, genre, prompt
) VALUES
    ('repeated-chorus', '1', 'repeated-chorus-plan', '1', 'synthetic-1',
     10, 16, '["we", "sing", "with", "joy", "give", "thanks"]',
     'DELEGATED', '', 'FIXED', 'Folk', 'DELEGATED', '', 'BALANCED', '',
     'REPEATED', 'Folk', 'Repeat the chorus in harmony.');

INSERT INTO arrangement_placements (
    arrangement_id, arrangement_revision, position, section, voice,
    source_start, source_stop, repeat
) VALUES
    ('repeated-chorus', '1', 0, 'Verse', 'lead', 10, 14, 0),
    ('repeated-chorus', '1', 1, 'Chorus', 'lead', 14, 16, 0),
    ('repeated-chorus', '1', 2, 'Chorus', 'lead', 14, 16, 1);

INSERT INTO take_reviews (
    review_id, take_id, audio_revision, arrangement_id, arrangement_revision,
    listener, evidence_source, outcome
) VALUES (
    'review-repeat', 'repeated-chorus', 'original',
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

COMMIT;
