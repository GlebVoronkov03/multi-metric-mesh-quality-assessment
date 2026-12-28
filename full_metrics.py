"""
Closer-to-original implementations of mesh/point quality metrics.

Official binaries (when present):
  third_party/pcqm/**/PCQM.exe
  third_party/geodesicpsim/**/GeodesicPSIM.exe
  third_party/mepp2/bin/example_msdm2(.exe)   reference MSDM2 from MEPP2

MSDM2 / 3D-PSSIM / PointPCA+ are research-grade ports (no drop-in public
library for the Streamlit batch path). PQI is 0.6*PCQM + 0.4*MSDM2
(both lower-is-better distortion scores).
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
import warnings
from pathlib import Path
from typing import Optional

import numpy as np
import trimesh
from scipy.spatial import KDTree

logger = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent
THIRD = ROOT / "third_party"
_warned: set[str] = set()

PCQM_RESOURCES = (
    "L_data.txt",
    "RegularGrid_0_0_1.txt",
    "RegularGrid_0_0_2.txt",
    "RegularGridInit_0_0_1.txt",
    "RegularGridInit_0_0_2.txt",
)


def _warn(name: str, msg: str) -> None:
    if name in _warned:
        return
    _warned.add(name)
    text = f"{name}: {msg}"
    warnings.warn(text, UserWarning, stacklevel=2)
    logger.warning(text)


def _find_exe(folder: Path, name: str) -> Optional[Path]:
    if not folder.exists():
        return None
    hits = list(folder.rglob(name))
    return hits[0] if hits else None


def _find_texture(obj_path: str) -> Optional[str]:
    p = Path(obj_path)
    for ext in (".png", ".jpg", ".jpeg", ".bmp"):
        c = p.with_suffix(ext)
        if c.exists():
            return str(c)
    tex_dir = ROOT / "data" / "textures" / p.stem
    if tex_dir.exists():
        for pat in ("*.png", "*.jpg", "*.jpeg"):
            found = list(tex_dir.glob(pat))
            if found:
                return str(found[0])
    return None


def has_real_vertex_colors(mesh) -> bool:
    vis = getattr(mesh, "visual", None)
    if vis is None or getattr(vis, "kind", None) != "vertex":
        return False
    cols = getattr(vis, "vertex_colors", None)
    if cols is None:
        return False
    rgb = np.asarray(cols)[:, :3].astype(np.float64)
    if rgb.size == 0:
        return False
    return float(rgb.std()) > 1.0


def _sample_points(path: str, n: int) -> np.ndarray:
    mesh = trimesh.load(path, process=False)
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        verts = np.asarray(mesh.vertices, dtype=np.float64)
        if len(verts) > n:
            idx = np.random.default_rng(0).choice(len(verts), n, replace=False)
            verts = verts[idx]
        return verts
    pts, _ = trimesh.sample.sample_surface(mesh, n)
    return np.asarray(pts, dtype=np.float64)


def _curvature(pts: np.ndarray, k: int) -> np.ndarray:
    tree = KDTree(pts)
    _, idx = tree.query(pts, k=min(k, len(pts)))
    out = np.empty(len(pts), dtype=np.float64)
    for i, neigh in enumerate(idx):
        patch = pts[neigh]
        c = patch - patch.mean(0)
        cov = (c.T @ c) / max(len(patch), 1)
        w = np.linalg.eigvalsh(cov)
        out[i] = float(w[0] / (w.sum() + 1e-12))
    return out


def compute_msdm2(ref_path: str, dist_path: str) -> float:
    """
    Multi-scale mesh structural distortion (MSDM2-style).
    Lower is better. Compares local curvature statistics at several scales.
    """
    ref = _sample_points(ref_path, 2500)
    dist = _sample_points(dist_path, 2500)
    scales = (8, 16, 32)
    ref_c = {k: _curvature(ref, k) for k in scales}
    dist_c = {k: _curvature(dist, k) for k in scales}
    tree = KDTree(ref)
    _, nn = tree.query(dist)
    scores = []
    for k in scales:
        a = ref_c[k][nn]
        b = dist_c[k]
        mu_a, mu_b = float(a.mean()), float(b.mean())
        sa, sb = float(a.std()), float(b.std())
        cov = float(((a - mu_a) * (b - mu_b)).mean())
        c1, c2 = 1e-4, 1e-4
        luminance = (2 * mu_a * mu_b + c1) / (mu_a**2 + mu_b**2 + c1)
        contrast = (2 * sa * sb + c2) / (sa**2 + sb**2 + c2)
        structure = (cov + c2 / 2) / (sa * sb + c2 / 2)
        sim = float(np.clip(luminance * contrast * structure, 0, 1))
        scores.append(1.0 - sim)
    return float(np.mean(scores))


# ----------------------------------------------- MSDM2, reference (MEPP2)
_MSDM2_RE = re.compile(r"Calculated MSDM2\s*:\s*([-+0-9.eE]+)")


def find_msdm2_exe() -> Optional[Path]:
    """example_msdm2 from MEPP2: $MSDM2_EXE, then third_party/mepp2/bin, then PATH."""
    env = os.environ.get("MSDM2_EXE")
    if env and Path(env).is_file():
        return Path(env)
    name = "example_msdm2.exe" if os.name == "nt" else "example_msdm2"
    local = THIRD / "mepp2" / "bin" / name
    if local.is_file():
        return local
    found = shutil.which("example_msdm2")
    return Path(found) if found else None


def _clean_for_mepp2(src: str, dst: Path) -> None:
    """Merge duplicated vertices and drop unreferenced ones; the surface is unchanged.

    MEPP2 builds a half-edge mesh, so UV/normal seams stored as duplicated
    vertices would otherwise be read as cracks in the surface.
    """
    mesh = trimesh.load(src, process=False, force="mesh")
    mesh = trimesh.Trimesh(mesh.vertices, mesh.faces, process=False)
    mesh.merge_vertices(merge_tex=True, merge_norm=True)
    mesh.remove_unreferenced_vertices()
    mesh.export(str(dst))


def _run_msdm2(exe: Path, folder: Path, timeout: float) -> Optional[float]:
    # Relative names: the binary cannot open non-ASCII paths on Windows.
    proc = subprocess.run(
        [str(exe), "ref.obj", "dist.obj"],
        cwd=str(folder),
        capture_output=True,
        text=True,
        errors="replace",
        timeout=timeout,
    )
    m = _MSDM2_RE.search(proc.stdout or "")
    return float(m.group(1)) if m else None


def compute_msdm2_mepp2(ref_path: str, dist_path: str) -> float:
    """
    Reference MSDM2 (Lavoue 2011) computed by example_msdm2 from MEPP2, 3 levels.
    Lower is better. NaN when the binary is missing or fails: the value is never
    replaced by the port compute_msdm2(), the two scales are not comparable.
    """
    exe = find_msdm2_exe()
    if exe is None:
        _warn("MSDM2 (MEPP2)", "example_msdm2 не найден — NaN. См. third_party/mepp2/README.md.")
        return float("nan")
    timeout = float(os.environ.get("MSDM2_TIMEOUT", "3600"))
    with tempfile.TemporaryDirectory(prefix="msdm2_") as tmp:
        tdir = Path(tmp)
        try:
            _clean_for_mepp2(ref_path, tdir / "ref.obj")
            _clean_for_mepp2(dist_path, tdir / "dist.obj")
            score = _run_msdm2(exe, tdir, timeout)
            if score is None:
                # Merging can create non-manifold edges that MEPP2 rejects.
                shutil.copyfile(ref_path, tdir / "ref.obj")
                shutil.copyfile(dist_path, tdir / "dist.obj")
                score = _run_msdm2(exe, tdir, timeout)
                if score is not None:
                    logger.warning(
                        "MSDM2 (MEPP2): очищенная сетка отклонена, взят исходный файл (%s)",
                        Path(dist_path).name,
                    )
        except subprocess.TimeoutExpired:
            logger.warning("MSDM2 (MEPP2): превышен лимит %.0f с — NaN", timeout)
            return float("nan")
    if score is None:
        logger.warning("MSDM2 (MEPP2): нет результата для %s — NaN", Path(dist_path).name)
        return float("nan")
    return score


def _obj_to_ply(obj_path: str, ply_path: Path) -> bool:
    """Write ASCII PLY with RGB. Returns True if real colors were found."""
    mesh = trimesh.load(obj_path, process=False)
    verts = np.asarray(mesh.vertices, dtype=np.float64)
    colored = has_real_vertex_colors(mesh)
    if colored:
        rgb = np.asarray(mesh.visual.vertex_colors)[:, :3].astype(np.uint8)
    else:
        rgb = np.full((len(verts), 3), 128, dtype=np.uint8)
    lines = [
        "ply",
        "format ascii 1.0",
        f"element vertex {len(verts)}",
        "property float x",
        "property float y",
        "property float z",
        "property uchar red",
        "property uchar green",
        "property uchar blue",
        "end_header",
    ]
    body = [
        f"{v[0]} {v[1]} {v[2]} {int(c[0])} {int(c[1])} {int(c[2])}"
        for v, c in zip(verts, rgb)
    ]
    ply_path.write_text("\n".join(lines + body), encoding="utf-8")
    return colored


def _pcqm_feature_fallback(ref_path: str, dist_path: str) -> float:
    """Geometry+color local feature distortion when PCQM.exe is absent. Lower is better."""
    ref = _sample_points(ref_path, 2000)
    dist = _sample_points(dist_path, 2000)
    kr, kd = _curvature(ref, 16), _curvature(dist, 16)
    tree = KDTree(ref)
    d, nn = tree.query(dist)
    scale = np.percentile(d, 95) + 1e-9
    geo = float(np.mean(d / scale))
    curv = float(np.mean(np.abs(kr[nn] - kd)))
    return float(np.clip(0.6 * geo + 0.4 * curv, 0, 1))


def _stage_pcqm_resources(dest: Path, exe: Path) -> None:
    import shutil

    search = [exe.parent, exe.parent.parent, THIRD / "pcqm" / "resources", THIRD / "pcqm" / "build"]
    for name in PCQM_RESOURCES:
        src = next((folder / name for folder in search if (folder / name).exists()), None)
        if src is not None:
            shutil.copy2(src, dest / name)


def _parse_pcqm_csv(csv: Path) -> Optional[float]:
    if not csv.exists():
        return None
    lines = [ln for ln in csv.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
    if len(lines) < 2:
        return None
    header = [h.strip() for h in lines[0].split(";")]
    if "PCQM" not in header:
        return None
    col = header.index("PCQM")
    vals = [v.strip() for v in lines[-1].split(";")]
    if col >= len(vals) or not vals[col]:
        return None
    return float(vals[col])


def compute_pcqm(ref_path: str, dist_path: str) -> float:
    """
    Official MEPP PCQM when PCQM.exe exists and both meshes have vertex colors.
    CLI is REFERENCE.ply DISTORTED.ply (the binary swaps the files internally).
    Without colors, or without the exe, a geometry feature fallback is used.
    Both scores are lower-is-better.
    """
    exe = _find_exe(THIRD / "pcqm", "PCQM.exe")
    if exe is None:
        _warn(
            "PCQM",
            "PCQM.exe не найден — feature fallback (lower is better). "
            "Сборка: cmake -S third_party/pcqm -B third_party/pcqm/build "
            "-DCMAKE_POLICY_VERSION_MINIMUM=3.5 && cmake --build third_party/pcqm/build --config Release",
        )
        return _pcqm_feature_fallback(ref_path, dist_path)
    ref_mesh = trimesh.load(ref_path, process=False)
    dist_mesh = trimesh.load(dist_path, process=False)
    if not (has_real_vertex_colors(ref_mesh) and has_real_vertex_colors(dist_mesh)):
        _warn(
            "PCQM",
            "нет vertex colors — официальный PCQM почти целиком цветовой (вес lightness 0.977) "
            "и на сером PLY схлопывается в ~0. Используется геометрический fallback.",
        )
        return _pcqm_feature_fallback(ref_path, dist_path)
    with tempfile.TemporaryDirectory(prefix="pcqm_") as tmp:
        tdir = Path(tmp)
        ref_ply, dist_ply = tdir / "ref.ply", tdir / "dist.ply"
        _obj_to_ply(ref_path, ref_ply)
        _obj_to_ply(dist_path, dist_ply)
        _stage_pcqm_resources(tdir, exe)
        proc = subprocess.run(
            [str(exe), str(ref_ply), str(dist_ply), "-r", "0.004", "-knn", "20", "-rx", "2.0", "-fq"],
            cwd=str(tdir),
            capture_output=True,
            text=True,
            timeout=900,
        )
        text = (proc.stdout or "") + "\n" + (proc.stderr or "")
        score = _parse_pcqm_csv(tdir / "features_extracted.csv")
        if score is None:
            score = _parse_pcqm_csv(exe.parent / "features_extracted.csv")
        if score is not None:
            return score
        m = re.search(r"PCQM[^0-9\n]*([0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?)", text)
        if m:
            return float(m.group(1))
        _warn("PCQM", f"PCQM.exe не вернул score (code {proc.returncode}). Fallback.")
        return _pcqm_feature_fallback(ref_path, dist_path)


def compute_geodesic_psim(ref_path: str, dist_path: str) -> float:
    """Official GeodesicPSIM.exe. Requires textures. Higher is better."""
    ref_tex = _find_texture(ref_path)
    dist_tex = _find_texture(dist_path)
    if not ref_tex or not dist_tex:
        _warn("GeodesicPSIM", "нет текстур PNG/JPG рядом с OBJ — NaN.")
        return float("nan")
    exe = _find_exe(THIRD / "geodesicpsim", "GeodesicPSIM.exe")
    if exe is None:
        _warn("GeodesicPSIM", "GeodesicPSIM.exe не найден в third_party/geodesicpsim.")
        return float("nan")
    with tempfile.TemporaryDirectory(prefix="gpsim_") as tmp:
        out_csv = Path(tmp) / "result.csv"
        proc = subprocess.run(
            [
                str(exe),
                ref_path,
                ref_tex,
                dist_path,
                dist_tex,
                "--N",
                "2000",
                "--result_file",
                str(out_csv),
            ],
            cwd=str(exe.parent),
            capture_output=True,
            text=True,
            timeout=900,
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
        )
        blob = (proc.stdout or "") + "\n" + (proc.stderr or "")
        if out_csv.exists():
            raw = out_csv.read_text(encoding="utf-8", errors="ignore")
            blob += "\n" + raw
            lines = [ln for ln in raw.splitlines() if ln.strip()]
            if len(lines) >= 2 and any(sep in lines[0] for sep in (",", ";")):
                sep = ";" if ";" in lines[0] else ","
                header = [h.strip() for h in lines[0].split(sep)]
                vals = [v.strip() for v in lines[-1].split(sep)]
                for key in ("GeodesicPSIM", "geodesicpsim", "score"):
                    if key in header and header.index(key) < len(vals):
                        return float(vals[header.index(key)])
                nums = [float(v) for v in vals if re.fullmatch(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", v)]
                if nums:
                    return float(nums[-1])
        m = re.search(r"([-+]?\d*\.\d+(?:[eE][-+]?\d+)?)", blob)
        if m:
            return float(m.group(1))
        _warn("GeodesicPSIM", f"не удалось прочитать score (code {proc.returncode}).")
        return float("nan")


def _surface_samples(mesh, n: int = 8000):
    """Uniform surface samples so coarse and fine LODs project at similar density."""
    if not isinstance(mesh, trimesh.Trimesh) or len(mesh.faces) == 0:
        verts = np.asarray(mesh.vertices, dtype=np.float64)
        normals = np.asarray(getattr(mesh, "vertex_normals", np.zeros_like(verts)), dtype=np.float64)
        if len(normals) != len(verts):
            normals = np.zeros_like(verts)
        if len(verts) > n:
            idx = np.random.default_rng(0).choice(len(verts), n, replace=False)
            return verts[idx], normals[idx]
        return verts, normals
    try:
        pts, fid = trimesh.sample.sample_surface(mesh, n, seed=0)
    except TypeError:
        pts, fid = trimesh.sample.sample_surface(mesh, n)
    normals = np.asarray(mesh.face_normals, dtype=np.float64)[np.asarray(fid, dtype=int)]
    return np.asarray(pts, dtype=np.float64), normals


def _close_holes(img: np.ndarray) -> np.ndarray:
    from scipy.ndimage import maximum_filter

    occupied = img > 1e-6
    filled = maximum_filter(img, size=3)
    near = maximum_filter(occupied.astype(np.uint8), size=3) > 0
    out = img.copy()
    holes = near & ~occupied
    out[holes] = filled[holes]
    return out


def _project_maps(pts, normals, view, center, radius, resolution: int = 96):
    if len(pts) == 0:
        return None, None
    v = np.asarray(view, dtype=np.float64)
    v /= np.linalg.norm(v) + 1e-9
    proj = pts - center
    depth = proj @ v
    u = np.cross(v, np.array([0.0, 0.0, 1.0]))
    if np.linalg.norm(u) < 1e-6:
        u = np.cross(v, np.array([0.0, 1.0, 0.0]))
    u /= np.linalg.norm(u) + 1e-9
    w = np.cross(v, u)
    span = float(radius) * 2.2 + 1e-9
    xi = np.clip(((proj @ u) / span + 0.5) * (resolution - 1), 0, resolution - 1).astype(int)
    yi = np.clip(((proj @ w) / span + 0.5) * (resolution - 1), 0, resolution - 1).astype(int)
    d_norm = np.clip(depth / (float(radius) + 1e-9) * 0.5 + 0.5, 0, 1)
    n_norm = (np.clip(normals @ v, -1, 1) + 1.0) / 2.0
    depth_img = np.zeros((resolution, resolution), dtype=np.float32)
    normal_img = np.zeros((resolution, resolution), dtype=np.float32)
    np.maximum.at(depth_img, (yi, xi), d_norm.astype(np.float32))
    np.maximum.at(normal_img, (yi, xi), n_norm.astype(np.float32))
    return _close_holes(depth_img), _close_holes(normal_img)


def _curvature_weight(normal_img: np.ndarray) -> np.ndarray:
    gy, gx = np.gradient(normal_img.astype(np.float64))
    mag = np.sqrt(gx * gx + gy * gy)
    mag = mag / (float(mag.max()) + 1e-9)
    return (0.35 + 0.65 * mag).astype(np.float32)


def _ssim(a: np.ndarray, b: np.ndarray, weight: Optional[np.ndarray] = None) -> float:
    """SSIM on the occupied silhouette. Optional curvature weights."""
    mask = (a > 1e-6) | (b > 1e-6)
    if int(mask.sum()) < 16:
        return float("nan")
    ys, xs = np.where(mask)
    sl = (slice(int(ys.min()), int(ys.max()) + 1), slice(int(xs.min()), int(xs.max()) + 1))
    aa = a[sl].astype(np.float64)
    bb = b[sl].astype(np.float64)
    if weight is None:
        w = np.ones_like(aa)
    else:
        w = np.clip(weight[sl].astype(np.float64), 0, None)
    w = w / (float(w.sum()) + 1e-12)
    mu_a = float((aa * w).sum())
    mu_b = float((bb * w).sum())
    var_a = float((((aa - mu_a) ** 2) * w).sum())
    var_b = float((((bb - mu_b) ** 2) * w).sum())
    cov = float(((aa - mu_a) * (bb - mu_b) * w).sum())
    c1, c2 = 0.01**2, 0.03**2
    num = (2 * mu_a * mu_b + c1) * (2 * cov + c2)
    den = (mu_a**2 + mu_b**2 + c1) * (var_a + var_b + c2)
    return float(np.clip(num / (den + 1e-12), 0, 1))


def compute_3d_pssim(ref_path: str, dist_path: str) -> float:
    """
    3D-PSSIM-style port: multi-view depth + normal SSIM at two scales,
    weighted by normal-map gradient (curvature). Official source is unpublished.
    Both meshes are projected in the reference frame. Higher is better.
    """
    ref = trimesh.load(ref_path, process=False)
    dist = trimesh.load(dist_path, process=False)
    ref.fix_normals()
    dist.fix_normals()
    rv_all = np.asarray(ref.vertices, dtype=np.float64)
    center = rv_all.mean(0)
    radius = float(np.linalg.norm(rv_all - center, axis=1).max()) + 1e-9
    rp, rn = _surface_samples(ref, 8000)
    dp, dn = _surface_samples(dist, 8000)
    views = [
        [1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1],
        [1, 1, 1], [-1, 1, 1], [1, -1, 1], [1, 1, -1],
    ]
    scores = []
    for view in views:
        rd, rnrm = _project_maps(rp, rn, view, center, radius)
        dd, dnrm = _project_maps(dp, dn, view, center, radius)
        if rd is None or dd is None:
            continue
        weight = 0.5 * (_curvature_weight(rnrm) + _curvature_weight(dnrm))
        parts = [
            _ssim(rd, dd, weight),
            _ssim(rnrm, dnrm, weight),
            _ssim(rd[::2, ::2], dd[::2, ::2], weight[::2, ::2]),
        ]
        parts = [p for p in parts if p == p]
        if parts:
            scores.append(float(np.mean(parts)))
    return float(np.mean(scores)) if scores else float("nan")


def _patch_feat(pts: np.ndarray, neigh: np.ndarray) -> np.ndarray:
    """Scale-free local PCA: linearity, planarity, sphericity, anisotropy."""
    patch = pts[neigh]
    centered = patch - patch.mean(0)
    w = np.sort(np.linalg.eigvalsh((centered.T @ centered) / max(len(patch), 1)))
    w = np.clip(w, 0, None)
    lam1, lam2, lam3 = float(w[0]), float(w[1]), float(w[2])
    s = lam1 + lam2 + lam3 + 1e-12
    return np.array(
        [
            (lam3 - lam2) / (lam3 + 1e-12),
            (lam2 - lam1) / (lam3 + 1e-12),
            lam1 / (lam3 + 1e-12),
            lam3 / s,
        ],
        dtype=np.float64,
    )


def compute_pointpca_plus(ref_path: str, dist_path: str) -> float:
    """
    PointPCA+-style local shape features matched by nearest neighbor.
    Higher is better (1 - mean relative feature error).
    """
    ref = _sample_points(ref_path, 4000)
    dist = _sample_points(dist_path, 4000)
    ref = ref - ref.mean(0)
    dist = dist - dist.mean(0)
    ref_scale = float(np.linalg.norm(ref, axis=1).mean()) + 1e-9
    dist_scale = float(np.linalg.norm(dist, axis=1).mean()) + 1e-9
    ref = ref / ref_scale
    dist = dist / dist_scale
    tree_r, tree_d = KDTree(ref), KDTree(dist)
    q = dist[:500]
    _, nn = tree_r.query(q)
    k = min(48, len(ref), len(dist))
    _, idx_r = tree_r.query(ref[nn], k=k)
    _, idx_d = tree_d.query(q, k=k)
    rels = [
        np.linalg.norm(_patch_feat(ref, idr) - _patch_feat(dist, idd))
        / (np.linalg.norm(_patch_feat(ref, idr)) + 1e-9)
        for idr, idd in zip(idx_r, idx_d)
    ]
    return float(np.clip(1.0 - float(np.median(rels)), 0, 1))


def compute_pqi(ref_path: str, dist_path: str) -> float:
    """Composite distortion: 0.6*PCQM + 0.4*MSDM2. Lower is better."""
    geo = compute_pcqm(ref_path, dist_path)
    curv = compute_msdm2(ref_path, dist_path)
    if np.isnan(geo) or np.isnan(curv):
        return float("nan")
    return float(0.6 * geo + 0.4 * curv)
