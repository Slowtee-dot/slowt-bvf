import math

import pytest

from app.predictions import brier_score, ensemble_probabilities, log_loss, market_probabilities, poisson_prob


def test_poisson_mass_is_normalized_and_markets_are_complements():
    assert math.isclose(sum(poisson_prob(1.7, k) for k in range(40)), 1.0, abs_tol=1e-10)
    markets = market_probabilities(1.4, 1.1, rho=-0.08)
    assert math.isclose(markets["over_1_5"] + markets["under_1_5"], 1.0)
    assert math.isclose(markets["btts_yes"] + markets["btts_no"], 1.0)
    assert math.isclose(markets["home_win"] + markets["draw"] + markets["away_win"], 1.0)


def test_ensemble_has_complete_required_markets():
    independent = market_probabilities(1.3, 1.2, rho=0)
    corrected = market_probabilities(1.3, 1.2, rho=-0.05)
    combined = ensemble_probabilities(independent, corrected)
    assert combined["over_2_5"] == pytest.approx(
        0.4 * independent["over_2_5"] + 0.6 * corrected["over_2_5"]
    )
    assert len(combined["correct_score"]) == 5
    assert set(combined["double_chance"]) == {"home_or_draw", "away_or_draw", "home_or_away"}


def test_metrics_reject_empty_or_mismatched_data():
    with pytest.raises(ValueError):
        brier_score([], [])
    with pytest.raises(ValueError):
        log_loss([0.5], [])
