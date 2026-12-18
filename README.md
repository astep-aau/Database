# aSTEP Data!

#### Browse the deployed database

SSH into the server. Replace `YOUR_LOGIN` with your AAU username:

```bash
ssh YOUR_LOGIN@student.aau.dk@cs-astep02.srv.aau.dk
```

Choose either option to open a shell in the Postgres container:

**Option 1: K9s**

```bash
k9s -n main
```

Select the pod whose name starts with `dataset-postgres-`, then press `s` to open its shell.

**Option 2: kubectl**

First, list deployments across all namespaces:

```bash
sudo k3s kubectl get deployments -A
```

Find `dataset-postgres` in the `main` namespace, then open its shell:

```bash
sudo k3s kubectl -n main exec -it deploy/dataset-postgres -- sh
```

**Once inside the container**, open PostgreSQL:

```bash
psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"
```

The username and database name are already set inside the container. When you see the `astep_db=#` prompt, try:

- `\dn` — list schemas
- `\dt diffmm_porto.*` — list tables in the Porto schema

## Env stuff

### Must do

```bash
cp .env.example .env
```

### Nice to do (mostly if you want nice syntax sugar)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip3 install -r requirements.txt
```

## Setup

For now it is running in Docker.
Make sure you have the latest Docker version and compose plugin.
btw if you find Docker slow, i would suggest using a different runtime like Colima.
Also, we might modify these scripts, when this is deployed with Kubernetes (it's not right now).

### Wanna setup everything

This sets up the database, runs migrations, downloads the [v1.0.0 release](https://github.com/astep-aau/data/releases/tag/v1.0.0), and imports it into PostGIS. Allow at least 6 GB of disk space for the downloads, plus space for the extracted map and database.

```bash
docker compose up -d --build
```

### Just setup db?

```bash
docker compose up -d --build db
```

### Run migrations

```bash
docker compose run --rm --build migrate
```

Migrations are tracked in `schema_migrations` by their path relative to `migrations/files/`, so each file runs once.
Fresh databases start at `0002_dataset_tables.sql`. Existing databases keep their earlier migration records and any tables created by the retired examples.

- **Shared migrations** go directly in `migrations/files/` (e.g. `0002_dataset_tables.sql`). They run first, in filename order.
- **Task-specific migrations** go in `migrations/files/<task>/`, a folder named after the subject or task (e.g. `attribute_prediction`), numbered from `0001` within the folder. They create their objects in a schema with the same name as the folder. Task folders run after the shared files, alphabetically.

`0002_dataset_tables.sql` creates the dataset tables (`osm_nodes`, `osm_edges`, `trajectories`) and the `trajectory_lines` view. The importer only loads rows into them, so task-specific migrations can safely build views and foreign keys on them (`osm_nodes.osmid` and `osm_edges.fid` are primary keys). Migrations always run before the import.

`0003_porto_tables.sql` creates the `diffmm_porto` tables and `trip_map` view. It keeps existing Porto rows. Running migrations alone does not download the dataset.

### Just get data?

```bash
docker compose up -d --build get-data
```

The importer fills `osm_nodes`, `osm_edges`, and `trajectories` (created by the migrations, together with the `trajectory_lines` view). The trajectory table stores `taxi_id` from CSV column 1 and `trajectory_id` from CSV column 2. `trajectory_lines` creates one road-following PostGIS line per trip when queried. Use `dataset = 'traj_train_100'` when viewing the complete training data because the smaller training files overlap.

The importer first checks the road network and trip counts for each file against the known Beijing release counts. If they match, it skips the import without reading or downloading any files. Otherwise it verifies the cached files in the `dataset` Docker volume, downloads missing or invalid files, and extracts the map into `bj_data/map/`. It updates nodes and edges in place and reloads trajectories in one transaction. If the import fails or the final counts do not match, the previous data is restored.

### Import DiffMM Porto locally

```bash
docker compose run --rm --build get-porto
```

Compose starts the database and runs migrations before importing. If the road network, trip and GPS point counts match the full release, the importer skips the download. Otherwise it checks the SHA-256 checksum of `porto_data/porto.zip` and downloads [porto.zip](https://github.com/astep-aau/Database/releases/tag/porto-v1.0.0) only if the file is missing or invalid. Compose keeps the verified ZIP in the `porto_data` volume for offline reimports.

The importer replaces the Porto road network and all 1,013,437 trips in one transaction. If the import fails or the final counts do not match, the previous data is restored.

To use a local ZIP without downloading anything, [run migrations](#run-migrations) first, then run `python import_porto.py ~/Downloads/porto.zip` with Python 3.12+ and the project dependencies. The importer reads the `porto/` folder directly inside the ZIP.

- `diffmm_porto.nodes` and `diffmm_porto.edges` contain the Porto road network and geometries.
- `diffmm_porto.gps_points` contains the recorded GPS coordinates and the published `matched_edge_id` for each point. Trip IDs are local to each split. Use `(split, trip_id)` and sort by `point_no` to retrieve one trip.

`diffmm_porto.trip_map` contains all three splits. Each row shows the raw `latitude` and `longitude`, the `matched_edge_id`, and both shapes together in `geom`: the recorded GPS dot and the full matched road segment.

In pgAdmin, open **Schemas → diffmm_porto → Views → trip_map**. Choose **View/Edit Data → Filtered Rows**, filter by `split` and `trip_id` (for example, `split = 'test' AND trip_id = 1`), then click the map icon on `geom`. Filter first so pgAdmin doesn't try to load the full dataset at once.

This import is opt-in in local Compose. The deployed workflow imports Porto automatically. The webapp API and training scripts still use Beijing.

### Kubernetes deployment

Pushes to `main` build the importer and migration images, deploy the PostGIS database, and run migrations and the import Job in the `main` namespace. The cluster must have the existing `postgres-secret`, access to the GHCR image, enough disk space, and a self-hosted runner with a valid kubeconfig and permission to manage these resources. The PVC requests 100 GiB; the import Job uses up to 10 GiB of temporary download storage. A completed Job prevents re-imports; a failed Job is replaced on the next deployment.

Monitor the Beijing import with `kubectl logs -f job/dataset-import -n main`. If it fails, the next deployment retries the Beijing import.

The deploy workflow also runs a separate `dataset-porto-<run-id>-<attempt>` Job. It uses the same database and secret as Beijing but only writes to `diffmm_porto`. Failures roll back the import; rerun the workflow to retry. Check the workflow logs or use `kubectl logs -n main job/dataset-porto-<run-id>-<attempt>` before the job expires after one day.

### Wanna watch?

```bash
docker compose logs -f
```
