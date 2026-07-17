import unittest

from stages.model_eval import compute_model_metrics
from benchmark_models import PROMPT


class ModelEvalTests(unittest.TestCase):
    def test_benchmark_prompt_renders_literal_json_contract(self):
        prompt = PROMPT.format(title="Backend Engineer", family="backend", description="Go APIs")
        self.assertIn('{"priority":"P1|P2|P3"}', prompt)

    def test_metrics_report_quality_usage_and_latency(self):
        metrics = compute_model_metrics([
            {"expected_priority": "P2", "predicted_priority": "P2", "input_tokens": 10, "output_tokens": 2, "latency_seconds": 0.5},
            {"expected_priority": "skip", "predicted_priority": "skip", "input_tokens": 0, "output_tokens": 0, "latency_seconds": 0},
            {"expected_priority": "P1", "predicted_priority": "P3", "input_tokens": 12, "output_tokens": 3, "latency_seconds": 0.7},
        ])

        self.assertEqual(metrics["exact_accuracy"], 0.6667)
        self.assertEqual(metrics["eligible_recall"], 1)
        self.assertEqual(metrics["hard_exclusion_precision"], 1)
        self.assertEqual(metrics["input_tokens"], 22)
        self.assertEqual(metrics["latency_seconds"], 1.2)


if __name__ == "__main__":
    unittest.main()
