"""Statistical scoreline model for virtual football fixtures."""

from __future__ import annotations

import math
from collections.abc import Sequence


def poisson_prob(lam: float, goals: int) -> float:
    if lam < 0 or goals < 0:
        raise ValueError("lambda and goals must be non-negative")
    if lam == 0:
        return 1.0 if goals == 0 else 0.0
    return math.exp(-lam + goals * math.log(lam) - math.lgamma(goals + 1))


def _score_matrix(home_lambda: float, away_lambda: float, rho: float, max_goals: int) -> list[list[float]]:
    home = [poisson_prob(home_lambda, i) for i in range(max_goals + 1)]
    away = [poisson_prob(away_lambda, i) for i in range(max_goals + 1)]
    matrix = [[h * a for a in away] for h in home]
    if max_goals >= 1:
        # Dixon-Coles low-score correction: 00/11 increase and 01/10 decrease
        # when rho is negative. Clamp invalid corrections to preserve a valid PMF.
        factors = {
            (0, 0): 1 - home_lambda * away_lambda * rho,
            (0, 1): 1 + home_lambda * rho,
            (1, 0): 1 + away_lambda * rho,
            (1, 1): 1 - rho,
        }
        for (h, a), factor in factors.items():
            matrix[h][a] *= max(0.0, factor)
    total = sum(map(sum, matrix))
    if total <= 0:
        raise ValueError("score distribution has no probability mass")
    return [[p / total for p in row] for row in matrix]


def market_probabilities(
    home_lambda: float,
    away_lambda: float,
    rho: float = -0.05,
    max_goals: int = 10,
) -> dict[str, object]:
    if not (0.05 <= home_lambda <= 8 and 0.05 <= away_lambda <= 8):
        raise ValueError("expected goals must be between 0.05 and 8")
    matrix = _score_matrix(home_lambda, away_lambda, rho, max_goals)
    home_win = draw = away_win = over15 = over25 = btts = 0.0
    total_goals: dict[str, float] = {}
    home_goals: dict[str, float] = {}
    away_goals: dict[str, float] = {}
    scores: list[dict[str, object]] = []
    for h, row in enumerate(matrix):
        home_goals[str(h)] = sum(row)
        for a, probability in enumerate(row):
            away_goals[str(a)] = away_goals.get(str(a), 0.0) + probability
            goals = h + a
            total_goals[str(goals)] = total_goals.get(str(goals), 0.0) + probability
            home_win += probability if h > a else 0.0
            draw += probability if h == a else 0.0
            away_win += probability if h < a else 0.0
            over15 += probability if goals >= 2 else 0.0
            over25 += probability if goals >= 3 else 0.0
            btts += probability if h > 0 and a > 0 else 0.0
            scores.append({"score": f"{h}-{a}", "probability": probability})
    # Truncated tail means market probabilities are conditional on the shown
    # 0..max_goals grid, normalized above, and all outputs sum to 1 where paired.
    scores.sort(key=lambda item: float(item["probability"]), reverse=True)
    return {
        "over_1_5": over15,
        "over_2_5": over25,
        "btts_yes": btts,
        "btts_no": 1.0 - btts,
        "under_1_5": 1.0 - over15,
        "under_2_5": 1.0 - over25,
        "home_win": home_win,
        "draw": draw,
        "away_win": away_win,
        "double_chance": {
            "home_or_draw": home_win + draw,
            "away_or_draw": away_win + draw,
            "home_or_away": home_win + away_win,
        },
        "correct_score": scores[:5],
        "total_goals": total_goals,
        "home_team_goals": home_goals,
        "away_team_goals": away_goals,
    }


def expected_goals(
    home_team: str,
    away_team: str,
    historical_results: Sequence[dict[str, object]],
) -> tuple[float, float]:
    """Estimate lambdas with league-average shrinkage from supplied virtual results."""
    league_home = [float(r["home_goals"]) for r in historical_results]
    league_away = [float(r["away_goals"]) for r in historical_results]
    if not league_home:
        return 1.35, 1.15
    avg_home = sum(league_home) / len(league_home)
    avg_away = sum(league_away) / len(league_away)
    # Small samples remain close to the observed competition baseline.
    home_for = [float(r["home_goals"]) for r in historical_results if r["home_team"] == home_team]
    away_against = [float(r["away_goals"]) for r in historical_results if r["away_team"] == away_team]
    away_for = [float(r["away_goals"]) for r in historical_results if r["away_team"] == away_team]
    home_against = [float(r["home_goals"]) for r in historical_results if r["home_team"] == home_team]
    def shrunk(values: list[float], baseline: float) -> float:
        return (sum(values) + 3.0 * baseline) / (len(values) + 3.0)
    home_attack = shrunk(home_for, avg_home) / max(avg_home, 0.1)
    away_defence = shrunk(away_against, avg_home) / max(avg_home, 0.1)
    away_attack = shrunk(away_for, avg_away) / max(avg_away, 0.1)
    home_defence = shrunk(home_against, avg_away) / max(avg_away, 0.1)
    return (
        max(0.05, min(8.0, avg_home * home_attack * away_defence)),
        max(0.05, min(8.0, avg_away * away_attack * home_defence)),
    )


def brier_score(predicted: Sequence[float], actual: Sequence[int]) -> float:
    if len(predicted) != len(actual) or not predicted:
        raise ValueError("predicted and actual must have the same non-zero length")
    return sum((p - y) ** 2 for p, y in zip(predicted, actual)) / len(predicted)


def log_loss(predicted: Sequence[float], actual: Sequence[int]) -> float:
    if len(predicted) != len(actual) or not predicted:
        raise ValueError("predicted and actual must have the same non-zero length")
    eps = 1e-15
    return -sum(y * math.log(max(eps, p)) + (1 - y) * math.log(max(eps, 1 - p))
                for p, y in zip(predicted, actual)) / len(predicted)


def ensemble_probabilities(poisson: dict[str, object], dixon_coles: dict[str, object],
                           poisson_weight: float = 0.4) -> dict[str, object]:
    """Weighted ensemble; both models share lambdas, but different low-score handling."""
    if not 0 <= poisson_weight <= 1:
        raise ValueError("poisson_weight must be between 0 and 1")
    weight_dc = 1 - poisson_weight
    result: dict[str, object] = {}
    for key in ("over_1_5", "over_2_5", "btts_yes", "home_win", "draw", "away_win"):
        result[key] = poisson_weight * float(poisson[key]) + weight_dc * float(dixon_coles[key])
    for yes, no in (("over_1_5", "under_1_5"), ("over_2_5", "under_2_5"),
                    ("btts_yes", "btts_no")):
        result[no] = 1 - float(result[yes])
    result["double_chance"] = {
        "home_or_draw": float(result["home_win"]) + float(result["draw"]),
        "away_or_draw": float(result["away_win"]) + float(result["draw"]),
        "home_or_away": float(result["home_win"]) + float(result["away_win"]),
    }
    result["correct_score"] = dixon_coles["correct_score"]
    result["total_goals"] = dixon_coles["total_goals"]
    result["home_team_goals"] = dixon_coles["home_team_goals"]
    result["away_team_goals"] = dixon_coles["away_team_goals"]
    return result
