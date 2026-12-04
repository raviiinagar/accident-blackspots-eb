"""The dashboard shows the headline numbers from validation.csv and every local link resolves (R6.4 AC1–AC2)."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "outputs" / "index.html"
VAL = ROOT / "outputs" / "tables" / "validation.csv"


@pytest.mark.skipif(not (PAGE.exists() and VAL.exists()), reason="run the pipeline first (python run_all.py)")
def test_dashboard_numbers_and_links():
    text = PAGE.read_text(encoding="utf-8")
    main = pd.read_csv(VAL).query("scenario == 'All sources'").set_index("list")["v_total"]
    for label in ["EB weighted excess", "Raw count 2016-19", "Raw count 2019"]:
        assert f"{main[label]:,.0f}" in text, label
    links = re.findall(r"""(?:src|href)=['"]([^'"#]+)['"]""", text)
    local = [u for u in links if not u.startswith(("http:", "https:"))]
    assert local, "no local links found"
    missing = [u for u in local if not (PAGE.parent / unquote(u)).exists()]
    assert missing == []
