-- Passage plans and the producer’s supplied Scripture.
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
    translation TEXT NOT NULL CHECK (length(trim(translation)) > 0),
    source_text TEXT NOT NULL CHECK (length(trim(source_text)) > 0),
    source_words TEXT NOT NULL
        CHECK (json_array_length(source_words) = source_stop - source_start),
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

-- Arrangements and the order in which the producer approved them.
CREATE TABLE arrangement_revisions (
    arrangement_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    edition TEXT NOT NULL,
    source_start INTEGER NOT NULL CHECK (source_start >= 0),
    source_stop INTEGER NOT NULL CHECK (source_stop > source_start),
    scripture_words TEXT NOT NULL,
    structure_authority TEXT NOT NULL,
    structure_direction TEXT NOT NULL,
    genre_authority TEXT NOT NULL,
    genre_direction TEXT NOT NULL,
    prompt_authority TEXT NOT NULL,
    prompt_direction TEXT NOT NULL,
    latitude TEXT NOT NULL,
    refrain TEXT NOT NULL,
    structure TEXT NOT NULL,
    genre TEXT NOT NULL,
    prompt TEXT NOT NULL,
    PRIMARY KEY (arrangement_id, revision)
);

CREATE TABLE "arrangement_placements" (
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    section TEXT NOT NULL,
    voice TEXT NOT NULL,
    source_start INTEGER,
    source_stop INTEGER,
    origin TEXT NOT NULL CHECK (origin IN ('first_use', 'repeat', 'echo', 'refrain')),
    echo_of INTEGER CHECK ((origin = 'echo') = (echo_of IS NOT NULL)),
    overlaps_with INTEGER,
    CHECK (
        (origin = 'refrain' AND source_start IS NULL AND source_stop IS NULL AND overlaps_with IS NULL)
        OR (origin <> 'refrain' AND source_start IS NOT NULL AND source_stop IS NOT NULL
            AND source_start >= 0 AND source_stop > source_start)
    ),
    PRIMARY KEY (arrangement_id, arrangement_revision, position),
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision)
);

CREATE TABLE approved_arrangements (
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    arrangement_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    UNIQUE (arrangement_id, revision),
    FOREIGN KEY (arrangement_id, revision)
        REFERENCES arrangement_revisions (arrangement_id, revision) ON DELETE CASCADE
);

-- Saving a new intention preserves earlier ones. Its approval identifies the song.
CREATE TABLE production_objectives (
    position INTEGER PRIMARY KEY,
    objective_id TEXT NOT NULL UNIQUE,
    arrangement_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    provider TEXT NOT NULL,
    engine TEXT NOT NULL,
    model TEXT,
    performances INTEGER NOT NULL CHECK (performances > 0),
    automatic_review INTEGER NOT NULL CHECK (automatic_review IN (0, 1)),
    FOREIGN KEY (arrangement_id, revision)
        REFERENCES approved_arrangements (arrangement_id, revision) ON DELETE CASCADE
);

