"""Reproducible, cache-first evaluation for Baseline versus JobShield."""

from __future__ import annotations

import argparse
import json
import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score

from decision import JobLabel, label_for_score
from pipeline import run_jobshield_pipeline


ROOT = Path(__file__).resolve().parent
DATASET_PATH = ROOT / "datasets" / "jobshield_eval_v1.jsonl"
DEFAULT_CACHE_PATH = ROOT / "datasets" / "jobshield_eval_v1_predictions.jsonl"
LABELS = [label.value for label in JobLabel]


def load_dataset(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def load_cache(path: Path = DEFAULT_CACHE_PATH) -> Dict[str, Dict[str, Any]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as file:
        return {row["job_id"]: row for line in file if (row := json.loads(line))}


def save_cache(rows: Iterable[Dict[str, Any]], path: Path = DEFAULT_CACHE_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")


def _baseline_label(verdict: str, score: int) -> str:
    normalized = verdict.upper()
    if "HIGH" in normalized:
        return JobLabel.SCAM.value
    if "LOW" in normalized:
        return JobLabel.LEGIT.value
    return label_for_score(score).value


def evaluate_dataset(
    dataset_path: Path = DATASET_PATH,
    cache_path: Path = DEFAULT_CACHE_PATH,
    *,
    run_missing: bool = False,
) -> Dict[str, Any]:
    """Evaluate cached predictions, optionally filling missing predictions via Gemini."""
    records = load_dataset(dataset_path)
    cache = load_cache(cache_path)
    changed = False

    if run_missing:
        for record in records:
            if record["job_id"] in cache and "error" not in cache[record["job_id"]]:
                continue
            try:
                output = run_jobshield_pipeline(record["text"])
                cache[record["job_id"]] = {
                    "job_id": record["job_id"],
                    "baseline_score": output.baseline.risk_score,
                    "baseline_label": _baseline_label(output.baseline.verdict, output.baseline.risk_score),
                    "jobshield_score": output.review_decision.final_risk_score,
                    "jobshield_label": output.review_decision.classification.value,
                    "confidence_score": output.review_decision.confidence_score,
                    "human_review_required": output.review_decision.human_review_required,
                    "baseline_latency_sec": output.baseline_execution_time_sec,
                    "jobshield_latency_sec": output.workflow_execution_time_sec,
                    "model": os.getenv("GEMINI_MODEL", "unknown"),
                    "evaluated_at": datetime.now(timezone.utc).isoformat(),
                }
            except Exception as error:
                cache[record["job_id"]] = {
                    "job_id": record["job_id"],
                    "error": str(error),
                    "error_category": _error_category(error),
                    "evaluated_at": datetime.now(timezone.utc).isoformat(),
                }
            changed = True
            # Persist each case so quota/network interruptions do not lose completed work.
            save_cache(cache.values(), cache_path)

    joined = [
        (record, cache[record["job_id"]])
        for record in records
        if record["job_id"] in cache and "error" not in cache[record["job_id"]]
    ]
    result: Dict[str, Any] = {
        "dataset": dataset_path.name,
        "dataset_size": len(records),
        "evaluated_count": len(joined),
        "pending_count": len(records) - len(joined),
        "error_count": sum("error" in row for row in cache.values()),
        "error_categories": _error_counts(cache.values()),
        "cache_path": str(cache_path),
        "models": sorted({row.get("model", "unknown") for _, row in joined}),
        "baseline": _metrics(joined, "baseline_label"),
        "jobshield": _metrics(joined, "jobshield_label"),
        "latency": {
            "baseline_mean_sec": _mean(row.get("baseline_latency_sec") for _, row in joined),
            "jobshield_mean_sec": _mean(row.get("jobshield_latency_sec") for _, row in joined),
        },
        "by_category": _group_metrics(joined, "category"),
        "by_difficulty": _group_metrics(joined, "difficulty"),
        "records": [
            {**record, **{key: value for key, value in prediction.items() if key != "job_id"}}
            for record, prediction in joined
        ],
    }
    return result


def _metrics(joined: List[Any], prediction_key: str) -> Dict[str, Any]:
    actual = [record["ground_truth"] for record, _ in joined]
    predicted = [prediction[prediction_key] for _, prediction in joined]
    binary_actual = [label == JobLabel.SCAM.value for label in actual]
    binary_predicted = [label == JobLabel.SCAM.value for label in predicted]
    return {
        "accuracy": accuracy_score(actual, predicted) if actual else None,
        "precision": precision_score(binary_actual, binary_predicted, zero_division=0) if actual else None,
        "recall": recall_score(binary_actual, binary_predicted, zero_division=0) if actual else None,
        "f1": f1_score(binary_actual, binary_predicted, zero_division=0) if actual else None,
        "false_positive_rate": _false_positive_rate(binary_actual, binary_predicted),
        "false_negative_rate": _false_negative_rate(binary_actual, binary_predicted),
        "confusion_matrix": confusion_matrix(actual, predicted, labels=LABELS).tolist() if actual else [],
        "labels": LABELS,
        "human_review_rate": (
            sum(row.get("human_review_required", False) for _, row in joined) / len(joined)
            if joined and prediction_key == "jobshield_label"
            else None
        ),
    }


def _false_positive_rate(actual: List[bool], predicted: List[bool]) -> Optional[float]:
    negatives = sum(not value for value in actual)
    return sum(not a and p for a, p in zip(actual, predicted)) / negatives if negatives else None


def _false_negative_rate(actual: List[bool], predicted: List[bool]) -> Optional[float]:
    positives = sum(actual)
    return sum(a and not p for a, p in zip(actual, predicted)) / positives if positives else None


def _mean(values: Iterable[Optional[float]]) -> Optional[float]:
    available = [value for value in values if value is not None]
    return sum(available) / len(available) if available else None


def _error_category(error: Exception) -> str:
    message = str(error).lower()
    if "429" in message or "quota" in message:
        return "quota"
    if "timeout" in message or "deadline" in message:
        return "timeout"
    if re.search(r"\b(401|403)\b", message) or "api key" in message:
        return "authentication"
    if "validation" in message or "json" in message or "schema" in message:
        return "structured_output"
    return "other"


def _error_counts(rows: Iterable[Dict[str, Any]]) -> Dict[str, int]:
    counts: Dict[str, int] = defaultdict(int)
    for row in rows:
        if "error" in row:
            counts[row.get("error_category", "other")] += 1
    return dict(counts)


def _group_metrics(joined: List[Any], field: str) -> Dict[str, Any]:
    groups = defaultdict(list)
    for record, prediction in joined:
        groups[record[field]].append((record, prediction))
    return {
        name: {
            "baseline": _metrics(rows, "baseline_label"),
            "jobshield": _metrics(rows, "jobshield_label"),
        }
        for name, rows in groups.items()
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Evaluate cached JobShield predictions.")
    parser.add_argument("--run-missing", action="store_true", help="Call Gemini for records not in the cache.")
    parser.add_argument("--dataset", type=Path, default=DATASET_PATH)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    args = parser.parse_args()
    print(json.dumps(evaluate_dataset(args.dataset, args.cache, run_missing=args.run_missing), indent=2))