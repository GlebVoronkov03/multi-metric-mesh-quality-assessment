#!/usr/bin/env python3
"""
Полная установка проекта на чистой машине (Windows 11 / Python ≥ 3.10).

    python -m venv venv
    venv\\Scripts\\activate
    python scripts/setup_all.py

Шаги: pip requirements → vendored PLER-2.1 → HybridMQA/FMQM/Geodesic/PCQM + checkpoint.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor"
REQ = ROOT / "requirements.txt"


def run(cmd: list[str]) -> None:
    print(">", " ".join(cmd))
    subprocess.check_call(cmd)


def check_python() -> None:
    if sys.version_info < (3, 10):
        print(f"Нужен Python ≥ 3.10, сейчас {sys.version}")
        sys.exit(1)
    print(f"Python OK: {sys.version.split()[0]}")


def install_requirements() -> None:
    if not REQ.exists():
        print(f"Нет {REQ}")
        sys.exit(1)
    run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"])
    run([sys.executable, "-m", "pip", "install", "-r", str(REQ)])


def install_pler_vendor() -> None:
    if not (VENDOR / "pler_metric").exists():
        print(f"Нет vendored PLER: {VENDOR / 'pler_metric'}")
        print("PLER-2.1 geometry/raw будут NaN; legacy PLER из metrics/PLER останется.")
        return
    run([sys.executable, "-m", "pip", "install", "-e", str(VENDOR)])
    try:
        import pler_metric

        print(f"PLER-2.1 OK: {getattr(pler_metric, '__version__', '?')}")
    except Exception as exc:
        print(f"PLER-2.1 import warning: {exc}")


def setup_ml_backends() -> None:
    script = ROOT / "scripts" / "setup_ml_metrics.py"
    run([sys.executable, str(script)])


def print_checklist() -> None:
    print(
        """
========== Готово ==========
1) Запуск UI:
     streamlit run app.py
   Обычно: http://localhost:8501

2) Smoke (в репозитории):
     data/qv_sphere/Sphere_1.obj, Sphere_8.obj, Sphere_14.obj (эталон)
     Режим «QV-сфера» → встроенный датасет (увидите только эти сферы)

3) Полный QV (Sphere_2…13):
     Скопируйте недостающие OBJ в data/qv_sphere/

4) Свой корпус моделей:
     Положите OBJ в DataBase/ (или data/high_quality / загрузка в UI)

5) Текстуры / цвет:
     HybridMQA, FMQM, GeodesicPSIM → NaN без PNG/JPG
     CMDM → NaN без реальных vertex colors
     PCQM без цвета → геометрический fallback (prebuilt exe в third_party/pcqm/bin/)

Подробности: SETUP.md
"""
    )


def main() -> None:
    check_python()
    install_requirements()
    install_pler_vendor()
    setup_ml_backends()
    print_checklist()


if __name__ == "__main__":
    main()
