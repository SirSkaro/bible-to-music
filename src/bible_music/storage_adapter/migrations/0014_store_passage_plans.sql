CREATE TABLE passage_plans (
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    edition TEXT NOT NULL,
    source_reference TEXT NOT NULL,
    source_start INTEGER NOT NULL CHECK (source_start >= 0),
    source_stop INTEGER NOT NULL CHECK (source_stop > source_start),
    permitted_ending TEXT NOT NULL CHECK (
        permitted_ending IN ('ANY_WORD', 'SENTENCE_OR_SEMICOLON', 'SENTENCE')
    ),
    require_verse_end INTEGER NOT NULL CHECK (require_verse_end IN (0, 1)),
    PRIMARY KEY (plan_id, plan_revision)
);

CREATE TABLE planned_song_passages (
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    source_start INTEGER NOT NULL CHECK (source_start >= 0),
    source_stop INTEGER NOT NULL CHECK (source_stop > source_start),
    ending TEXT NOT NULL CHECK (ending IN ('OTHER', 'SEMICOLON', 'SENTENCE')),
    verse_end INTEGER NOT NULL CHECK (verse_end IN (0, 1)),
    pinned INTEGER NOT NULL CHECK (pinned IN (0, 1)),
    PRIMARY KEY (plan_id, plan_revision, source_start),
    FOREIGN KEY (plan_id, plan_revision)
        REFERENCES passage_plans (plan_id, plan_revision) ON DELETE CASCADE
);

CREATE TABLE passage_activity (
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    UNIQUE (plan_id, plan_revision),
    FOREIGN KEY (plan_id, plan_revision)
        REFERENCES passage_plans (plan_id, plan_revision) ON DELETE CASCADE
);

CREATE TRIGGER track_new_passage_plan AFTER INSERT ON passage_plans
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    VALUES (NEW.plan_id, NEW.plan_revision);
END;

CREATE VIEW takes_on_planned_song_passages AS
SELECT take.take_id, take.arrangement_id, take.arrangement_revision,
       plan.plan_id, plan.plan_revision
FROM registered_takes AS take
JOIN arrangement_revisions AS arrangement
  ON arrangement.arrangement_id = take.arrangement_id
 AND arrangement.revision = take.arrangement_revision
JOIN passage_plans AS plan USING (plan_id, plan_revision, edition)
JOIN planned_song_passages AS song
  ON song.plan_id = plan.plan_id AND song.plan_revision = plan.plan_revision
 AND song.source_start = arrangement.source_start
 AND song.source_stop = arrangement.source_stop;

CREATE TRIGGER track_passage_take AFTER INSERT ON registered_takes
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan_id, plan_revision
    FROM takes_on_planned_song_passages WHERE take_id = NEW.take_id
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;

CREATE TRIGGER track_passage_repair AFTER INSERT ON take_audio_repairs
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan_id, plan_revision
    FROM takes_on_planned_song_passages WHERE take_id = NEW.take_id
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;

CREATE TRIGGER track_passage_blind_review AFTER INSERT ON take_reviews
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan_id, plan_revision
    FROM takes_on_planned_song_passages
    WHERE take_id = NEW.take_id AND arrangement_id = NEW.arrangement_id
      AND arrangement_revision = NEW.arrangement_revision
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;

CREATE TRIGGER track_passage_rubric_review AFTER INSERT ON rubric_reviews
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan_id, plan_revision
    FROM takes_on_planned_song_passages
    WHERE take_id = NEW.take_id AND arrangement_id = NEW.arrangement_id
      AND arrangement_revision = NEW.arrangement_revision
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;

CREATE TRIGGER track_passage_keeper AFTER INSERT ON saved_finalist_lists
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan.plan_id, plan.plan_revision
    FROM passage_plans AS plan
    JOIN planned_song_passages AS song USING (plan_id, plan_revision)
    WHERE plan.plan_id = NEW.plan_id AND plan.plan_revision = NEW.plan_revision
      AND plan.edition = NEW.edition
      AND song.source_start = NEW.source_start AND song.source_stop = NEW.source_stop
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;
