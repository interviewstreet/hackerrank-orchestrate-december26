import json
import sys
from pathlib import Path

CODE_DIR = Path(__file__).resolve().parent.parent
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

import config
from evaluation.evaluator import evaluate_all_cases
from main import run_pipeline


def write_evaluation_reports(run_summary: dict, eval_res: dict) -> None:
    # 1. evaluation/evaluation.md
    lines = [
        "# Evaluation Report — Scored Requests (500 Cases)",
        "",
        f"- **Total Scored Cases**: {eval_res['total']}",
        f"- **Passed**: {eval_res['passed']}",
        f"- **Failed**: {eval_res['failed']}",
        "",
        "Each case was checked for: (1) brief & scope evidence retrieval, (2) strict `as_of` cutoff filtering, "
        "(3) deterministic primary/secondary metric reconstruction, (4) A/B comparison validity, "
        "(5) creative evidence grounding, (6) primary objective alignment, (7) secondary limit compliance, "
        "(8) budget & cap reconciliation, (9) output JSON schema validity, and (10) provenance.",
        "",
        "| case_id | campaign_id | verdict | reason |",
        "| --- | --- | --- | --- |",
    ]
    for v in eval_res["verdicts"]:
        reason_clean = v["reason"].replace("|", "/").replace("\n", " ")
        lines.append(f"| {v['case_id']} | {v['campaign_id']} | {v['verdict']} | {reason_clean} |")

    config.EVALUATION_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 2. evaluation/usage_report.md
    u = run_summary["usage"]
    n_req = max(1, u["requests_processed"])
    tot_tok = u["input_tokens"] + u["output_tokens"]
    avg_tok = round(tot_tok / n_req, 2)
    avg_cost = round(u["estimated_cost_usd"] / n_req, 6)

    usage_lines = [
        "# Token Usage and Cost Report",
        "",
        "## Summary (Final Full-Dataset Run)",
        "",
        f"- **Requests Processed**: {u['requests_processed']}",
        f"- **Model Provider**: `{u['provider']}`",
        f"- **Model Name**: `{u['model']}`",
        f"- **Model Calls**: {u['model_calls']}",
        f"- **Input Tokens**: {u['input_tokens']}",
        f"- **Output Tokens**: {u['output_tokens']}",
        f"- **Total Tokens**: {tot_tok}",
        f"- **Average Tokens per Request**: {avg_tok}",
        f"- **Estimated Total Cost (USD)**: ${u['estimated_cost_usd']:.4f}",
        f"- **Estimated Cost per Request (USD)**: ${avg_cost:.6f}",
        "",
        "## Per-Model Breakdown",
        "",
        "| Provider | Model | Requests | Calls | Input Tokens | Output Tokens | Total Tokens | Est. Cost (USD) |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
        f"| {u['provider']} | {u['model']} | {u['requests_processed']} | {u['model_calls']} | {u['input_tokens']} | {u['output_tokens']} | {tot_tok} | ${u['estimated_cost_usd']:.4f} |",
        "",
        "## Notes",
        "",
        "- No external LLM API keys (`GEMINI_API_KEY`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`) were configured in the execution environment.",
        "- All 500 scored requests were processed by the deterministic, evidence-grounded engine (`evidence-engine-v1`), resulting in 0 external API calls, 0 external tokens, and $0.0000 API cost.",
    ]
    config.USAGE_REPORT_MD.write_text("\n".join(usage_lines) + "\n", encoding="utf-8")


def main() -> None:
    run_summary = run_pipeline(
        config.MARKETING_REQUESTS_CSV,
        config.OUTPUT_CSV,
        config.EVALUATION_DIR / "scored_traces.jsonl",
    )
    eval_res = evaluate_all_cases()
    write_evaluation_reports(run_summary, eval_res)
    print(json.dumps({
        "run": run_summary,
        "evaluation": {
            "total": eval_res["total"],
            "passed": eval_res["passed"],
            "failed": eval_res["failed"],
        },
    }, indent=2))


if __name__ == "__main__":
    main()
