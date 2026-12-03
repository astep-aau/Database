ALTER TABLE map_matching.matched_trajectories
    ADD COLUMN IF NOT EXISTS origin_node_id bigint,
    ADD COLUMN IF NOT EXISTS destination_node_id bigint;

CREATE INDEX IF NOT EXISTS matched_trajectories_origin_destination_idx
    ON map_matching.matched_trajectories (origin_node_id, destination_node_id);