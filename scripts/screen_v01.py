"""v0.1 scoring primitives. Inputs carry applicability and source provenance."""
from bisect import bisect_right
from hashlib import sha256
from math import isfinite
from pathlib import Path

import yaml


def load_config(path=Path("config/screening.v0.1.yaml")):
    body = path.read_bytes()
    config = yaml.safe_load(body)
    if config["version"] != "0.1" or not config["experimental"]:
        raise ValueError("Expected experimental v0.1 configuration")
    scores = config["score_anchors"]
    if len(scores) != 3 or sorted(set(scores)) != scores:
        raise ValueError("Invalid score anchors")
    if not 0 <= config["minimum_weight_coverage"] <= 1:
        raise ValueError("Invalid weight coverage")
    for team in config["teams"].values():
        if team.get("status") == "group_mapping_pending":
            continue
        if sum(metric["weight"] for metric in team.values()) != 100:
            raise ValueError("Team weights must sum to 100")
        for metric in team.values():
            oriented_anchors(metric)
            if not isfinite(metric["weight"]) or metric["weight"] <= 0:
                raise ValueError("Invalid metric weight")
    return config, sha256(body).hexdigest()


def oriented_anchors(metric):
    orientation = {"higher": 1, "lower": -1}[metric["direction"]]
    anchors = [orientation * value for value in metric["anchors"]]
    if len(anchors) != 3 or any(not isfinite(x) for x in anchors) or sorted(set(anchors)) != anchors:
        raise ValueError("Invalid metric anchors")
    return orientation, anchors


def interpolate(value, metric, config):
    if not isfinite(value):
        raise ValueError("Metric value must be finite")
    sign, anchors = oriented_anchors(metric)
    value *= sign
    scores = config["score_anchors"]
    position = bisect_right(anchors, value)
    if position == 0:
        return config["below_interest_score"]
    if position == len(anchors):
        return scores[-1]
    low = position - 1
    fraction = (value - anchors[low]) / (anchors[position] - anchors[low])
    return scores[low] + fraction * (scores[position] - scores[low])


def score_team(config, config_hash, team, metrics):
    definition = config["teams"][team]
    if definition.get("status") == "group_mapping_pending":
        return {"status": "group_mapping_pending", "score": None, "config_sha256": config_hash}
    eligible_weight = available_weight = weighted = 0
    report = {}
    for key, rule in definition.items():
        evidence = metrics.get(key, {"status": "missing", "reason": "missing_input"})
        status = evidence["status"]
        if status not in {"ok", "missing", "not_applicable"}:
            raise ValueError(f"Unexpected metric status for {key}: {status}")
        points = None
        if status != "not_applicable":
            eligible_weight += rule["weight"]
        if status == "ok":
            if not evidence.get("input_refs"):
                raise ValueError(f"Missing input provenance for {key}")
            points = interpolate(evidence["value"], rule, config)
            available_weight += rule["weight"]
            weighted += points * rule["weight"]
        elif not evidence.get("reason"):
            raise ValueError(f"Missing NA reason for {key}")
        report[key] = dict(evidence, points=points, weight=rule["weight"])
    coverage = available_weight / eligible_weight if eligible_weight else None
    status = "not_applicable" if coverage is None else "partial"
    if available_weight and coverage >= config["minimum_weight_coverage"]:
        status = "eligible"
    return dict(status=status, score=weighted / available_weight if available_weight else None,
                eligible_weight=eligible_weight, available_weight=available_weight,
                coverage=coverage, metrics=report, config_sha256=config_hash)


def cagr_percent(annual_values):
    if len(annual_values) < 2 or any(value is None or not isfinite(value) or value <= 0
                                     for value in annual_values):
        return None
    return 100 * ((annual_values[-1] / annual_values[0]) ** (1 / (len(annual_values) - 1)) - 1)


def drawdown_252_percent(split_adjusted_closes):
    if len(split_adjusted_closes) != 252 or any(
        value is None or not isfinite(value) or value <= 0 for value in split_adjusted_closes
    ):
        return None
    return 100 * (1 - split_adjusted_closes[-1] / max(split_adjusted_closes))
