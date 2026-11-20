"""
Лабораторный киоск MOS: эталон слева, искажение справа.
Запуск из корня проекта:
    venv\\Scripts\\python.exe -m uvicorn mos_kiosk.server:app --host 127.0.0.1 --port 8765
"""
from __future__ import annotations

import csv
import hashlib
import json
import mimetypes
import os
import random
import secrets
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote
from typing import Any

import yaml
from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
META = ROOT / "DataBase" / "metadata"
POOL_CSV = META / "mos_session_design.csv"
SESS_DIR = ROOT / "results" / "mos_sessions"
RUNTIME_CFG = ROOT / "results" / "mos_kiosk_runtime.json"
CFG_PATH = HERE / "config.yaml"

SESS_DIR.mkdir(parents=True, exist_ok=True)
(ROOT / "results").mkdir(parents=True, exist_ok=True)

ALLOWED_ROOTS = (ROOT / "DataBase", ROOT / "data")

# Windows maps .js to text/plain; ES modules then never execute.
mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/wasm", ".wasm")


def load_yaml() -> dict:
    if CFG_PATH.exists():
        return yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")) or {}
    return {}


YAML = load_yaml()
ADMIN_PASSWORD = str(YAML.get("admin_password", "pler"))
_admin_tokens: set[str] = set()
_sessions: dict[str, dict[str, Any]] = {}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def load_pool() -> list[dict[str, str]]:
    if not POOL_CSV.exists():
        return []
    return list(csv.DictReader(POOL_CSV.open(encoding="utf-8-sig")))


def safe_file(rel: str) -> Path:
    raw = (rel or "").replace("\\", "/").lstrip("/")
    path = (ROOT / raw).resolve()
    try:
        path.relative_to(ROOT.resolve())
    except ValueError as exc:
        raise HTTPException(403, "path outside project") from exc
    if path.suffix.lower() != ".obj":
        raise HTTPException(400, "only OBJ")
    if not any(str(path).startswith(str(r.resolve())) for r in ALLOWED_ROOTS):
        raise HTTPException(403, "path not in DataBase/data")
    if not path.is_file():
        raise HTTPException(404, f"missing {raw}")
    return path


def pair_exists(row: dict) -> bool:
    try:
        return safe_file(row["ref_path"]).is_file() and safe_file(row["dist_path"]).is_file()
    except HTTPException:
        return False


def require_admin(token: str | None) -> None:
    if not token or token not in _admin_tokens:
        raise HTTPException(401, "admin")


def default_runtime() -> dict:
    pool = load_pool()
    slugs = sorted({r["slug"] for r in pool})
    return {
        "presentation_mode": "auto",
        "n_pairs": int(YAML.get("default_n_pairs", 18)),
        "seed": None,
        "slugs": slugs,
        "methods": ["Decimation", "Noise", "Smoothing", "Combined"],
        "levels": [2, 4, 6, 8, 10],
    }


def read_runtime() -> dict:
    if RUNTIME_CFG.exists():
        data = json.loads(RUNTIME_CFG.read_text(encoding="utf-8"))
        base = default_runtime()
        base.update(data)
        return base
    return default_runtime()


def jsonl_path(session_id: str) -> Path:
    return SESS_DIR / f"{session_id}.jsonl"


def append_jsonl(session_id: str, record: dict) -> None:
    path = jsonl_path(session_id)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def pick_trials(cfg: dict) -> tuple[list[dict], int, list[str]]:
    pool = load_pool()
    slugs = set(cfg.get("slugs") or [])
    methods = set(cfg.get("methods") or [])
    levels = {int(x) for x in (cfg.get("levels") or [])}
    notes: list[str] = []
    cand = []
    for row in pool:
        if slugs and row["slug"] not in slugs:
            continue
        if methods and row["method"] not in methods:
            continue
        if levels and int(row["level"]) not in levels:
            continue
        if not pair_exists(row):
            continue
        cand.append(row)
    if not cand:
        raise HTTPException(400, "пул пуст: нет существующих файлов под фильтр")
    seed = cfg.get("seed")
    if seed is None or seed == "":
        seed = secrets.randbelow(10**9)
    seed = int(seed)
    rng = random.Random(seed)
    rng.shuffle(cand)
    n = int(cfg.get("n_pairs", 18))
    n = max(int(YAML.get("min_pairs", 15)), min(int(YAML.get("max_pairs", 20)), n))
    if n > len(cand):
        notes.append(f"запрошено {n}, доступно {len(cand)}")
        n = len(cand)
    return cand[:n], seed, notes


