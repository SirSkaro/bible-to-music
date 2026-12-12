CREATE TABLE workspace_recording_limit (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    limit_bytes INTEGER CHECK (typeof(limit_bytes) = 'integer' AND limit_bytes >= 0
                               OR limit_bytes IS NULL)
);

INSERT INTO workspace_recording_limit (singleton) VALUES (1);