-- Registration and the original recording must both exist at commit.
CREATE TABLE registered_takes (
    take_id TEXT PRIMARY KEY NOT NULL,
    audio_revision TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES arrangement_revisions (arrangement_id, revision),
    FOREIGN KEY (take_id, audio_revision)
        REFERENCES take_audio_revisions (take_id, revision) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE take_audio_revisions (
    take_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
    payload BLOB NOT NULL CHECK (typeof(payload) = 'blob' AND length(payload) > 0),
    PRIMARY KEY (take_id, revision),
    FOREIGN KEY (take_id) REFERENCES registered_takes (take_id) DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE take_audio_repairs (
    position INTEGER PRIMARY KEY,
    take_id TEXT NOT NULL,
    revision TEXT NOT NULL,
    parent_revision TEXT NOT NULL CHECK (parent_revision <> revision),
    duration_ms INTEGER NOT NULL CHECK (duration_ms > 0),
    join_cues_ms TEXT NOT NULL,
    UNIQUE (take_id, revision),
    FOREIGN KEY (take_id, revision) REFERENCES take_audio_revisions (take_id, revision),
    FOREIGN KEY (take_id, parent_revision) REFERENCES take_audio_revisions (take_id, revision)
);

CREATE TABLE take_registration_order (
    position INTEGER PRIMARY KEY,
    take_id TEXT NOT NULL UNIQUE REFERENCES registered_takes (take_id) ON DELETE CASCADE
);

CREATE TRIGGER order_registered_take AFTER INSERT ON registered_takes
BEGIN
    INSERT INTO take_registration_order (take_id) VALUES (NEW.take_id);
END;

-- One recording limit per workspace. A null limit leaves storage unrestricted.
CREATE TABLE workspace_recording_limit (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    limit_bytes INTEGER CHECK (typeof(limit_bytes) = 'integer' AND limit_bytes >= 0
                               OR limit_bytes IS NULL)
);

INSERT INTO workspace_recording_limit (singleton) VALUES (1);

-- Blind reviews retain their evidence independently of take lookup.
CREATE TABLE "take_reviews" (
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
    created_at TEXT NOT NULL,
    automatic INTEGER NOT NULL DEFAULT 0 CHECK (automatic IN (0, 1))
);

CREATE UNIQUE INDEX one_automatic_review_per_original
    ON take_reviews (take_id, audio_revision) WHERE automatic = 1;

CREATE INDEX take_reviews_revision_history
    ON take_reviews (take_id, audio_revision, created_at DESC, review_id);

CREATE UNIQUE INDEX take_reviews_exact_evidence ON take_reviews (
    review_id, take_id, audio_revision, arrangement_id, arrangement_revision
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
    unresolved INTEGER NOT NULL DEFAULT 0 CHECK (unresolved IN (0, 1)),
    voices TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (review_id, position),
    CHECK (
        (start_ms IS NULL AND end_ms IS NULL AND precision IS NULL)
        OR (
            start_ms IS NOT NULL AND end_ms IS NOT NULL AND 0 <= start_ms AND start_ms < end_ms
            AND precision IS NOT NULL AND precision IN ('PRECISE', 'APPROXIMATE', 'INFERRED')
        )
    )
);

CREATE TABLE "take_review_finding_words" (
    review_id TEXT NOT NULL,
    finding_position INTEGER NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    text TEXT NOT NULL,
    source_word_index INTEGER CHECK (source_word_index >= 0),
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

-- Rubric judgments bind any cited blind review to the exact performance.
CREATE TABLE producer_rubrics (
    rubric_name TEXT NOT NULL,
    rubric_revision TEXT NOT NULL,
    criteria TEXT NOT NULL,
    PRIMARY KEY (rubric_name, rubric_revision)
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

-- The list is saved before its members. The keeper must be one of them at commit.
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

CREATE TABLE saved_finalists (
    list_id TEXT NOT NULL REFERENCES saved_finalist_lists (list_id),
    position INTEGER NOT NULL CHECK (position >= 0),
    review_id TEXT NOT NULL REFERENCES rubric_reviews (review_id),
    PRIMARY KEY (list_id, position),
    UNIQUE (list_id, review_id)
);

CREATE INDEX saved_finalist_list_passage ON saved_finalist_lists (
    plan_id, plan_revision, edition, source_start, source_stop, position DESC
);

-- Update passage activity in the transaction that records each decision.
CREATE TABLE passage_activity (
    position INTEGER PRIMARY KEY AUTOINCREMENT,
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    UNIQUE (plan_id, plan_revision),
    FOREIGN KEY (plan_id, plan_revision)
        REFERENCES passage_plans (plan_id, plan_revision) ON DELETE CASCADE
);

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

CREATE TRIGGER track_new_passage_plan AFTER INSERT ON passage_plans
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    VALUES (NEW.plan_id, NEW.plan_revision);
END;

CREATE TRIGGER track_passage_arrangement AFTER INSERT ON approved_arrangements
BEGIN
    INSERT INTO passage_activity (plan_id, plan_revision)
    SELECT plan_id, plan_revision FROM arrangement_revisions
    WHERE arrangement_id = NEW.arrangement_id AND revision = NEW.revision
    ON CONFLICT (plan_id, plan_revision)
    DO UPDATE SET position = excluded.position;
END;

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

-- A production run owns the history of reservations. USD columns store billionths.
-- Derive totals from the ledger so individual entries alone need to fit signed 64-bit integers.
CREATE TABLE production_runs (
    run_id TEXT PRIMARY KEY NOT NULL,
    budget_billionths INTEGER NOT NULL CHECK (budget_billionths >= 0),
    attempts_per_song INTEGER NOT NULL CHECK (attempts_per_song >= 0),
    repairs_per_take INTEGER NOT NULL CHECK (repairs_per_take >= 0)
) STRICT;

CREATE TABLE paid_operations (
    position INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES production_runs (run_id),
    operation_id TEXT NOT NULL,
    price_billionths INTEGER NOT NULL CHECK (price_billionths >= 0),
    price_basis TEXT NOT NULL CHECK (price_basis IN ('maximum', 'estimate')),
    status TEXT NOT NULL DEFAULT 'RESERVED' CHECK (status IN ('RESERVED', 'UNCERTAIN', 'ACCEPTED', 'SETTLED', 'REJECTED')),
    job_id TEXT,
    charge_billionths INTEGER CHECK (charge_billionths >= 0 AND (price_basis = 'estimate' OR charge_billionths <= price_billionths)),
    disputed_charge_billionths INTEGER CHECK (disputed_charge_billionths >= 0),
    kind TEXT NOT NULL CHECK (kind IN ('generation', 'artist', 'listening', 'region_repair')),
    plan_id TEXT,
    plan_revision TEXT,
    edition TEXT,
    source_start INTEGER CHECK (source_start >= 0),
    source_stop INTEGER CHECK (source_stop > source_start),
    choices INTEGER CHECK (choices > 0),
    take_id TEXT,
    audio_revision TEXT,
    CHECK ((kind = 'generation') = (plan_id IS NOT NULL)),
    CHECK ((kind = 'generation') = (plan_revision IS NOT NULL)),
    CHECK ((kind = 'generation') = (edition IS NOT NULL)),
    CHECK ((kind = 'generation') = (source_start IS NOT NULL)),
    CHECK ((kind = 'generation') = (source_stop IS NOT NULL)),
    CHECK ((kind = 'generation') = (choices IS NOT NULL)),
    CHECK ((kind IN ('listening', 'region_repair')) = (take_id IS NOT NULL)),
    CHECK ((kind IN ('listening', 'region_repair')) = (audio_revision IS NOT NULL)),
    CHECK (disputed_charge_billionths IS NULL OR job_id IS NOT NULL),
    CHECK (job_id IS NULL OR status IN ('ACCEPTED', 'SETTLED')),
    CHECK ((status = 'SETTLED') = (charge_billionths IS NOT NULL)),
    UNIQUE (run_id, operation_id)
) STRICT;

-- A plan resumes the same production run across songs and approvals.
CREATE TABLE plan_runs (
    plan_id TEXT NOT NULL,
    plan_revision TEXT NOT NULL,
    run_id TEXT NOT NULL UNIQUE REFERENCES production_runs (run_id),
    PRIMARY KEY (plan_id, plan_revision),
    FOREIGN KEY (plan_id, plan_revision)
        REFERENCES passage_plans (plan_id, plan_revision) ON DELETE CASCADE
) STRICT;

-- The operation names the song. Its input survives later arrangement approvals.
CREATE TABLE generation_requests (
    objective_id TEXT REFERENCES production_objectives (objective_id) ON DELETE CASCADE,
    run_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    arrangement_id TEXT NOT NULL,
    arrangement_revision TEXT NOT NULL,
    provider TEXT NOT NULL,
    generator TEXT NOT NULL,
    model TEXT,
    lyrics TEXT NOT NULL,
    prompt TEXT,
    settings TEXT NOT NULL,
    lead_vocal TEXT,
    check_after REAL NOT NULL DEFAULT 0,
    check_failures INTEGER NOT NULL DEFAULT 0,
    automatic_review INTEGER NOT NULL DEFAULT 0 CHECK (automatic_review IN (0, 1)),
    automatic_check INTEGER NOT NULL DEFAULT 1 CHECK (automatic_check IN (0, 1)),
    delivery_loss TEXT CHECK (length(trim(delivery_loss)) > 0),
    results_known INTEGER NOT NULL DEFAULT 0 CHECK (results_known IN (0, 1)),
    CHECK (delivery_loss IS NULL OR results_known = 0),
    PRIMARY KEY (run_id, operation_id),
    FOREIGN KEY (run_id, operation_id) REFERENCES paid_operations (run_id, operation_id),
    FOREIGN KEY (arrangement_id, arrangement_revision)
        REFERENCES approved_arrangements (arrangement_id, revision) ON DELETE CASCADE
) STRICT;

-- The first commission preserves the exact input, count and basis. A discount
-- changes its admitted price, never the producer's per-request ceiling.
CREATE TABLE production_delegations (
    objective_id TEXT PRIMARY KEY REFERENCES production_objectives (objective_id) ON DELETE CASCADE,
    run_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    ceiling_billionths INTEGER NOT NULL CHECK (ceiling_billionths >= 0),
    last_intervention TEXT CHECK (last_intervention IN ('pause', 'resume', 'stop')),
    FOREIGN KEY (run_id, operation_id)
        REFERENCES generation_requests (run_id, operation_id) ON DELETE CASCADE
) STRICT;

-- A known result can await retrieval even after the charge is settled.
CREATE TABLE generation_results (
    position INTEGER PRIMARY KEY,
    run_id TEXT NOT NULL,
    operation_id TEXT NOT NULL,
    result_id TEXT NOT NULL,
    take_id TEXT UNIQUE REFERENCES registered_takes (take_id),
    unavailable TEXT CHECK (length(trim(unavailable)) > 0),
    CHECK (take_id IS NULL OR unavailable IS NULL),
    UNIQUE (run_id, operation_id, result_id),
    FOREIGN KEY (run_id, operation_id)
        REFERENCES generation_requests (run_id, operation_id) ON DELETE CASCADE
) STRICT;

-- Registration creates the obligation without a separate scheduling write.
CREATE VIEW pending_original_reviews AS
SELECT take.take_id, take.audio_revision, take.arrangement_id,
       take.arrangement_revision, result.position
FROM generation_results AS result
JOIN generation_requests AS request USING (run_id, operation_id)
JOIN registered_takes AS take USING (take_id)
WHERE request.automatic_review = 1 AND NOT EXISTS (
    SELECT 1 FROM take_reviews AS review
    WHERE review.take_id = take.take_id AND review.audio_revision = take.audio_revision
      AND review.automatic = 1
);

-- Every deletion path retires the result. A later status check cannot restore it.
CREATE TRIGGER retire_deleted_performance BEFORE DELETE ON registered_takes
BEGIN
    UPDATE generation_results SET take_id = NULL, unavailable = 'Take deleted.'
    WHERE take_id = OLD.take_id;
END;

CREATE TABLE workspace_generator (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    provider TEXT NOT NULL,
    generator TEXT NOT NULL,
    model TEXT
);
