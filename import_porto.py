import sys
import zipfile
from datetime import UTC, datetime
from itertools import batched

import geopandas as gpd
from shapely.geometry import LineString, Point

from database import get_engine, insert_rows
from download_data import download_porto

NETWORK = (5330, 11_491)  # Nodes and edges.

# Trips and GPS points in each file.
TRAJECTORIES = {
    "train": (405_374, 11_649_692),
    "valid": (304_031, 8_742_477),
    "test": (304_032, 8_743_356),
}


def is_complete(db):
    if not db.exec_driver_sql("SELECT to_regclass('diffmm_porto.gps_points')").scalar():
        raise RuntimeError("Run the database migrations before importing Porto")

    network = db.exec_driver_sql(
        "SELECT (SELECT count(*) FROM diffmm_porto.nodes), (SELECT count(*) FROM diffmm_porto.edges)"
    ).one()
    if network != NETWORK:
        return False

    totals = db.exec_driver_sql("""
        SELECT split, count(DISTINCT trip_id), count(*)
        FROM diffmm_porto.gps_points
        GROUP BY split
    """)
    return {split: (trips, points) for split, trips, points in totals} == TRAJECTORIES


def read_rows(archive, filename):
    with archive.open(f"porto/{filename}") as file:
        for line in file:
            fields = line.split()
            if fields:
                yield fields


def insert_nodes(db, archive):
    print("Inserting nodes...")
    rows = []
    for node_id, lat, lon in read_rows(archive, "roadnetwork/nodeOSM.txt"):
        rows.append((int(node_id), Point(float(lon), float(lat))))

    nodes = gpd.GeoDataFrame(rows, columns=["node_id", "geometry"], geometry="geometry", crs=4326)
    nodes.to_postgis("nodes", db, schema="diffmm_porto", if_exists="append", index=False)


def insert_edges(db, archive):
    print("Inserting edges...")
    rows = []
    for edge_id, start, end, size, *coords in read_rows(archive, "roadnetwork/edgeOSM.txt"):
        if len(coords) != 2 * int(size):
            raise ValueError(f"Wrong coordinate count for edge {edge_id}")

        # Porto stores latitude first. PostGIS expects longitude first.
        points = [(float(lon), float(lat)) for lat, lon in batched(coords, 2)]
        rows.append((int(edge_id), int(start), int(end), LineString(points)))

    columns = ["edge_id", "from_node_id", "to_node_id", "geometry"]
    edges = gpd.GeoDataFrame(rows, columns=columns, geometry="geometry", crs=4326)
    edges.to_postgis("edges", db, schema="diffmm_porto", if_exists="append", index=False)


def read_points(archive, split):
    trip_id = 1
    point_no = 0

    for fields in read_rows(archive, f"traj_{split}.txt"):
        # A negative ID on its own line marks the end of a trip.
        if len(fields) == 1:
            if int(fields[0]) != -trip_id or point_no == 0:
                raise ValueError(f"Invalid end of {split} trip {trip_id}")
            trip_id += 1
            point_no = 0
            continue

        timestamp, lat, lon, edge_id = fields
        point_no += 1
        recorded_at = datetime.fromtimestamp(int(timestamp), UTC)
        yield split, trip_id, point_no, recorded_at, float(lat), float(lon), int(edge_id)

    if point_no:
        raise ValueError(f"Missing end of {split} trip {trip_id}")


def insert_trajectories(db, archive):
    print("Inserting trajectories...")
    query = """
        COPY diffmm_porto.gps_points
            (split, trip_id, point_no, recorded_at, latitude, longitude, matched_edge_id)
        FROM STDIN WITH CSV
    """
    with db.connection.cursor() as cursor:
        for split in TRAJECTORIES:
            print(f"  traj_{split}.txt")
            for batch in batched(read_points(archive, split), 5000):
                insert_rows(cursor, query, batch)


def main(path=None):
    engine = get_engine()
    with engine.begin() as db:
        db.exec_driver_sql("SELECT pg_advisory_xact_lock(hashtext('diffmm_porto'))")
        if is_complete(db):
            print("Porto already imported.")
            return

        if path is None:
            path = download_porto()

        with zipfile.ZipFile(path) as archive:
            db.exec_driver_sql("TRUNCATE diffmm_porto.gps_points, diffmm_porto.edges, diffmm_porto.nodes")
            insert_nodes(db, archive)
            insert_edges(db, archive)
            insert_trajectories(db, archive)

        if not is_complete(db):
            raise ValueError("Porto counts do not match the release")

    print("Done")


if __name__ == "__main__":
    main(*sys.argv[1:])
