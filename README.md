# Multi-Metric Mesh Quality Assessment

Веб-приложение (Streamlit) для **full-reference** оценки качества треугольных 3D-мешей (OBJ): PLER / PLER-2.1, классическая геометрия, перцептивные и ML-метрики (HybridMQA, FMQM, PCQM, …).

Публичный репозиторий: [GlebVoronkov03/multi-metric-mesh-quality-assessment](https://github.com/GlebVoronkov03/multi-metric-mesh-quality-assessment)

**Подробная установка и эксплуатация на чистом Windows 11:** [SETUP.md](SETUP.md)

---

## Быстрый старт (Windows)

```powershell
git clone https://github.com/GlebVoronkov03/multi-metric-mesh-quality-assessment.git
cd multi-metric-mesh-quality-assessment
python -m venv venv
.\venv\Scripts\Activate.ps1
python scripts\setup_all.py
streamlit run app.py
```

Откройте адрес Streamlit (обычно `http://localhost:8501`).

---

## Что в репозитории / что ставит setup

| Уже в git | Качает / клонирует `setup_all.py` |
|-----------|-----------------------------------|
| Код приложения, тесты, docs (без гигабайтных OBJ) | `third_party/hybridmqa`, `fmqm`, исходники PCQM/Geodesic |
| Smoke QV: `Sphere_1`, `Sphere_8`, `Sphere_14` + `data/mos.csv` | Checkpoint HybridMQA → `models/checkpoints/` |
| Мелкий `data/high_quality/` (bunny, suzanne, teapot) | torch / torchvision / torch_geometric |
| `vendor/pler_metric` + `pler.dll` (PLER-2.1) | — |
| `third_party/pcqm/bin/PCQM.exe` + grids | — |
| `third_party/geodesicpsim/bin/GeodesicPSIM.exe` | — |
| `third_party/mepp2/bin/example_msdm2.exe` (MSDM2 из MEPP2) | — |
| Пустой `DataBase/` под ваш корпус | — |

Полный QV (`Sphere_2`…`13`) и крупные HQ-меши в git **не** входят (размер / лимит GitHub). Скопируйте их локально — см. [SETUP.md](SETUP.md).

---

## Возможности

| Возможность | Описание |
|-------------|----------|
| **QV-сфера** | Встроенный smoke / полный набор OBJ + MOS |
| **Загрузка своих OBJ** | Свой порядок 1…n (худшая → лучшая) |
| **Деградации** | Decimation / noise / smoothing / combined |
| **Ref vs self** | Якорь для нормировки 0–100 |
| **Корреляции** | PLCC, SROCC, Kendall τ с MOS |
| **Экспорт** | CSV, XLSX, графики |

---

## Метрики (кратко)

- **PLER** (legacy) и **PLER-2.1** (native DLL в `vendor/`)
- Геометрия: Chamfer, Hausdorff, F-score, MSE, AAD, …
- **Metro** — расстояния «точка — поверхность» (Hausdorff, RMS, mean) через PyMeshLab, в долях диагонали эталона
- **MSDM2 (MEPP2)** — эталонная реализация MSDM2 (`third_party/mepp2/bin/example_msdm2.exe`)
- **MSDM2** (порт), **3D-PSSIM**, **PointPCA+**, **PQI** — порты / композиты в `full_metrics.py`
- **PCQM** — официальный exe (с цветом) или геометрический fallback
- **GeodesicPSIM**, **HybridMQA**, **FMQM**, **CMDM** — NaN без текстур/цветов, прогон не рвётся

Направления (↑/↓) и детали: [docs/SCIENTIFIC_RESEARCH.md](docs/SCIENTIFIC_RESEARCH.md), [SETUP.md](SETUP.md).

---

## Структура

```
app.py                 — Streamlit UI
metrics_core.py        — PLER, геометрия, PLER-2.1
external_metrics.py    — обёртки внешних метрик
full_metrics.py        — MSDM2, PCQM, 3D-PSSIM, PointPCA+, PQI, Geodesic
ml_metrics.py          — HybridMQA / FMQM
vendor/pler_metric/    — PLER-2.1 Windows
third_party/*/bin/     — PCQM.exe, GeodesicPSIM.exe
data/qv_sphere/        — smoke Sphere_1/8/14
DataBase/              — ваш датасет моделей
scripts/setup_all.py   — установка «с нуля»
SETUP.md               — полная инструкция
tests/
docs/
```

---

## Тесты

```powershell
pytest tests\test_integration.py -q
```

---

## Лицензия и атрибуция

- PLER (baseline): `metrics/PLER/_Metric_PLER+/`
- PLER-2.1: vendored `vendor/pler_metric` (`pler.dll`)
- HybridMQA: [arshafiee/hybridmqa](https://github.com/arshafiee/hybridmqa) (CVPR 2025)
- FMQM: [yyyykf/FMQM](https://github.com/yyyykf/FMQM)
- GeodesicPSIM: [Qi-Yangsjtu/GeodesicPSIM](https://github.com/Qi-Yangsjtu/GeodesicPSIM)
- MSDM2 (MEPP2): [MEPP-team/MEPP2](https://github.com/MEPP-team/MEPP2), GPL-3.0-or-later — см. `third_party/mepp2/README.md`
- Metro: Cignoni et al., 1998; фильтр [PyMeshLab](https://github.com/cnr-isti-vclab/PyMeshLab)
- PCQM: [MEPP-team/PCQM](https://github.com/MEPP-team/PCQM)
