CREATE OR REPLACE VIEW diffmm_porto.trip_map AS
SELECT p.split, p.trip_id, 'GPS point + matched road' AS type,
       ST_Collect(e.geometry, p.geometry) AS geom,
       p.matched_edge_id, p.point_no, p.recorded_at,
       p.latitude, p.longitude
FROM diffmm_porto.gps_points p
JOIN diffmm_porto.edges e ON e.edge_id = p.matched_edge_id;
