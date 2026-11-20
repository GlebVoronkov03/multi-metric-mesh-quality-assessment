"""
Полные метрики HybridMQA и FMQM через внешние репозитории (subprocess).
Установка: python scripts/setup_ml_metrics.py
"""

from __future__ import annotations

import logging
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)
_warned: set[str] = set()


def _warn_once(name: str, msg: str) -> None:
    if name in _warned:
        return
    _warned.add(name)
    warnings.warn(msg, UserWarning, stacklevel=2)
    logger.warning(msg)

ROOT = Path(__file__).resolve().parent
THIRD_PARTY = ROOT / "third_party"
HYBRIDMQA_DIR = THIRD_PARTY / "hybridmqa"
FMQM_DIR = THIRD_PARTY / "fmqm"
CHECKPOINTS_DIR = ROOT / "models" / "checkpoints"

DEFAULT_HYBRIDMQA_CKPT = CHECKPOINTS_DIR / "ckpt_TMQA_adapted.pth"


def _run_cmd(
    cmd: list[str],
    cwd: Optional[Path] = None,
    timeout: int = 600,
    extra_env: Optional[dict] = None,
) -> tuple[int, str]:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    if extra_env:
        env.update(extra_env)
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
        out = (proc.stdout or "") + "\n" + (proc.stderr or "")
        return proc.returncode, out
    except subprocess.TimeoutExpired:
        return -1, "timeout"
    except Exception as exc:
        return -1, str(exc)


def _find_texture(obj_path: str) -> Optional[str]:
    """Ищет PNG/JPG текстуру рядом с OBJ или в data/textures."""
    p = Path(obj_path)
    for ext in (".png", ".jpg", ".jpeg", ".bmp"):
        candidate = p.with_suffix(ext)
        if candidate.exists():
            return str(candidate)
    tex_dir = ROOT / "data" / "textures" / p.stem
    if tex_dir.exists():
        for ext in ("*.png", "*.jpg", "*.jpeg"):
            found = list(tex_dir.glob(ext))
            if found:
                return str(found[0])
    return None


def _mesh_has_texture(obj_path: str) -> bool:
    """PNG/JPG рядом с OBJ, data/textures/<stem>/, или mtllib с map_Kd."""
    if _find_texture(obj_path):
        return True
    path = Path(obj_path)
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for i, line in enumerate(handle):
                if i > 400:
                    break
                if not line.lower().startswith("mtllib"):
                    continue
                parts = line.split(None, 1)
                if len(parts) < 2:
                    return False
                mtl = path.parent / parts[1].strip()
                if not mtl.exists():
                    return False
                body = mtl.read_text(encoding="utf-8", errors="ignore").lower()
                return "map_kd" in body or ".png" in body or ".jpg" in body
    except OSError:
        return False
    return False


def _parse_score_from_output(text: str) -> Optional[float]:
    patterns = [
        r"quality[_\s]*score[:\s=]+([0-9.eE+-]+)",
        r"HybridMQA[:\s=]+([0-9.eE+-]+)",
        r"FMQM[:\s=]+([0-9.eE+-]+)",
        r"score[:\s=]+([0-9.eE+-]+)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.I)
        if m:
            return float(m.group(1))
    nums = re.findall(r"[-+]?\d*\.\d+|\d+", text)
    if nums:
        return float(nums[-1])
    return None


def compute_hybridmqa(
    ref_path: str,
    dist_path: str,
    ckpt_path: Optional[str] = None,
    vcmesh: bool = False,
) -> float:
    """
    HybridMQA (CVPR 2025): https://github.com/arshafiee/hybridmqa
    Требует: git clone + pip install + checkpoint (scripts/setup_ml_metrics.py)
    """
    ckpt = Path(ckpt_path or os.environ.get("HYBRIDMQA_CKPT") or DEFAULT_HYBRIDMQA_CKPT)
    infer = HYBRIDMQA_DIR / "hybridmqa" / "run" / "inference.py"
    if not infer.exists():
        infer = HYBRIDMQA_DIR / "run" / "inference.py"
    if not infer.exists() or not ckpt.exists():
        _warn_once("HybridMQA-setup", "HybridMQA не установлен. Запустите: python scripts/setup_ml_metrics.py")
        return float("nan")
    if not vcmesh and not (_mesh_has_texture(ref_path) and _mesh_has_texture(dist_path)):
        _warn_once(
            "HybridMQA-tex",
            "HybridMQA: нет текстурной карты (PNG/JPG или mtllib map_Kd) — NaN. "
            "Чекпоинт TMQA рассчитан на текстурированные меши.",
        )
        return float("nan")

    cmd = [
        sys.executable,
        str(infer),
        "--ref_mesh",
        ref_path,
        "--dist_mesh",
        dist_path,
        "--ckpt_path",
        str(ckpt),
    ]
    if vcmesh:
        cmd.append("--vcmesh")

    code, out = _run_cmd(
        cmd,
        cwd=HYBRIDMQA_DIR,
        timeout=900,
        extra_env={"PYTHONPATH": str(HYBRIDMQA_DIR)},
    )
    if code != 0:
        logger.error("HybridMQA failed (%s): %s", code, out[-500:])
        return float("nan")
    score = _parse_score_from_output(out)
    return float(score) if score is not None else float("nan")


def compute_fmqm(ref_path: str, dist_path: str) -> float:
    """
    FMQM: https://github.com/yyyykf/FMQM
    Требует OBJ + texture maps для ref и dist.
    """
    script = FMQM_DIR / "fmqm_single_mesh_eval.py"
    if not script.exists():
        _warn_once("FMQM-setup", "FMQM не установлен. Запустите: python scripts/setup_ml_metrics.py")
        return float("nan")

    ref_tex = _find_texture(ref_path)
    dist_tex = _find_texture(dist_path)
    if not ref_tex or not dist_tex:
        _warn_once(
            "FMQM-tex",
            "FMQM: текстуры не найдены. Положите PNG/JPG рядом с OBJ или в data/textures/<имя>/.",
        )
        return float("nan")

    cmd = [
        sys.executable,
        str(script),
        "--ref_obj_path",
        ref_path,
        "--ref_tex_path",
        ref_tex,
        "--dis_obj_path",
        dist_path,
        "--dis_tex_path",
        dist_tex,
    ]
    code, out = _run_cmd(cmd, cwd=FMQM_DIR, timeout=900)
    if code != 0:
        logger.error("FMQM failed (%s): %s", code, out[-500:])
        return float("nan")
    score = _parse_score_from_output(out)
    return float(score) if score is not None else float("nan")
