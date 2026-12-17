import json
import time

from fastapi import FastAPI, Query
from fastapi.responses import HTMLResponse
from databricks.sdk import WorkspaceClient

app = FastAPI(title="Demo FastAPI Databricks App")


def get_warehouse_id() -> str:
    """Pick the first available SQL warehouse for demo queries."""
    w = WorkspaceClient()
    for wh in w.warehouses.list():
        if wh.state == "RUNNING":
            return wh.id
    warehouses = list(w.warehouses.list())
    if not warehouses:
        raise RuntimeError("No SQL warehouse available")
    return warehouses[0].id


@app.get("/", response_class=HTMLResponse)
def root(
    limit: int = Query(10, ge=1, le=100),
    max_fare: float = Query(None, ge=0, description="Maximum fare amount (USD)"),
):
    data = trips(limit=limit, max_fare=max_fare)

    headers = data["rows"][0].keys()
    
    header_cells = "".join(f"<th>{h}</th>" for h in headers)
    body_rows = "".join(
        "<tr>" + "".join(f"<td>{v}</td>" for v in row.values()) + "</tr>"
        for row in data["rows"]
    )
    
    table_html = f"""
    <style>
        tbody tr:nth-child(even) {{ background: #f2f6fa; }}
        tbody tr:hover {{ background: #dceaf5; }}
    </style>
    <h2>{limit} recent trips from samples.nyctaxi.trips</h2>
    <table border="1" cellpadding="6" style="border-collapse: collapse; font-size: 14px;">
        <thead style="background: #f0f0f0;"><tr>{header_cells}</tr></thead>
        <tbody>{body_rows}</tbody>
    </table>
    """
    

    points = [
        {"x": float(row["trip_distance"]), "y": float(row["fare_amount"])}
        for row in data["rows"]
    ]

    '''
      <ul>
        <li><a href="/health">/health</a> — health check</li>
        <li><a href="/api/trips">/api/trips</a> — sample rows from samples.nyctaxi.trips</li>
        <li><a href="/docs">/docs</a> — interactive API docs (Swagger UI)</li>
      </ul>
    '''

    return f"""
    <html>
      <head><title>Demo FastAPI Databricks App</title></head>
      <body style="font-family: sans-serif; max-width: 640px; margin: 3rem auto;">
        <h1>DEMO Databricks Apps</h1>
        <p>This demo app is built with FastAPI and deployed on Databricks Apps</p>
        

        <form method="get" action="/" style="margin-top: 2rem;">
          <label for="limit">Number of rows:</label>
          <input type="number" id="limit" name="limit" min="1" max="100" value="{limit}" style="margin: 0 0.5rem;">
          <label for="max_fare" style="margin-left: 1rem;">Max fare ($):</label>
          <input type="number" id="max_fare" name="max_fare" min="0" step="0.5" value="{max_fare if max_fare is not None else ''}" style="margin: 0 0.5rem;">
          <button type="submit">Show</button>
        </form>

      <h2 style="margin-top: 2.5rem;">Fare amount vs trip distance</h2>
        <div style="max-width: 640px; height: 400px;"><canvas id="fareChart"></canvas></div>
        <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
        <script>
          const points = {json.dumps(points)};
          new Chart(document.getElementById('fareChart'), {{
            type: 'scatter',
            data: {{datasets: [{{label: 'Trips', data: points, pointRadius: 3, backgroundColor: '#1f77b4'}}]}},
            options: {{
              responsive: true,
              maintainAspectRatio: false,
              scales: {{
                x: {{title: {{display: true, text: 'Trip distance (miles)'}}}},
                y: {{title: {{display: true, text: 'Fare amount (USD)'}}}}
              }}
            }}
          }});
        </script>

        {table_html}
        
      </body>
    </html>
    """


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/trips")
def trips(limit: int = Query(10, ge=1, le=100), max_fare: float = Query(None, ge=0)):
    """Return up to `limit` rows (default 10, max 100) from the NYC taxi sample table, optionally capped at `max_fare`."""
    try:
        w = WorkspaceClient()
        warehouse_id = get_warehouse_id()
        result = w.statement_execution.execute_statement(
            statement=f"""
            SELECT 
                DATE_FORMAT(tpep_pickup_datetime, 'yyyy-MM-dd HH:mm:ss') AS tpep_pickup_datetime, 
                DATE_FORMAT(tpep_dropoff_datetime, 'yyyy-MM-dd HH:mm:ss') AS tpep_dropoff_datetime, 
                trip_distance, 
                fare_amount, 
                pickup_zip, 
                dropoff_zip 
            FROM 
                samples.nyctaxi.trips 
            {'WHERE fare_amount <= ' + str(max_fare) if max_fare is not None else ''}
            ORDER BY 
                tpep_pickup_datetime DESC
            LIMIT {limit}
            """,
            warehouse_id=warehouse_id,
            wait_timeout="30s",
        )
        
        columns = [c.name for c in result.manifest.schema.columns]
        rows = [
            {col: value for col, value in zip(columns, row)}
            for row in (result.result.data_array or [])
        ]
        return {"table": "samples.nyctaxi.trips", "limit": limit, "max_fare": max_fare, "rows": rows}
    except Exception as e:
        return {"error": str(e), "hint": "Check that samples.nyctaxi.trips exists and you have access."}
