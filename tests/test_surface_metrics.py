"""Тесты метрик Metro и MSDM2 (MEPP2)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest
import trimesh

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import external_metrics
import full_metrics
import metrics_core as mc

METRO = list(mc.METRO_METRICS)
needs_exe = pytest.mark.skipif(full_metrics.find_msdm2_exe() is None, reason="нет example_msdm2")


@pytest.fixture()
def cubes(tmp_path):
    """Единичный куб, он же с другой сеткой и сдвинутый на 0.1."""
    cube = trimesh.creation.box((1, 1, 1))
    fine = cube.subdivide().subdivide()
    moved = cube.copy()
    moved.apply_translation((0.1, 0, 0))
    out = {}
    for name, mesh in (("cube", cube), ("fine", fine), ("сдвиг", moved)):
        out[name] = str(tmp_path / f"{name}.obj")
        mesh.export(out[name])
    return out


def test_new_metrics_are_registered():
    for name in METRO + ["MSDM2 (MEPP2)"]:
        assert name in mc.ALL_METRICS
        assert mc.METRIC_DIRECTION[name] == "lower"
        assert name in mc.METRIC_THEORETICAL_BOUNDS
    assert "MSDM2 (MEPP2)" in external_metrics.EXTERNAL_COMPUTE_MAP


def test_metro_ignores_retessellation(cubes):
    res = mc.compute_selected_metrics(cubes["cube"], cubes["fine"], METRO)
    assert set(res) == set(METRO)
    assert max(res.values()) < 1e-6
    # у вершинной метрики на той же паре ошибка ненулевая
    assert mc.compute_classic_metrics(cubes["cube"], cubes["fine"])["Chamfer (mm)"] > 1


def test_metro_known_shift_and_non_ascii_path(cubes):
    res = mc.compute_metro(cubes["cube"], cubes["сдвиг"])
    assert res["Metro Hausdorff"] == pytest.approx(0.1 / math.sqrt(3), rel=1e-3)
    assert 0 < res["Metro mean"] <= res["Metro RMS"] <= res["Metro Hausdorff"]


def test_metro_failure_gives_nan(tmp_path):
    bad = tmp_path / "bad.obj"
    bad.write_text("# empty\n")
    res = mc.compute_selected_metrics(str(bad), str(bad), METRO)
    assert all(math.isnan(res[k]) for k in METRO)


def test_msdm2_missing_binary_is_nan_not_port(cubes, monkeypatch):
    monkeypatch.setattr(full_metrics, "find_msdm2_exe", lambda: None)
    assert math.isnan(full_metrics.compute_msdm2_mepp2(cubes["cube"], cubes["fine"]))


@needs_exe
def test_msdm2_mepp2_reference_values(tmp_path):
    ref = trimesh.creation.icosphere(subdivisions=4)
    noisy = ref.copy()
    noisy.vertices = noisy.vertices + np.random.default_rng(0).normal(0, 0.01, noisy.vertices.shape)
    a, b = str(tmp_path / "a.obj"), str(tmp_path / "b.obj")
    ref.export(a)
    noisy.export(b)
    names = ["MSDM2 (MEPP2)"]
    same = mc.compute_selected_metrics(a, a, names, external_module=external_metrics)
    diff = mc.compute_selected_metrics(a, b, names, external_module=external_metrics)
    assert same["MSDM2 (MEPP2)"] == pytest.approx(0.0, abs=1e-6)
    assert 0.1 < diff["MSDM2 (MEPP2)"] <= 1.0
