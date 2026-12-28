"""
Обёртки внешних метрик качества 3D-моделей.
MSDM2, PCQM, 3D-PSSIM, PointPCA+, PQI и GeodesicPSIM — в full_metrics.py.
HybridMQA и FMQM — subprocess в ml_metrics.py.
Без текстур или цветов вершин FMQM, GeodesicPSIM, CMDM и HybridMQA дают NaN.
"""

from __future__ import annotations

import logging
import warnings
from typing import Callable, Optional

import numpy as np
import trimesh
from scipy.spatial import KDTree


def _simple_ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Упрощённый SSIM без scikit-image."""
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    mu_a, mu_b = a.mean(), b.mean()
    var_a, var_b = a.var(), b.var()
    cov = ((a - mu_a) * (b - mu_b)).mean()
    c1, c2 = 0.01**2, 0.03**2
    num = (2 * mu_a * mu_b + c1) * (2 * cov + c2)
    den = (mu_a**2 + mu_b**2 + c1) * (var_a + var_b + c2)
    return float(num / (den + 1e-12))

logger = logging.getLogger(__name__)
_warned: set = set()


def _warn_once(name: str, msg: str) -> None:
    if name not in _warned:
        warnings.warn(msg, UserWarning, stacklevel=2)
        _warned.add(name)
        logger.warning(msg)


def _load_vertices(path: str, max_pts: int = 200_000) -> np.ndarray:
    mesh = trimesh.load(path, process=False)
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    if len(verts) > max_pts:
        idx = np.random.default_rng(1).choice(len(verts), max_pts, replace=False)
        verts = verts[idx]
    return verts


def _align(ref: np.ndarray, dist: np.ndarray):
    return ref - ref.mean(0), dist - dist.mean(0)


def _delegate(name: str, fn, ref_path: str, dist_path: str) -> float:
    try:
        return float(fn(ref_path, dist_path))
    except Exception as exc:
        _warn_once(name, f"{name}: {exc}")
        return float("nan")


# ------------------------------------------------------------------ MSDM2
def compute_msdm2(ref_path: str, dist_path: str) -> float:
    """Multi-scale curvature MSDM2-style. Lower is better. See full_metrics.py."""
    from full_metrics import compute_msdm2 as _fn

    return _delegate("MSDM2", _fn, ref_path, dist_path)


def compute_msdm2_mepp2(ref_path: str, dist_path: str) -> float:
    """Reference MSDM2 (MEPP2 binary). Lower is better. NaN without the binary."""
    from full_metrics import compute_msdm2_mepp2 as _fn

    return _delegate("MSDM2 (MEPP2)", _fn, ref_path, dist_path)


# ------------------------------------------------------------------ CMDM
def compute_cmdm(ref_path: str, dist_path: str) -> float:
    """
    CMDM требует реальные vertex colors. Без цвета — NaN (прогон не останавливается).
    """
    try:
        from full_metrics import has_real_vertex_colors

        ref = trimesh.load(ref_path, process=False)
        dist = trimesh.load(dist_path, process=False)
        if not has_real_vertex_colors(ref) or not has_real_vertex_colors(dist):
            _warn_once("CMDM", "CMDM: нет vertex colors — пропуск (NaN).")
            return float("nan")
        ref_v = np.asarray(ref.vertices)
        dist_v = np.asarray(dist.vertices)
        n = min(len(ref_v), len(dist_v), 50_000)
        ref_c = ref.visual.vertex_colors[:n, :3].astype(float) / 255.0
        dist_c = dist.visual.vertex_colors[:n, :3].astype(float) / 255.0
        geo = np.linalg.norm(ref_v[:n] - dist_v[:n], axis=1)
        col = np.linalg.norm(ref_c - dist_c, axis=1)
        err = 0.5 * geo / (geo.max() + 1e-9) + 0.5 * col
        return float(np.clip(np.mean(err), 0, 1))
    except Exception as exc:
        _warn_once("CMDM", f"CMDM: {exc}")
        return float("nan")


# ------------------------------------------------------------------ PCQM
def compute_pcqm(ref_path: str, dist_path: str) -> float:
    """MEPP PCQM.exe when built; otherwise feature fallback. Lower is better."""
    from full_metrics import compute_pcqm as _fn

    return _delegate("PCQM", _fn, ref_path, dist_path)


# ------------------------------------------------------------------ 3D-PSSIM
def compute_3d_pssim(ref_path: str, dist_path: str) -> float:
    """Multi-view depth+normal SSIM port (no official code). Higher is better."""
    from full_metrics import compute_3d_pssim as _fn

    return _delegate("3D-PSSIM", _fn, ref_path, dist_path)


def _render_depth(mesh, view, resolution: int = 128) -> Optional[np.ndarray]:
    import open3d as o3d

    verts = np.asarray(mesh.vertices)
    if len(verts) == 0:
        return None
    center = verts.mean(0)
    v = np.asarray(view, dtype=float)
    v /= np.linalg.norm(v) + 1e-9
    proj = verts - center
    depth = proj @ v
    # 2D ортографическая проекция
    u = np.cross(v, [0, 0, 1])
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(v, [0, 1, 0])
    u /= np.linalg.norm(u) + 1e-9
    w = np.cross(v, u)
    x2d = proj @ u
    y2d = proj @ w
    x2d = (x2d - x2d.min()) / (x2d.max() - x2d.min() + 1e-9)
    y2d = (y2d - y2d.min()) / (y2d.max() - y2d.min() + 1e-9)
    img = np.zeros((resolution, resolution), dtype=np.float32)
    xi = np.clip((x2d * (resolution - 1)).astype(int), 0, resolution - 1)
    yi = np.clip((y2d * (resolution - 1)).astype(int), 0, resolution - 1)
    d_norm = (depth - depth.min()) / (depth.max() - depth.min() + 1e-9)
    for i in range(len(xi)):
        img[yi[i], xi[i]] = max(img[yi[i], xi[i]], d_norm[i])
    return img


# ------------------------------------------------------------------ HybridMQA / FMQM (полные реализации через ml_metrics)
def compute_hybridmqa(ref_path: str, dist_path: str) -> float:
    """
    HybridMQA (CVPR 2025): https://github.com/arshafiee/hybridmqa
    Установка: python scripts/setup_ml_metrics.py
    """
    try:
        from ml_metrics import compute_hybridmqa as _compute

        return _compute(ref_path, dist_path)
    except ImportError:
        _warn_once("HybridMQA", "HybridMQA: ml_metrics недоступен. Заглушка NaN.")
        return float("nan")


def compute_fmqm(ref_path: str, dist_path: str) -> float:
    """
    FMQM: https://github.com/yyyykf/FMQM — требует texture maps.
    Установка: python scripts/setup_ml_metrics.py
    """
    try:
        from ml_metrics import compute_fmqm as _compute

        return _compute(ref_path, dist_path)
    except ImportError:
        _warn_once("FMQM", "FMQM: ml_metrics недоступен. Заглушка NaN.")
        return float("nan")


def compute_geodesic_psim(ref_path: str, dist_path: str) -> float:
    """Official GeodesicPSIM.exe. No texture → NaN."""
    from full_metrics import compute_geodesic_psim as _fn

    return _delegate("GeodesicPSIM", _fn, ref_path, dist_path)


# ------------------------------------------------------------------ PointPCA+
def compute_pointpca_plus(ref_path: str, dist_path: str) -> float:
    """Correspondence-aware local PCA spectra. Higher is better."""
    from full_metrics import compute_pointpca_plus as _fn

    return _delegate("PointPCA+", _fn, ref_path, dist_path)


# ------------------------------------------------------------------ PQI
def compute_pqi(ref_path: str, dist_path: str) -> float:
    """Composite distortion 0.6*PCQM + 0.4*MSDM2. Lower is better."""
    from full_metrics import compute_pqi as _fn

    return _delegate("PQI", _fn, ref_path, dist_path)


# Алиасы для динамического поиска
compute_pointpca_plus = compute_pointpca_plus

EXTERNAL_COMPUTE_MAP: dict[str, Callable] = {
    "MSDM2": compute_msdm2,
    "MSDM2 (MEPP2)": compute_msdm2_mepp2,
    "CMDM": compute_cmdm,
    "PCQM": compute_pcqm,
    "3D-PSSIM": compute_3d_pssim,
    "HybridMQA": compute_hybridmqa,
    "FMQM": compute_fmqm,
    "GeodesicPSIM": compute_geodesic_psim,
    "PointPCA+": compute_pointpca_plus,
    "PQI": compute_pqi,
}
