#!/usr/bin/env python3
"""
Установка HybridMQA / FMQM / GeodesicPSIM / PCQM: клон репозиториев и checkpoint.

    python scripts/setup_ml_metrics.py
    python scripts/setup_ml_metrics.py --hybridmqa-only
    python scripts/setup_ml_metrics.py --fmqm-only

Существующие third_party/*/bin/ (prebuilt PCQM.exe, GeodesicPSIM.exe) не затираются.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
THIRD_PARTY = ROOT / "third_party"
CHECKPOINTS = ROOT / "models" / "checkpoints"

HYBRIDMQA_REPO = "https://github.com/arshafiee/hybridmqa.git"
FMQM_REPO = "https://github.com/yyyykf/FMQM.git"
GEODESIC_REPO = "https://github.com/Qi-Yangsjtu/GeodesicPSIM.git"
PCQM_REPO = "https://github.com/MEPP-team/PCQM.git"
HF_CKPT = "arshafiee/hybridmqa-checkpoint"
CKPT_FILENAME = "ckpt_TMQA_adapted.pth"
PRESERVE_NAMES = {"bin"}


def run(cmd: list[str], cwd: Path | None = None) -> None:
    print(">", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(cwd) if cwd else None)


def clone_repo(url: str, dest: Path) -> None:
    """Clone into dest. If dest already has .git — skip. Preserve local bin/."""
    if (dest / ".git").exists():
        print(f"Уже есть (git): {dest}")
        return
    THIRD_PARTY.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="clone_") as tmp:
        tmp_repo = Path(tmp) / "repo"
        run(["git", "clone", "--depth", "1", url, str(tmp_repo)])
        dest.mkdir(parents=True, exist_ok=True)
        for item in tmp_repo.iterdir():
            target = dest / item.name
            if item.name in PRESERVE_NAMES and target.exists():
                print(f"Сохраняем существующий {target}")
                continue
            if target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            shutil.move(str(item), str(target))
        git_src = tmp_repo / ".git"
        if git_src.exists() and not (dest / ".git").exists():
            shutil.move(str(git_src), str(dest / ".git"))
    print(f"Клон готов: {dest}")


def download_hybridmqa_checkpoint() -> Path:
    CHECKPOINTS.mkdir(parents=True, exist_ok=True)
    dst = CHECKPOINTS / CKPT_FILENAME
    if dst.exists():
        print(f"Checkpoint уже есть: {dst}")
        return dst
    try:
        from huggingface_hub import hf_hub_download
    except ImportError:
        print("Установите huggingface_hub: pip install huggingface_hub")
        print(f"Или скачайте {CKPT_FILENAME} вручную в {CHECKPOINTS}")
        sys.exit(1)

    path = hf_hub_download(repo_id=HF_CKPT, filename=CKPT_FILENAME)
    shutil.copy2(path, dst)
    print(f"Checkpoint сохранён: {dst}")
    return dst


def install_hybridmqa_deps() -> None:
    """
    torch + torchvision (+ torch_geometric).

    Upstream HybridMQA pyproject pins old torch/numpy — do not `pip install -e`
    that tree. Inference uses PYTHONPATH=third_party/hybridmqa (see ml_metrics.py).
    pytorch3d often has no Windows wheel; missing it → HybridMQA NaN, pipeline continues.
    """
    req = THIRD_PARTY / "hybridmqa" / "requirements.txt"
    if req.exists():
        run([sys.executable, "-m", "pip", "install", "-r", str(req)])
        return
    print("Установка torch и torchvision (без пинов numpy из pyproject HybridMQA).")
    run([sys.executable, "-m", "pip", "install", "torch", "torchvision"])
    if subprocess.call([sys.executable, "-m", "pip", "install", "torch_geometric"]) != 0:
        print("torch_geometric не установился — HybridMQA inference потребует его отдельно.")
    if subprocess.call([sys.executable, "-m", "pip", "install", "pytorch3d"]) != 0:
        print(
            "pytorch3d с pip не встал (на Windows часто нет колеса). "
            "HybridMQA вернёт NaN, пока пакет не собран. Пайплайн из-за этого не останавливается."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup HybridMQA / FMQM / Geodesic / PCQM")
    parser.add_argument("--hybridmqa-only", action="store_true")
    parser.add_argument("--fmqm-only", action="store_true")
    args = parser.parse_args()

    do_hybrid = not args.fmqm_only
    do_fmqm = not args.hybridmqa_only

    if do_hybrid:
        clone_repo(HYBRIDMQA_REPO, THIRD_PARTY / "hybridmqa")
        download_hybridmqa_checkpoint()
        install_hybridmqa_deps()

    if do_fmqm:
        clone_repo(FMQM_REPO, THIRD_PARTY / "fmqm")
        print("FMQM: без PNG/JPG рядом с OBJ метрика возвращает NaN.")

    if not args.hybridmqa_only and not args.fmqm_only:
        clone_repo(GEODESIC_REPO, THIRD_PARTY / "geodesicpsim")
        clone_repo(PCQM_REPO, THIRD_PARTY / "pcqm")
        geo_exe = THIRD_PARTY / "geodesicpsim" / "bin" / "GeodesicPSIM.exe"
        pcqm_exe = THIRD_PARTY / "pcqm" / "bin" / "PCQM.exe"
        if geo_exe.exists():
            print(f"GeodesicPSIM: prebuilt OK ({geo_exe})")
        else:
            print("GeodesicPSIM: положите GeodesicPSIM.exe в third_party/geodesicpsim/bin/")
        if pcqm_exe.exists():
            print(f"PCQM: prebuilt OK ({pcqm_exe})")
        else:
            print(
                "PCQM: нет bin/PCQM.exe. Сборка: "
                'cmake -S third_party/pcqm -B third_party/pcqm/build '
                '-G "Visual Studio 17 2022" -A x64 "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"'
            )
            print("      cmake --build third_party/pcqm/build --config Release")
            print("      Без exe используется геометрический feature fallback.")

    print("\nГотово. Запустите приложение: streamlit run app.py")


if __name__ == "__main__":
    main()
