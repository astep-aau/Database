"""Import the published DiffMM Porto subset into its own PostGIS schema."""

import csv
from datetime import datetime, timezone
import os
from pathlib import Path
from shutil import copyfileobj
from tempfile import TemporaryDirectory, TemporaryFile
from urllib.request import urlopen

import psycopg2


SOURCE = (
    "https://raw.githubusercontent.com/decisionintelligence/DiffMM/"
    "2d5f2a3940a450290e8c497f14f84677782de5a7/data/porto"
)
SPLITS = {"train": (16000, 455764), "valid": (10000, 288269), "test": (10000, 287008)}
NETWORK_COUNTS = (5330, 11491)  # nodes, edges in the pinned source
SCHEMA = """
CREATE SCHEMA diffmm_porto;
CREATE TABLE diffmm_porto.nodes (
    node_id integer PRIMARY KEY,
    geometry geometry(Point, 4326) NOT NULL
);
CREATE TABLE diffmm_porto.edges (
    edge_id integer PRIMARY KEY,
    from_node_id integer NOT NULL REFERENCES diffmm_porto.nodes,
    to_node_id integer NOT NULL REFERENCES diffmm_porto.nodes,
    geometry geometry(LineString, 4326) NOT NULL
);
CREATE TABLE diffmm_porto.gps_points (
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
"""


def copy_rows(cursor, table, columns, rows):
    with TemporaryFile(mode="w+", encoding="utf-8", newline="") as file:
        csv.writer(file, lineterminator="\n").writerows(rows)
        file.seek(0)
        cursor.copy_expert(f"COPY diffmm_porto.{table} ({columns}) FROM STDIN WITH (FORMAT csv)", file)


def nodes(path):
    with path.open() as file:
        for line in file:
            node, lat, lng = line.split()
            yield int(node), f"SRID=4326;POINT({float(lng)} {float(lat)})"


def edges(path):
    with path.open() as file:
        for line in file:
            edge, start, end, count, *coords = line.split()
            if len(coords) != 2 * int(count):
                raise ValueError(f"Unexpected geometry count for Porto edge {edge}")
            wkt = ",".join(f"{float(lng)} {float(lat)}" for lat, lng in zip(coords[::2], coords[1::2]))
            yield int(edge), int(start), int(end), f"SRID=4326;LINESTRING({wkt})"


def points(path, split):
    trip_id = 1
    pending = []
    total = 0
    with path.open() as file:
        for line in file:
            fields = line.split()
            if not fields:
                continue
            if len(fields) == 1:
                if int(fields[0]) != -trip_id or not pending:
                    raise ValueError(f"Unexpected trip delimiter in {path}: {fields[0]}")
                yield from pending
                total += len(pending)
                pending.clear()
                trip_id += 1
                continue
            timestamp, lat, lng, edge = fields
            recorded_at = datetime.fromtimestamp(int(timestamp), timezone.utc).isoformat()
            pending.append((split, trip_id, len(pending) + 1, recorded_at, float(lat), float(lng), int(edge)))
    expected_trips, expected_points = SPLITS[split]
    if pending or trip_id - 1 != expected_trips or total != expected_points:
        raise ValueError(f"Unexpected trip or point count in {path}")
    print(f"{split}: {trip_id - 1:,} trips, {total:,} GPS points", flush=True)


def load_porto(cursor):
    with TemporaryDirectory(prefix="diffmm-porto-") as directory:
        root = Path(directory)
        for name in ("roadnetwork/nodeOSM.txt", "roadnetwork/edgeOSM.txt", *(f"traj_{s}.txt" for s in SPLITS)):
            print(f"Downloading {name}", flush=True)
            with urlopen(f"{SOURCE}/{name}", timeout=60) as response, (root / Path(name).name).open("wb") as file:
                copyfileobj(response, file)

        cursor.execute(SCHEMA)
        copy_rows(cursor, "nodes", "node_id, geometry", nodes(root / "nodeOSM.txt"))
        copy_rows(cursor, "edges", "edge_id, from_node_id, to_node_id, geometry", edges(root / "edgeOSM.txt"))
        for split in SPLITS:
            copy_rows(
                cursor, "gps_points", "split, trip_id, point_no, recorded_at, latitude, longitude, matched_edge_id",
                points(root / f"traj_{split}.txt", split),
            )


def import_porto(connection):
    # Hold the lock through commit so concurrent jobs can't both create the schema.
    with connection, connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtext('diffmm_porto'))")
        cursor.execute("SELECT to_regnamespace('diffmm_porto') IS NOT NULL")
        already_exists = cursor.fetchone()[0]
        if not already_exists:
            load_porto(cursor)

        # Accept a complete schema from the earlier manual importer, but do not
        # silently accept partial data or overwrite it on retries.
        cursor.execute("SELECT (SELECT count(*) FROM diffmm_porto.nodes), (SELECT count(*) FROM diffmm_porto.edges)")
        if cursor.fetchone() != NETWORK_COUNTS:
            raise ValueError("Unexpected Porto road network counts in diffmm_porto; no changes committed")
        cursor.execute("SELECT split, count(DISTINCT trip_id), count(*) FROM diffmm_porto.gps_points GROUP BY split")
        if {split: (trips, rows) for split, trips, rows in cursor} != SPLITS:
            raise ValueError("Unexpected Porto counts in diffmm_porto; no changes committed")
        cursor.execute(Path(__file__).with_name("porto_trip_points.sql").read_text())
    print("Porto already imported; trip_map is up to date." if already_exists else "Porto import complete.", flush=True)


def main():
    connection = psycopg2.connect(
        host=os.environ["POSTGRES_HOST"],
        dbname=os.environ["POSTGRES_DB"],
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        connect_timeout=10,
    )
    try:
        import_porto(connection)
    finally:
        connection.close()


if __name__ == "__main__":
    main()
