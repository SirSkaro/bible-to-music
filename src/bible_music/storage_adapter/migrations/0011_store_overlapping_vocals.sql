ALTER TABLE arrangement_placements ADD COLUMN echo_of INTEGER;
ALTER TABLE arrangement_placements ADD COLUMN overlaps_with INTEGER;
ALTER TABLE take_review_findings ADD COLUMN voices TEXT NOT NULL DEFAULT '[]';
