"""Creates the workspace, runs the ledger of three and a half years, writes the tables, and publishes the semantic model and the report. Safe to run again.

Run it from any Fabric notebook on a capacity:

    import requests
    exec(requests.get("https://raw.githubusercontent.com/isaactony/meridian-receivables/main/deploy/deploy.py").text)
    deploy()

Items are matched by name.
"""
import io
import sys
import tarfile
import tempfile
import time
from pathlib import Path

import requests

REPO = "isaactony/meridian-receivables"
WORKSPACE, LAKEHOUSE = "Meridian Receivables", "lh_receivables"
MODEL, REPORT = "Receivables Model", "Accounts Receivable"


def names(client, url):
    return {i["displayName"]: i["id"] for i in client.get(url).json()["value"]}


def finish(client, r, what):
    """Waits for a long-running Fabric call and raises with its message if it failed."""
    if r.status_code >= 300:
        raise RuntimeError(f"{what}: HTTP {r.status_code} {r.text[:1500]}")
    for _ in range(80):
        state = client.get(r.headers["Location"]).json() if r.status_code == 202 else {"status": "Succeeded"}
        if state.get("status") == "Failed":
            raise RuntimeError(f"{what}: {state.get('error')}")
        if state.get("status") == "Succeeded":
            return
        time.sleep(2)
    raise TimeoutError(what)


def ensure(client, url, name, body=None, extra=None):
    """Creates the item, or updates its definition when it exists already."""
    found = names(client, url).get(name)
    if found and body:
        finish(client, client.post(f"{url}/{found}/updateDefinition", json={"definition": body}), name)
    elif not found:
        finish(client, client.post(url, json={"displayName": name, **({"definition": body} if body else {}), **(extra or {})}), name)
    for _ in range(40):
        if name in names(client, url):
            return names(client, url)[name]
        time.sleep(2)
    raise TimeoutError(name)


def download(ref):
    r = requests.get(f"https://codeload.github.com/{REPO}/tar.gz/{ref}", timeout=60)
    r.raise_for_status()
    folder = tempfile.mkdtemp()
    with tarfile.open(fileobj=io.BytesIO(r.content)) as t:
        t.extractall(folder, filter="data")
    root = next(Path(folder).iterdir())
    for m in [m for m in sys.modules if m.split(".")[0] in ("sim", "receivables", "model", "report", "deploy")]:
        del sys.modules[m]
    sys.path.insert(0, str(root))
    return root


def make(folder):
    """Runs the ledger and the planning code, and writes every table to a local parquet file."""
    import shutil

    import pyarrow as pa
    import pyarrow.parquet as pq

    from receivables.tables import tables
    from sim.ledger import run
    shutil.rmtree(folder, ignore_errors=True)
    facts, _ = run()
    rows = {}
    for name, df in tables(facts).items():
        t = pa.Table.from_pandas(df, preserve_index=False)
        for i, f in enumerate(t.schema):
            if pa.types.is_timestamp(f.type):            # a plain date, because Direct Lake does not read timestamps without a time zone
                t = t.set_column(i, f.name, t.column(i).cast(pa.date32()))
        path = Path(folder) / name / "part0.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        pq.write_table(t, path)
        rows[name] = len(df)
    return rows


def load_tables(spark, folder, rows, lake):
    """Copies the files to the lakehouse and writes them as Delta tables, sorted so that Direct Lake reads them fast."""
    import notebookutils
    import pyarrow.parquet as pq
    stage = f"{lake}/Files/generated_{int(time.time())}"          # a new folder each time, because Spark remembers the columns of a path it has read before
    notebookutils.fs.cp(f"file:{folder}", stage, True)
    for name, n in rows.items():
        df = spark.read.parquet(f"{stage}/{name}")
        if name == "balance":
            df = df.repartitionByRange(2, "date").sortWithinPartitions("date", "band_id", "customer_id")
        else:
            df = df.coalesce(1)
        df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").option("parquet.vorder.enabled", "true").save(f"{lake}/Tables/{name}")
        loaded = spark.read.format("delta").load(f"{lake}/Tables/{name}")
        missing = set(pq.read_schema(f"{folder}/{name}/part0.parquet").names) - set(loaded.columns)
        if missing or loaded.count() != n:
            raise RuntimeError(f"{name}: {loaded.count()} rows loaded, {n} were made, columns missing: {sorted(missing)}")
    notebookutils.fs.rm(stage, True)


FOLDER = "/tmp/meridian_receivables"


def deploy(ref="main", data=True, report=True):
    import sempy.fabric as fabric
    client = fabric.FabricRestClient()
    download(ref)
    if WORKSPACE not in names(client, "/v1/workspaces"):
        capacity = client.get(f"/v1/workspaces/{fabric.get_workspace_id()}").json()["capacityId"]
        client.post("/v1/workspaces", json={"displayName": WORKSPACE, "capacityId": capacity})
    ws = ensure(client, "/v1/workspaces", WORKSPACE)
    base = f"/v1/workspaces/{ws}"
    lake = ensure(client, f"{base}/lakehouses", LAKEHOUSE)
    if data:
        rows = make(FOLDER)
        load_tables(spark, FOLDER, rows, f"abfss://{ws}@onelake.dfs.fabric.microsoft.com/{lake}")
        print(rows)
    from model.build import definition
    model = ensure(client, f"{base}/semanticModels", MODEL, definition(f"https://onelake.dfs.fabric.microsoft.com/{ws}/{lake}"))
    fabric.refresh_dataset(MODEL, workspace=ws)
    if not report:
        return {"workspace": ws, "model": model}
    from report.build import definition as pages
    return {"workspace": ws, "lakehouse": lake, "model": model, "report": ensure(client, f"{base}/reports", REPORT, pages(model))}
