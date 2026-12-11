CREATE TABLE take_registration_order (
    position INTEGER PRIMARY KEY,
    take_id TEXT NOT NULL UNIQUE REFERENCES registered_takes (take_id) ON DELETE CASCADE
);

INSERT INTO take_registration_order (take_id)
SELECT take_id FROM registered_takes ORDER BY rowid;

CREATE TRIGGER order_registered_take AFTER INSERT ON registered_takes
BEGIN
    INSERT INTO take_registration_order (take_id) VALUES (NEW.take_id);
END;

CREATE TABLE producer_rubrics (
    rubric_name TEXT NOT NULL,
    rubric_revision TEXT NOT NULL,
    criteria TEXT NOT NULL,
    PRIMARY KEY (rubric_name, rubric_revision)
);

CREATE UNIQUE INDEX take_reviews_exact_evidence ON take_reviews (
    review_id, take_id, audio_revision, arrangement_id, arrangement_revision
);

CREATE TABLE rubric_reviews (
    position INTEGER PRIMARY KEY,
    review_id TEXT NOT NULL UNIQUE,
    take_id TEXT NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    rubric_name TEXT NOT NULL,
    rubric_revision TEXT NOT NULL,
    eligible INTEGER NOT NULL CHECK (eligible IN (0, 1)),
    score INTEGER,
    reason TEXT NOT NULL,
    blind_review_id TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (take_id, audio_revision) REFERENCES take_audio_revisions (take_id, revision),
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision),
    FOREIGN KEY (rubric_name, rubric_revision)
        REFERENCES producer_rubrics (rubric_name, rubric_revision),
    FOREIGN KEY (blind_review_id, take_id, audio_revision, arrangement_id, arrangement_revision)
        REFERENCES take_reviews (
            review_id, take_id, audio_revision, arrangement_id, arrangement_revision
        ),
    CHECK (
        (eligible = 0 AND score IS NULL)
        OR (eligible = 1 AND typeof(score) = 'integer' AND score BETWEEN 0 AND 100)
    )
);

CREATE INDEX rubric_reviews_history ON rubric_reviews (
    take_id, audio_revision, rubric_name, rubric_revision, position DESC
);

CREATE VIEW rubric_review_details AS
SELECT review.*, rubric.criteria, arrangement.plan_id, arrangement.plan_revision,
       arrangement.edition, arrangement.source_start, arrangement.source_stop
FROM rubric_reviews AS review
JOIN producer_rubrics AS rubric USING (rubric_name, rubric_revision)
JOIN arrangement_revisions AS arrangement
  ON arrangement.arrangement_id = review.arrangement_id
 AND arrangement.revision = review.arrangement_revision;

CREATE TABLE saved_finalist_lists (
    position INTEGER PRIMARY KEY,
    list_id TEXT NOT NULL UNIQUE,
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    edition TEXT NOT NULL,
    source_start INTEGER NOT NULL,
    source_stop INTEGER NOT NULL,
    rubric_name TEXT NOT NULL,
    rubric_revision TEXT NOT NULL,
    keeper_review_id TEXT NOT NULL,
    FOREIGN KEY (rubric_name, rubric_revision)
        REFERENCES producer_rubrics (rubric_name, rubric_revision),
    FOREIGN KEY (list_id, keeper_review_id)
        REFERENCES saved_finalists (list_id, review_id) DEFERRABLE INITIALLY DEFERRED
);

CREATE INDEX saved_finalist_list_passage ON saved_finalist_lists (
    plan_id, plan_revision, edition, source_start, source_stop, position DESC
);

CREATE TABLE saved_finalists (
    list_id TEXT NOT NULL REFERENCES saved_finalist_lists (list_id),
    position INTEGER NOT NULL CHECK (position >= 0),
    review_id TEXT NOT NULL REFERENCES rubric_reviews (review_id),
    PRIMARY KEY (list_id, position),
    UNIQUE (list_id, review_id)
);
