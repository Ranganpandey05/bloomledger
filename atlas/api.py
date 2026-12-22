"""Loopback API. Set ATLAS_DATA_DIR before startup for your own local CSVs."""

from functools import lru_cache
from os import getenv
from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from atlas.data import load, DATA
from atlas.engine import analyze, simulate

app = FastAPI(title="Stockroom Atlas", version="2.0")


@lru_cache(maxsize=1)
def source():
    root = Path(getenv("ATLAS_DATA_DIR", str(DATA)))
    return load(root / "daily.csv", root / "catalog.csv")


@app.get("/health")
def health():
    d, c = source()
    return {
        "status": "ready",
        "products": len(c),
        "daily_rows": len(d),
        "as_of": d.date.max(),
    }


@app.get("/api/analysis")
@lru_cache(maxsize=1)
def analysis():
    return analyze(*source())


@app.get("/api/scenario")
def scenario(
    sku: str = Query(min_length=1, max_length=100),
    stock: int = Query(ge=0, le=1000000),
    surge: float = Query(1, ge=1, le=4),
    delay: int = Query(0, ge=0, le=30),
    floor: float = Query(0.3, ge=0, le=1),
):
    d, c = source()
    if sku not in set(c.sku):
        raise HTTPException(status_code=404, detail="Unknown product")
    return simulate(d, c, sku, stock, surge, delay, floor)
