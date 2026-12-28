# SETUP — установка и эксплуатация (Windows 11)

Подробная инструкция для машины, на которой этого проекта ещё нет. Цель: клон → setup → Streamlit → smoke или полный прогон.

Репозиторий: [multi-metric-mesh-quality-assessment](https://github.com/GlebVoronkov03/multi-metric-mesh-quality-assessment)

---

## 1. Требования

| Компонент | Нужен для | Примечание |
|-----------|-----------|------------|
| **Windows 10/11 x64** | всё | Проверено на Win11 |
| **Python 3.10+** (рекомендуется 3.11) | приложение | [python.org](https://www.python.org/downloads/) — галочка «Add to PATH» |
| **Git** | клон + third_party | [git-scm.com](https://git-scm.com/) |
| **≥ 8 GB RAM** (лучше 16+) | полный QV / крупные меши | Sphere_14 ~40 MB OBJ |
| **Интернет** | первый setup | torch, HF checkpoint, клоны GitHub |
| **Visual Studio Build Tools** | только если нет `third_party/pcqm/bin/PCQM.exe` | В репозитории exe уже лежит |
| **CUDA / GPU** | ускорение HybridMQA | Опционально; CPU тоже работает, медленнее |
| **pytorch3d** | полный HybridMQA inference | На Windows часто **нет** pip-колеса → HybridMQA = NaN, остальные метрики считают |

---

## 2. Установка с нуля

Откройте PowerShell:

```powershell
git clone https://github.com/GlebVoronkov03/multi-metric-mesh-quality-assessment.git
cd multi-metric-mesh-quality-assessment

python -m venv venv
.\venv\Scripts\Activate.ps1

python scripts\setup_all.py
```

`setup_all.py` делает:

1. `pip install -r requirements.txt`
2. `pip install -e vendor` — **PLER-2.1** (`pler.dll` + Python-обёртка)
3. клон HybridMQA / FMQM / GeodesicPSIM / PCQM в `third_party/` (**не затирает** `bin/`)
4. скачивание `models/checkpoints/ckpt_TMQA_adapted.pth`
5. установка torch / torchvision / torch_geometric

Если политика выполнения скриптов запрещает activate:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

---

## 3. Запуск приложения

```powershell
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

Браузер: обычно `http://localhost:8501`.

---

## 4. Smoke-проверка (то, что уже в git)

В репозитории лежат только:

- `data/qv_sphere/Sphere_1.obj`
- `data/qv_sphere/Sphere_8.obj`
- `data/qv_sphere/Sphere_14.obj` — эталон
- `data/mos.csv`
- мелкие эталоны: `data/high_quality/stanford-bunny.obj`, `suzanne.obj`, `teapot.obj`

В UI:

1. Режим **QV-сфера** → встроенный датасет  
2. Выберите нужные метрики (для быстрого теста можно снять самые тяжёлые)  
3. **Запустить расчёт**

Ожидание без текстур:

| Метрика | На smoke QV |
|---------|-------------|
| Legacy PLER, PLER-2.1, Chamfer, Hausdorff, F-score, … | число |
| Metro Hausdorff / RMS / mean, MSDM2 (MEPP2) | число |
| MSDM2, 3D-PSSIM, PointPCA+, PQI, PCQM (fallback) | число |
| HybridMQA, FMQM, GeodesicPSIM, CMDM | **NaN** + одно предупреждение (нет PNG / цветов) |

Пайплайн из‑за NaN **не останавливается**.

---

## 5. Полный прогон датасета QV-сфера

1. Скопируйте недостающие файлы `Sphere_2.obj` … `Sphere_13.obj` в `data/qv_sphere/`  
   (на машине разработчика они уже могут лежать локально и не коммитятся из‑за размера).
2. Перезапустите Streamlit при необходимости.
3. Режим QV-сфера → все пары + автоматически **ref vs self**.
4. Результаты: вкладки сырых/нормированных метрик, корреляции с MOS, графики; CSV в `results/`.

Первый полный прогон на CPU может занять **десятки минут** (PLER ray casting на крупных мешах).

---

## 6. Свой корпус 3D-моделей

| Куда положить | Зачем |
|---------------|--------|
| **`DataBase/`** | Ваш датасет OBJ (папка в git пустая, только `.gitkeep`) |
| **`data/high_quality/`** | Эталоны для режима «свои модели» + автодеградации |
| UI → загрузка OBJ | Разовые пары / свой QV-порядок |
| `data/textures/<имя_модели>/` | PNG/JPG для FMQM / GeodesicPSIM / HybridMQA |

Крупные HQ-меши (`bust`, рельеф и т.п.) **не** входят в git (лимит GitHub 100 MB) — копируйте их вручную в `data/high_quality/` или `DataBase/`.

---

## 7. Метрики: что «полное», что порт, что NaN

| Метрика | Направление | Бэкенд |
|---------|-------------|--------|
| PLER geometry / TSI / PLER-2.0 complex | ↑ | legacy `metrics/PLER/_Metric_PLER+/` |
| PLER-2.1 geometry / raw | ↑ | `vendor/pler_metric` + `pler.dll` |
| Metro Hausdorff / RMS / mean | ↓ | PyMeshLab, 200 000 точек в каждую сторону; доля диагонали эталона |
| MSDM2 (MEPP2) | ↓ | эталонный `third_party/mepp2/bin/example_msdm2.exe`; без него NaN |
| MSDM2 | ↓ | порт кривизны (`full_metrics.py`), шкала не совпадает с MSDM2 (MEPP2) |
| PCQM | ↓ | `third_party/pcqm/bin/PCQM.exe` при наличии цветов; иначе fallback |
| PQI | ↓ | `0.6*PCQM + 0.4*MSDM2` |
| 3D-PSSIM | ↑ | порт depth+normal |
| PointPCA+ | ↑ | локальные PCA-признаки |
| GeodesicPSIM | ↑ | `third_party/geodesicpsim/bin/GeodesicPSIM.exe` + текстуры |
| HybridMQA | ↑ | torch + ckpt + желательно pytorch3d + текстуры |
| FMQM | ↑ | репозиторий + текстуры |
| CMDM | ↓ | упрощённый путь; нужны реальные vertex colors |

Якорная нормировка в UI: **100 = эталон vs себя**, **0 = худшая искажённая** в группе.

---

## 8. Повторный / частичный setup

```powershell
# только ML-бэкенды и checkpoint
python scripts\setup_ml_metrics.py

# только HybridMQA
python scripts\setup_ml_metrics.py --hybridmqa-only
```

Путь к checkpoint можно задать в боковой панели Streamlit или переменной окружения `HYBRIDMQA_CKPT`.

---

## 9. Типичные проблемы

| Симптом | Что сделать |
|---------|-------------|
| `streamlit` не найден | Активируйте `venv` или `.\venv\Scripts\streamlit.exe run app.py` |
| Порт 8501 занят | `streamlit run app.py --server.port 8502` |
| PLER-2.1 = NaN | `pip install -e vendor`, проверьте `vendor/pler_metric/_native/windows-x64/pler.dll` |
| HybridMQA = NaN | Нет текстуры **или** нет pytorch3d — ожидаемо на голой геометрии / Win без сборки |
| MSDM2 (MEPP2) = NaN | Нет `third_party/mepp2/bin/example_msdm2.exe` (или задайте `MSDM2_EXE`); лимит времени — `MSDM2_TIMEOUT`, по умолчанию 3600 с |
| PCQM = fallback warning | Нет цветов вершин — нормально; exe при этом может быть на месте |
| Очень долго «Подготовка…» | Идёт тяжёлая метрика; смотрите прогресс по парам в UI |
| Нет Sphere_2…13 в списке | Их нет в lean-клоне — скопируйте OBJ в `data/qv_sphere/` |
| CMake / PCQM сборка | Нужна только если удалили `third_party/pcqm/bin/PCQM.exe`; см. `third_party/README.md` |

---

## 10. Тесты

```powershell
.\venv\Scripts\Activate.ps1
pytest tests\test_integration.py -q
```

---

## 11. Структура каталогов (кратко)

```
app.py                 Streamlit UI
metrics_core.py        PLER + геометрия + PLER-2.1
external_metrics.py    обёртки внешних метрик
full_metrics.py        MSDM2, PCQM, 3D-PSSIM, PointPCA+, PQI, Geodesic
ml_metrics.py          HybridMQA / FMQM subprocess
vendor/pler_metric/    PLER-2.1 Windows
third_party/*/bin/     PCQM.exe, GeodesicPSIM.exe, example_msdm2.exe
data/qv_sphere/        smoke Sphere_1/8/14 (+ полный набор вручную)
DataBase/              ваш датасет моделей
scripts/setup_all.py   одна команда установки
SETUP.md               этот файл
README.md              краткий обзор
```
