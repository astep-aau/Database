-- Earlier versions of the importer created these tables directly.
CREATE SCHEMA IF NOT EXISTS diffmm_porto;

CREATE TABLE IF NOT EXISTS diffmm_porto.nodes (
    node_id integer PRIMARY KEY,
    geometry geometry(Point, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS diffmm_porto.edges (
    edge_id integer PRIMARY KEY,
    from_node_id integer NOT NULL REFERENCES diffmm_porto.nodes,
    to_node_id integer NOT NULL REFERENCES diffmm_porto.nodes,
    geometry geometry(LineString, 4326) NOT NULL
);

CREATE TABLE IF NOT EXISTS diffmm_porto.gps_points (
    split text NOT NULL CHECK (split IN ('train', 'valid', 'test')),
    trip_id integer NOT NULL,
    point_no integer NOT NULL,
    recorded_at timestamptz NOT NULL,
    latitude double precision NOT NULL CHECK (latitude BETWEEN -90 AND 90),
    longitude double precision NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    matched_edge_id integer NOT NULL REFERENCES diffmm_porto.edges,
    geometry geometry(Point, 4326) GENERATED ALWAYS AS
        (ST_SetSRID(ST_MakePoint(longitude, latitude), 4326)) STORED,
    PRIMARY KEY (split, trip_id, point_no)
);

CREATE OR REPLACE VIEW diffmm_porto.trip_map AS
SELECT p.split, p.trip_id, 'GPS point + matched road' AS type,
       ST_Collect(e.geometry, p.geometry) AS geom,
       p.matched_edge_id, p.point_no, p.recorded_at,
       p.latitude, p.longitude
FROM diffmm_porto.gps_points p
JOIN diffmm_porto.edges e ON e.edge_id = p.matched_edge_id;
