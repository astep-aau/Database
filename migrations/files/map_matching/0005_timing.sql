ALTER TABLE map_matching.matched_trajectories
    ADD COLUMN IF NOT EXISTS execution_time_ms     double precision NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS preprocessing_time_ms double precision NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS observation_count     integer          NOT NULL DEFAULT 0;

COMMENT ON COLUMN map_matching.matched_trajectories.execution_time_ms IS
  'Time spent matching this trajectory, in milliseconds.';
COMMENT ON COLUMN map_matching.matched_trajectories.preprocessing_time_ms IS
  'Run-level preprocessing cost (e.g. UBODT load) in milliseconds; set on the first trip of a run only, 0 on the rest.';
COMMENT ON COLUMN map_matching.matched_trajectories.observation_count IS
  'Number of GPS points in the input trajectory.';
