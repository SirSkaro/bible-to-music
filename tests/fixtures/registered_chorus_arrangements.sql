INSERT INTO arrangement_revisions (
    arrangement_id, revision, plan_id, plan_revision, edition,
    source_start, source_stop, scripture_words
) VALUES
    ('repeated-chorus', '1', 'synthetic-plan', '1', 'synthetic-edition-1',
     10, 16, '["we", "sing", "with", "joy", "give", "thanks"]'),
    ('terminal-chorus', '1', 'synthetic-plan', '1', 'synthetic-edition-1',
     10, 16, '["we", "sing", "with", "joy", "give", "thanks"]');

INSERT INTO arrangement_placements (
    arrangement_id, arrangement_revision, position, section, voice,
    source_start, source_stop, origin
) VALUES
    ('repeated-chorus', '1', 0, 'Verse', 'lead', 10, 14, 'first_use'),
    ('repeated-chorus', '1', 1, 'Chorus', 'lead', 14, 16, 'first_use'),
    ('repeated-chorus', '1', 2, 'Chorus', 'lead', 14, 16, 'repeat'),
    ('terminal-chorus', '1', 0, 'Verse', 'lead', 10, 12, 'first_use'),
    ('terminal-chorus', '1', 1, 'Pre-chorus', 'lead', 12, 14, 'first_use'),
    ('terminal-chorus', '1', 2, 'Chorus', 'lead', 14, 16, 'first_use');
