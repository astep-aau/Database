import ast
import csv
import json
from itertools import batched

import geopandas as gpd

from database import get_engine, insert_rows
from download_data import BEIJING_DIR, download_beijing

NETWORK = (125_558, 311_769)  # Nodes and edges.

# Trips in each file.
TRAJECTORIES = {
    "traj_train_20": 372_102,
    "traj_train_40": 744_204,
    "traj_train_60": 1_116_306,
    "traj_train_80": 1_488_408,
    "traj_train_100": 1_860_507,
    "traj_valid": 620_169,
    "traj_test": 620_169,
}


def is_complete(db):
    if not db.exec_driver_sql("SELECT to_regclass('public.trajectories')").scalar():
        raise RuntimeError("Run the database migrations before importing Beijing")

    network = db.exec_driver_sql(
        "SELECT (SELECT count(*) FROM public.osm_nodes), (SELECT count(*) FROM public.osm_edges)"
    ).one()
    if network != NETWORK:
        return False

    totals = db.exec_driver_sql("""
        SELECT dataset, count(*)
        FROM public.trajectories
        GROUP BY dataset
    """)
    return {dataset: count for dataset, count in totals} == TRAJECTORIES


def update_map(db, frame, table, key):
    # Other tables reference these roads, so update them in place instead of replacing the tables.
    staging = f"_staging_{table}"
    frame.to_postgis(staging, db, schema="public", index=False)

    columns = ", ".join(f'"{name}"' for name in frame.columns)
    updates = ", ".join(f'"{name}" = EXCLUDED."{name}"' for name in frame.columns if name != key)

    db.exec_driver_sql(f"""
        INSERT INTO public.{table} ({columns})
        SELECT {columns} FROM public.{staging}
        ON CONFLICT ({key}) DO UPDATE SET {updates}
    """)
    db.exec_driver_sql(f"""
        DELETE FROM public.{table} AS old
        WHERE NOT EXISTS (SELECT 1 FROM public.{staging} AS new WHERE new.{key} = old.{key})
    """)
    db.exec_driver_sql(f"DROP TABLE public.{staging}")


def insert_nodes(db):
    print("Inserting nodes...")
    nodes = gpd.read_file(BEIJING_DIR / "map/nodes.shp")
    update_map(db, nodes, "osm_nodes", "osmid")


def insert_edges(db):
    print("Inserting edges...")
    edges = gpd.read_file(BEIJING_DIR / "map/edges.shp")
    update_map(db, edges, "osm_edges", "fid")


def read_trips(dataset):
    with (BEIJING_DIR / f"{dataset}.csv").open(newline="") as file:
        for taxi_id, trip_id, gps, road, *_ in csv.reader(file):
            gps_points = json.dumps(ast.literal_eval(gps))
            road_points = json.dumps(ast.literal_eval(road))
            yield dataset, taxi_id, trip_id, gps_points, road_points


def insert_trajectories(db):
    print("Inserting trajectories...")
    query = """
        COPY public.trajectories (dataset, taxi_id, trajectory_id, gps_points, road_points)
        FROM STDIN WITH CSV
    """
    with db.connection.cursor() as cursor:
        for dataset in TRAJECTORIES:
            print(f"  {dataset}.csv")
            for batch in batched(read_trips(dataset), 5000):
                insert_rows(cursor, query, batch)


def main():
    engine = get_engine()
    with engine.begin() as db:
        db.exec_driver_sql("SELECT pg_advisory_xact_lock(hashtext('beijing'))")
        if is_complete(db):
            print("Beijing already imported.")
            return

        download_beijing()
        db.exec_driver_sql("TRUNCATE public.trajectories")
        insert_nodes(db)
        insert_edges(db)
        insert_trajectories(db)

        if not is_complete(db):
            raise ValueError("Beijing counts do not match the release")

    print("Done")


if __name__ == "__main__":
    main()
