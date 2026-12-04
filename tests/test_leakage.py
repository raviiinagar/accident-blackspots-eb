"""Leakage tests (constitution Art. 4; R9.1 AC1–AC2)."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
import pytest

from src import eb, model, sites
from src.config import load_config
from tests.test_units import _fit_acc

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def cfg():
    return load_config()


def test_site_building_rejects_validation_years(cfg):
    acc = _fit_acc(cfg)
    leaked = acc.copy()
    leaked.loc[leaked.index[:5], "year"] = 2020
    with pytest.raises(ValueError, match="LEAKAGE"):
        sites.assign_fit_accidents(leaked, cfg)


def test_model_rejects_validation_years(cfg):
    panel = pd.DataFrame({"year": [2019, 2021], "site_type": ["segment"] * 2})
    with pytest.raises(ValueError, match="LEAKAGE"):
        model.run(panel, cfg)


def test_eb_rejects_validation_years(cfg):
    panel = pd.DataFrame({"year": [2020], "site_id": ["S"], "n_all": [1], "n_severe": [0]})
    with pytest.raises(ValueError, match="LEAKAGE"):
        eb.run(panel, panel, pd.DataFrame(), pd.DataFrame(), cfg)


def test_validation_years_only_selected_in_validate_module():
    """`years.validate` may be read only in src/validate.py and run_all.py (R9.1 AC2)."""
    pattern = re.compile(r"""\[\s*["']validate["']\s*\]""")
    offenders = [p.name for p in (ROOT / "src").glob("*.py")
                 if p.name != "validate.py" and pattern.search(p.read_text(encoding="utf-8"))]
    assert offenders == []


def test_no_literal_validation_years_in_src():
    """No integer literal 2020/2021 drives pipeline logic (constitution Art. 4.4); text labels are allowed."""
    import ast
    offenders = []
    for p in (ROOT / "src").glob("*.py"):
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, int) and node.value in (2020, 2021):
                offenders.append(f"{p.name}:{node.lineno}")
    assert offenders == []
