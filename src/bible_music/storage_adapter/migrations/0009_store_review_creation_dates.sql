ALTER TABLE take_reviews ADD COLUMN created_at TEXT;

CREATE INDEX take_reviews_revision_history
    ON take_reviews (take_id, audio_revision, created_at DESC, review_id);
