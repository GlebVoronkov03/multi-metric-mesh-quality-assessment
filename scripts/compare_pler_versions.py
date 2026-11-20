"""Compare legacy Open3D PLER vs native PLER 2.1 on the QV sphere."""

from __future__ import annotations

import importlib.util
import sys
import time
from pathlib import Path

import pandas as pd
from scipy.stats import pearsonr, spearmanr

ROOT = Path(__file__).resolve().parent.parent
LEGACY_DIR = ROOT / "metrics" / "PLER" / "_Metric_PLER+"
QV = ROOT / "data" / "qv_sphere"
OUT_CSV = ROOT / "results" / "pler_version_compare.csv"
OUT_REPORT = ROOT / "results" / "pler_version_compare_report.txt"


def _load_legacy():
    spec = importlib.util.spec_from_file_location(
        "pler_metric_legacy", LEGACY_DIR / "pler_metric.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["pler_metric_legacy"] = mod
    spec.loader.exec_module(mod)
    topo_spec = importlib.util.spec_from_file_location(
        "topology_analyzer_legacy", LEGACY_DIR / "topology_analyzer.py"
    )
    topo = importlib.util.module_from_spec(topo_spec)
    sys.modules["topology_analyzer_legacy"] = topo
    topo_spec.loader.exec_module(topo)
    return mod.PLERMetric(), topo.TopologyAnalyzer()


def complex_score(pler_db: float, tsi: float) -> float:
    if tsi != tsi or tsi < 0:
        return float("nan")
    return 0.7 * min(float(pler_db) / 60.0, 1.0) + 0.3 * float(tsi)


def sphere_index(name: str) -> int:
    try:
        return int(name.split("_")[1])
    except (IndexError, ValueError):
        return 0


def pairs() -> list[tuple[str, Path]]:
    ref = QV / "Sphere_14.obj"
    items = sorted(
        [p for p in QV.glob("Sphere_*.obj") if p.name != "Sphere_14.obj"],
        key=lambda p: sphere_index(p.stem),
    )
    out = [(p.stem, p) for p in items]
    out.append(("__REFERENCE_SELF__", ref))
    return out


def load_mos() -> dict[str, float]:
    sys.path.insert(0, str(ROOT))
    import results_analysis as ra

    return ra.load_mos_csv(str(ROOT / "data" / "mos.csv"))


def corr_with_mos(df: pd.DataFrame, col: str, mos: dict[str, float]) -> dict:
    rows = df[df["model"] != "__REFERENCE_SELF__"].copy()
    rows["MOS"] = rows["model"].map(mos)
    mask = rows[col].notna() & rows["MOS"].notna()
    n = int(mask.sum())
    if n < 3:
        return {"metric": col, "n": n, "PLCC": float("nan"), "SROCC": float("nan")}
    x = rows.loc[mask, col].astype(float)
    y = rows.loc[mask, "MOS"].astype(float)
    plcc, _ = pearsonr(x, y)
    srocc, _ = spearmanr(x, y)
    return {"metric": col, "n": n, "PLCC": float(plcc), "SROCC": float(srocc)}


def main() -> None:
    from pler_metric import AlignMode, compute_files, options_init

    legacy, topo = _load_legacy()
    mos = load_mos()
    ref = str(QV / "Sphere_14.obj")
    opt = options_init()
    opt.align_mode = AlignMode.OFF
    opt.compute_tsi = True
    opt.prefer_cuda = True

    rows = []
    for name, path in pairs():
        dist = str(path)
        print(f"== {name}", flush=True)
        t0 = time.time()
        old = legacy.compute_pler(ref, dist)
        old_tsi = float(topo.compare_topology(ref, dist))
        old_s = time.time() - t0
        t1 = time.time()
        new = compute_files(ref, dist, opt)
        new_s = time.time() - t1
        row = {
            "model": name,
            "model_number": 10000 if name == "__REFERENCE_SELF__" else sphere_index(name),
            "old_pler_db": float(old.pler_db),
            "old_mse": float(old.mse),
            "old_tsi": old_tsi,
            "old_complex": complex_score(old.pler_db, old_tsi),
            "old_time_s": old_s,
            "new_pler_db": float(new.pler_db),
            "new_mse": float(new.mse),
            "new_tsi": float(new.tsi),
            "new_complex": complex_score(new.pler_db, new.tsi),
            "new_ok": bool(new.ok),
            "new_backend": new.backend,
            "new_time_s": new_s,
            "new_error": new.error,
        }
        rows.append(row)
        print(
            f"  old db={row['old_pler_db']:.3f} tsi={old_tsi:.3f} {old_s:.1f}s | "
            f"new db={row['new_pler_db']:.3f} tsi={row['new_tsi']:.3f} "
            f"ok={new.ok} {new_s:.1f}s",
            flush=True,
        )
        pd.DataFrame(rows).to_csv(OUT_CSV, index=False)

    df = pd.DataFrame(rows)
    metrics = [
        ("old_pler_db", "new_pler_db", "PLER geometry"),
        ("old_complex", "new_complex", "PLER-2.0 (complex)"),
        ("old_tsi", "new_tsi", "TSI"),
    ]
    def _winner(old_c: dict, new_c: dict) -> str:
        """SROCC first, then PLCC. 'tie' if both undefined or equal."""
        os_, ns = old_c["SROCC"], new_c["SROCC"]
        if os_ == os_ and ns == ns:
            if ns > os_ + 1e-6:
                return "new"
            if os_ > ns + 1e-6:
                return "old"
        op, np_ = old_c["PLCC"], new_c["PLCC"]
        if op == op and np_ == np_:
            if np_ > op + 1e-6:
                return "new"
            if op > np_ + 1e-6:
                return "old"
        return "tie"

    lines = ["PLER version comparison (QV sphere)", ""]
    winners = {}
    for old_col, new_col, label in metrics:
        co = corr_with_mos(df, old_col, mos)
        cn = corr_with_mos(df, new_col, mos)
        winners[label] = _winner(co, cn)
        lines.append(
            f"{label}: old SROCC={co['SROCC']:.4f} PLCC={co['PLCC']:.4f} | "
            f"new SROCC={cn['SROCC']:.4f} PLCC={cn['PLCC']:.4f} (n={cn['n']}) "
            f"winner={winners[label]}"
        )

    all_ok = bool(df["new_ok"].all())
    old_time = float(df["old_time_s"].sum())
    new_time = float(df["new_time_s"].sum())
    lines.append(f"time total old={old_time:.1f}s new={new_time:.1f}s all_ok={all_ok}")
    geo, comp = winners["PLER geometry"], winners["PLER-2.0 (complex)"]
    # Replace only if new does not lose geometry or complex, and wins at least one.
    # A split result (one better, one worse) keeps the current backend.
    # Speed breaks a full tie when every new pair succeeded.
    if not all_ok or geo == "old" or comp == "old":
        decision = "KEEP_OLD"
    elif geo == "new" or comp == "new":
        decision = "REPLACE"
    elif new_time < old_time:
        decision = "REPLACE"
    else:
        decision = "KEEP_OLD"
    lines.append(f"DECISION={decision}")
    if decision == "KEEP_OLD":
        lines.append(
            "Rationale: replace only when new does not lose PLER geometry or "
            "PLER-2.0 (complex) (SROCC, then PLCC) and wins at least one. "
            "Native TSI is unused for the decision; a constant TSI makes complex worse."
        )
    OUT_REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines), flush=True)
    print(f"Wrote {OUT_CSV}", flush=True)


if __name__ == "__main__":
    main()
