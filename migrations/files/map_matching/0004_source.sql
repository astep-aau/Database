ALTER TABLE map_matching.matched_trajectories
    ADD COLUMN IF NOT EXISTS source text NOT NULL DEFAULT 'beijing'
    CHECK (source IN ('beijing', 'porto'));

-- Rows that were saved from Porto before this column existed
UPDATE map_matching.matched_trajectories
SET source = 'porto'
WHERE starts_with(dataset, 'porto_');

COMMENT ON COLUMN map_matching.matched_trajectories.source IS
  'Which road network and dataset the ids refer to: beijing (osm_edges/osm_nodes) or porto (diffmm_porto.edges/nodes).';
COMMENT ON COLUMN map_matching.matched_trajectories.road_points IS
  'Matched edge ids in driving order, e.g. [52811, 52812]. NULL when status = failed. No times or speeds.';