def practice_pair() -> dict | None:
    slug = str(YAML.get("practice_slug", "cube"))
    method = str(YAML.get("practice_method", "Noise"))
    level = int(YAML.get("practice_level", 2))
    for row in load_pool():
        if row["slug"] == slug and row["method"] == method and int(row["level"]) == level:
            if pair_exists(row):
                return row
    for row in load_pool():
        if pair_exists(row):
            return row
    return None


app = FastAPI(title="PLER-HQ MOS kiosk")


@app.middleware("http")
async def js_mime_no_store(request, call_next):
    response = await call_next(request)
    if request.url.path.endswith(".js"):
        response.headers["content-type"] = "application/javascript; charset=utf-8"
        response.headers["cache-control"] = "no-store"
    return response


app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/admin")
def admin_page():
    return FileResponse(STATIC / "admin.html")


@app.get("/api/public-config")
def public_config():
    rt = read_runtime()
    return {
        "orbit_seconds": float(YAML.get("orbit_seconds", 12)),
        "yaw_degrees": float(YAML.get("yaw_degrees", 360)),
        "camera_elevation_deg": float(YAML.get("camera_elevation_deg", 18)),
        "presentation_mode": rt["presentation_mode"],
        "n_pairs": rt["n_pairs"],
        "min_pairs": int(YAML.get("min_pairs", 15)),
        "max_pairs": int(YAML.get("max_pairs", 20)),
    }


class LoginIn(BaseModel):
    password: str


@app.post("/api/admin/login")
def admin_login(body: LoginIn):
    if body.password != ADMIN_PASSWORD:
        raise HTTPException(401, "неверный пароль")
    token = secrets.token_urlsafe(24)
    _admin_tokens.add(token)
    return {"token": token}


@app.get("/api/admin/pool")
def admin_pool(x_admin_token: str | None = Header(default=None, alias="X-Admin-Token")):
    require_admin(x_admin_token)
    pool = load_pool()
    slugs: dict[str, dict] = {}
    for row in pool:
        slug = row["slug"]
        if slug not in slugs:
            slugs[slug] = {
                "slug": slug,
                "category": row["category"],
                "function_ru": row.get("function_ru", ""),
                "n_pairs": 0,
                "on_disk": 0,
            }
        slugs[slug]["n_pairs"] += 1
        if pair_exists(row):
            slugs[slug]["on_disk"] += 1
    return {"slugs": list(slugs.values()), "runtime": read_runtime(), "n_pool": len(pool)}


class RuntimeIn(BaseModel):
    presentation_mode: str = Field(pattern="^(auto|interactive)$")
    n_pairs: int = Field(ge=15, le=20)
    seed: int | None = None
    slugs: list[str]
    methods: list[str]
    levels: list[int]


@app.post("/api/admin/runtime")
def save_runtime(body: RuntimeIn, x_admin_token: str | None = Header(default=None, alias="X-Admin-Token")):
    require_admin(x_admin_token)
    data = body.model_dump()
    RUNTIME_CFG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "runtime": data}


class StartIn(BaseModel):
    age: int | None = None
    sex: str = ""
    experience_3d: str = ""
    observer_id: str = ""


@app.post("/api/session/start")
def session_start(body: StartIn):
    cfg = read_runtime()
    trials, seed, notes = pick_trials(cfg)
    practice = practice_pair()
    session_id = uuid.uuid4().hex[:10].upper()
    observer_id = (body.observer_id or "").strip() or f"OBS-{hashlib.sha1(session_id.encode()).hexdigest()[:8]}"
    rec = {
        "session_id": session_id,
        "observer_id": observer_id,
        "age": body.age,
        "sex": body.sex,
        "experience_3d": body.experience_3d,
        "presentation_mode": cfg["presentation_mode"],
        "rng_seed": seed,
        "n_pairs": len(trials),
        "notes": notes,
        "started_at": utc_now(),
        "trials": trials,
        "practice": practice,
        "rated": {},
        "finished": False,
    }
    _sessions[session_id] = rec
    append_jsonl(
        session_id,
        {
            "event": "start",
            "session_id": session_id,
            "observer_id": observer_id,
            "age": body.age,
            "sex": body.sex,
            "experience_3d": body.experience_3d,
            "presentation_mode": cfg["presentation_mode"],
            "rng_seed": seed,
            "n_pairs": len(trials),
            "pair_ids": [int(t["pair_id"]) for t in trials],
            "timestamp": utc_now(),
        },
    )
    def public_pair(row: dict | None, practice: bool = False) -> dict | None:
        if not row:
            return None
        return {
            "pair_id": int(row["pair_id"]),
            "slug": row["slug"],
            "category": row["category"],
            "method": row["method"],
            "level": int(row["level"]),
            "ref_url": f"/api/mesh?rel={quote(row['ref_path'], safe='/')}",
            "dist_url": f"/api/mesh?rel={quote(row['dist_path'], safe='/')}",
            "practice": practice,
        }

    return {
        "session_id": session_id,
        "observer_id": observer_id,
        "presentation_mode": cfg["presentation_mode"],
        "rng_seed": seed,
        "notes": notes,
        "orbit_seconds": float(YAML.get("orbit_seconds", 12)),
        "camera_elevation_deg": float(YAML.get("camera_elevation_deg", 18)),
        "practice": public_pair(practice, True),
        "trials": [public_pair(t) for t in trials],
    }


