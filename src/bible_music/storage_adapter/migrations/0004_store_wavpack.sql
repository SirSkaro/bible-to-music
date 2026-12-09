ALTER TABLE take_audio_revisions
    ADD COLUMN encoding TEXT NOT NULL DEFAULT 'WAV' CHECK (encoding IN ('WAV', 'WAVPACK'));
