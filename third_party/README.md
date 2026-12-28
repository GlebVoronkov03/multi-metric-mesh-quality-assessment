# Third-party backends

This folder holds optional external metric backends.

## Shipped with the repository

| Path | Purpose |
|------|---------|
| `pcqm/bin/PCQM.exe` + `L_data.txt` / `RegularGrid*.txt` | Official MEPP PCQM (Windows). Used when meshes have vertex colors. |
| `mepp2/bin/example_msdm2.exe` | Reference MSDM2 from MEPP2 (Windows x64). Source, build and license: `mepp2/README.md`. |
| `geodesicpsim/bin/GeodesicPSIM.exe` | Official GeodesicPSIM (Windows). Requires textures (PNG/JPG). |

## Cloned by `python scripts/setup_all.py` (or `setup_ml_metrics.py`)

| Directory | Source |
|-----------|--------|
| `hybridmqa/` | https://github.com/arshafiee/hybridmqa |
| `fmqm/` | https://github.com/yyyykf/FMQM |
| `geodesicpsim/` (full clone) | https://github.com/Qi-Yangsjtu/GeodesicPSIM — does not overwrite `bin/` |
| `pcqm/` (full clone) | https://github.com/MEPP-team/PCQM — does not overwrite `bin/` |

Checkpoint for HybridMQA is downloaded to `models/checkpoints/ckpt_TMQA_adapted.pth`.

If you rebuild PCQM yourself (Visual Studio + CMake ≥ 4):

```powershell
cmake -S third_party/pcqm -B third_party/pcqm/build -G "Visual Studio 17 2022" -A x64 "-DCMAKE_POLICY_VERSION_MINIMUM=3.5"
cmake --build third_party/pcqm/build --config Release
Copy-Item third_party/pcqm/build/Release/PCQM.exe third_party/pcqm/bin/
Copy-Item third_party/pcqm/resources/* third_party/pcqm/bin/
```
