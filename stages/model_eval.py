"""Reusable metrics for the semantic ranking model benchmark."""


def compute_model_metrics(results: list[dict]) -> dict:
    total = len(results)
    correct = sum(row.get("predicted_priority") == row.get("expected_priority") for row in results)
    expected_push = sum(row.get("expected_priority") in {"P1", "P2", "P3"} for row in results)
    predicted_push_correct = sum(
        row.get("expected_priority") in {"P1", "P2", "P3"}
        and row.get("predicted_priority") in {"P1", "P2", "P3"}
        for row in results
    )
    expected_skip = sum(row.get("expected_priority") == "skip" for row in results)
    false_positives = sum(
        row.get("expected_priority") == "skip"
        and row.get("predicted_priority") != "skip"
        for row in results
    )
    return {
        "cases": total,
        "exact_accuracy": round(correct / total, 4) if total else 0,
        "eligible_recall": round(predicted_push_correct / expected_push, 4) if expected_push else 0,
        "hard_exclusion_precision": round((expected_skip - false_positives) / expected_skip, 4) if expected_skip else 1,
        "errors": sum(bool(row.get("error")) for row in results),
        "input_tokens": sum(int(row.get("input_tokens") or 0) for row in results),
        "output_tokens": sum(int(row.get("output_tokens") or 0) for row in results),
        "latency_seconds": round(sum(float(row.get("latency_seconds") or 0) for row in results), 3),
    }
