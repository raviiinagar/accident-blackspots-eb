"""The real deck has 12–15 slides and shows the headline numbers from validation.csv (R8.4 AC1–AC2)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "deck" / "blackspots.pptx"
VAL = ROOT / "outputs" / "tables" / "validation.csv"


@pytest.mark.skipif(not (DECK.exists() and VAL.exists()), reason="run the pipeline first (python run_all.py)")
def test_deck_matches_tables():
    prs = Presentation(str(DECK))
    assert 12 <= len(prs.slides) <= 15
    text = " ".join(sh.text_frame.text for s in prs.slides for sh in s.shapes if sh.has_text_frame)
    main = pd.read_csv(VAL).query("scenario == 'All sources'").set_index("list")["v_total"]
    for label in ["EB weighted excess", "Raw count 2016-19", "Raw count 2019"]:
        assert f"{main[label]:,.0f}" in text, label