class RatingIn(BaseModel):
    trial_index: int
    pair_id: int
    rating: int = Field(ge=1, le=5)
    rt_ms: int = Field(ge=0)
    first_orbit_done: bool = False
    practice: bool = False
    trajectory: list = Field(default_factory=list)
    view_coverage: dict | None = None


@app.post("/api/session/{session_id}/rating")
def session_rating(session_id: str, body: RatingIn):
    sess = _sessions.get(session_id)
    if not sess or sess["finished"]:
        raise HTTPException(404, "session")
    if body.practice:
        append_jsonl(
            session_id,
            {
                "event": "practice",
                "session_id": session_id,
                "observer_id": sess["observer_id"],
                "rating": body.rating,
                "rt_ms": body.rt_ms,
                "timestamp": utc_now(),
            },
        )
        return {"ok": True, "practice": True}
    if body.trial_index in sess["rated"]:
        raise HTTPException(409, "уже оценено")
    trials = sess["trials"]
    if body.trial_index < 0 or body.trial_index >= len(trials):
        raise HTTPException(400, "trial_index")
    row = trials[body.trial_index]
    if int(row["pair_id"]) != body.pair_id:
        raise HTTPException(400, "pair_id mismatch")
    record = {
        "event": "rating",
        "session_id": session_id,
        "observer_id": sess["observer_id"],
        "presentation_mode": sess["presentation_mode"],
        "rng_seed": sess["rng_seed"],
        "trial_index": body.trial_index,
        "pair_id": body.pair_id,
        "slug": row["slug"],
        "category": row["category"],
        "method": row["method"],
        "level": int(row["level"]),
        "display_proxy": str(row.get("display_proxy", "0")),
        "rating": body.rating,
        "rt_ms": body.rt_ms,
        "first_orbit_done": body.first_orbit_done,
        "trajectory": body.trajectory,
        "view_coverage": body.view_coverage,
        "timestamp": utc_now(),
    }
    sess["rated"][body.trial_index] = record
    append_jsonl(session_id, record)
    return {"ok": True, "n_rated": len(sess["rated"])}


@app.post("/api/session/{session_id}/finish")
def session_finish(session_id: str):
    sess = _sessions.get(session_id)
    if not sess:
        raise HTTPException(404, "session")
    sess["finished"] = True
    append_jsonl(
        session_id,
        {
            "event": "finish",
            "session_id": session_id,
            "observer_id": sess["observer_id"],
            "n_rated": len(sess["rated"]),
            "timestamp": utc_now(),
        },
    )
    csv_path = SESS_DIR / f"{session_id}.csv"
    rows = [sess["rated"][i] for i in sorted(sess["rated"])]
    if rows:
        fields = [
            "session_id",
            "observer_id",
            "presentation_mode",
            "rng_seed",
            "trial_index",
            "pair_id",
            "slug",
            "category",
            "method",
            "level",
            "display_proxy",
            "rating",
            "rt_ms",
            "first_orbit_done",
            "trajectory",
            "view_coverage",
            "timestamp",
        ]
        # Serialize trajectory / view_coverage to JSON strings for CSV
        for r in rows:
            if "trajectory" in r and isinstance(r["trajectory"], (list, dict)):
                r["trajectory"] = json.dumps(r["trajectory"], ensure_ascii=False)
            if "view_coverage" in r and isinstance(r["view_coverage"], (dict, list)):
                r["view_coverage"] = json.dumps(r["view_coverage"], ensure_ascii=False)
        with csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    return {
        "session_id": session_id,
        "observer_id": sess["observer_id"],
        "n_rated": len(sess["rated"]),
        "jsonl": str(jsonl_path(session_id).relative_to(ROOT)),
        "csv": str(csv_path.relative_to(ROOT)) if csv_path.exists() else None,
    }


@app.get("/api/mesh")
def mesh(rel: str = Query(...)):
    path = safe_file(unquote(rel))
    return FileResponse(path, media_type="text/plain")
