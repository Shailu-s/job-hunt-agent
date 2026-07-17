"""Benchmark candidate OpenAI ranking models on the committed coverage fixture."""

import argparse
import json
import os
from pathlib import Path
import time

from dotenv import load_dotenv
from openai import OpenAI

from stages.model_eval import compute_model_metrics
from stages.qualification import qualify_job


DEFAULT_MODELS = ("gpt-4o-mini", "gpt-5.6-luna", "gpt-5.6-terra")
FIXTURE = Path("tests/fixtures/coverage_benchmark.json")
PROMPT = """Rank this published job for a candidate with 6 years of backend and blockchain experience.
Candidate languages: Go, Python, JavaScript, TypeScript, Node.js, Rust, Solidity.
Candidate domains: APIs, databases, distributed systems, P2P, Geth, EVM, DeFi, smart contracts, rollups.
Use P1 for an exceptional direct match, P2 for a strong match, and P3 for a relevant role worth review.
Return only JSON: {{\"priority\":\"P1|P2|P3\"}}.

Title: {title}
Role family: {family}
Description: {description}
"""


def _predict(client: OpenAI, model: str, case: dict, family: str) -> tuple[str, dict]:
    started = time.monotonic()
    kwargs = {
        "model": model,
        "input": PROMPT.format(
            title=case["title"], family=family, description=case["description"]
        ),
        "max_output_tokens": 100,
    }
    if model.startswith("gpt-5.6"):
        kwargs["reasoning"] = {"effort": "low"}
    response = client.responses.create(**kwargs)
    payload = json.loads(response.output_text.strip().removeprefix("```json").removesuffix("```").strip())
    usage = response.usage
    return payload["priority"], {
        "input_tokens": getattr(usage, "input_tokens", 0),
        "output_tokens": getattr(usage, "output_tokens", 0),
        "latency_seconds": round(time.monotonic() - started, 3),
    }


def benchmark(models: list[str]) -> dict:
    load_dotenv()
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    cases = json.loads(FIXTURE.read_text())
    report = {"models": {}}
    for model in models:
        rows = []
        for case in cases:
            qualification = qualify_job(case)
            row = {"id": case["id"], "expected_priority": case["expected_priority"]}
            if not qualification.qualified:
                row["predicted_priority"] = "skip"
            else:
                try:
                    predicted, usage = _predict(client, model, case, qualification.role.family)
                    row.update(usage)
                    row["predicted_priority"] = predicted
                except Exception as error:
                    row.update({"predicted_priority": "P3", "error": f"{type(error).__name__}: {error}"})
            rows.append(row)
        report["models"][model] = {"metrics": compute_model_metrics(rows), "cases": rows}
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(DEFAULT_MODELS))
    parser.add_argument("--output", default="generated/model_benchmark.json")
    args = parser.parse_args()
    report = benchmark(args.models)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2))
    print(json.dumps({model: data["metrics"] for model, data in report["models"].items()}, indent=2))


if __name__ == "__main__":
    main()
