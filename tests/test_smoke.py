"""End-to-end smoke test on a synthetic ~10k-row CSV in a temp folder (R8.3 AC2)."""
from __future__ import annotations

import time
from pathlib import Path

import yaml
from pptx import Presentation

import run_all
from tests.synthetic import write_csv

ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_end_to_end_on_synthetic_data(tmp_path):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg["validation"]["bootstrap_resamples"] = 50
    cfg["model"]["min_sites_per_county"] = 5
    write_csv(tmp_path / cfg["paths"]["raw_csv"], n_target=10_000)
    cfg_path = tmp_path / "config.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg), encoding="utf-8")

    start = time.time()
    run_all.main(str(cfg_path))
    elapsed = time.time() - start

    out = tmp_path / "outputs"
    expected = ["tables/data_quality.csv", "tables/sites_summary.csv", "tables/model_fit.csv", "tables/model_choice.md",
                "tables/eb_ranking.csv", "tables/validation.csv", "tables/validation_summary.md",
                "figures/eps_choice.png", "figures/mean_variance.png", "figures/ranking_comparison.png",
                "figures/top50_map.png", "maps/top50.html", "maps/sites.html", "index.html"]
    missing = [e for e in expected if not (out / e).exists()]
    assert missing == []
    assert len(list((out / "site_sheets").glob("*.pdf"))) == 3
    assert 12 <= len(Presentation(str(tmp_path / "deck" / "blackspots.pptx")).slides) <= 15
    assert elapsed < 120, f"smoke run took {elapsed:.0f}s"
