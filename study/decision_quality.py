import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd  # noqa: E402

from study.analysis import md_table, specificity  # noqa: E402
from study.logger import read_jsonl  # noqa: E402

ASK_POLICY = "ask_when_unclear"


def default_specificity(record):
    """Share of the task's ambiguities that the first prompt already covers (a proxy)."""
    try:
        from study.tasks import load_task
        return specificity(record["prompts"][0], load_task(record["task_id"]))
    except Exception:
        return None


def decision_rows(records, variant, specificity_of=default_specificity):
    rows = []
    for r in records:
        if r.get("technical_failure") or r.get("free_form") or r.get("policy") != ASK_POLICY:
            continue
        s = specificity_of(r)
        if s is None:
            continue
        rows.append({
            "variant": variant,
            "asked": r["n_questions"] > 0,
            "needed": s < 1.0,
            "tokens": r["total_tokens"],
            "passed": bool(r.get("passed")),
        })
    return pd.DataFrame(rows)


def summarize_decisions(df):
    if df.empty:
        return pd.DataFrame()
    out = []
    for variant, g in df.groupby("variant"):
        tp = int((g.asked & g.needed).sum())
        fp = int((g.asked & ~g.needed).sum())
        fn = int((~g.asked & g.needed).sum())
        tn = int((~g.asked & ~g.needed).sum())
        solved = int(g.passed.sum())
        out.append({
            "variant": variant,
            "n": len(g),
            "asked_when_needed": tp,
            "asked_needlessly": fp,
            "missed": fn,
            "correctly_skipped": tn,
            "decision_accuracy": (tp + tn) / len(g),
            "precision": tp / (tp + fp) if tp + fp else float("nan"),
            "recall": tp / (tp + fn) if tp + fn else float("nan"),
            "success_rate": g.passed.mean(),
            "mean_tokens": g.tokens.mean(),
            "tokens_per_solved": g.tokens.sum() / solved if solved else float("nan"),
        })
    return pd.DataFrame(out)


def main():
    parser = argparse.ArgumentParser(description="How well does the self-judging policy decide when to ask?")
    parser.add_argument("--data", nargs="+", default=[
        "default=" + os.path.join("study_data", "simulation", "sessions.jsonl"),
        "cost_aware=" + os.path.join("study_data", "simulation_cost_aware", "sessions.jsonl"),
    ], help="label=path pairs")
    args = parser.parse_args()

    frames = []
    for item in args.data:
        label, path = item.split("=", 1)
        frames.append(decision_rows(read_jsonl(path), label))
    df = pd.concat([f for f in frames if not f.empty], ignore_index=True) if any(
        not f.empty for f in frames) else pd.DataFrame()
    if df.empty:
        print("No ask_when_unclear sessions found.")
        return

    report = "\n".join([
        "# Decision quality of the self-judging policy", "",
        "`needed` is a proxy: the first prompt left at least one of the task's labelled requirements "
        "unmentioned. Validate it by hand-coding a sample before relying on it.", "",
        md_table(summarize_decisions(df), digits=2), "",
    ])
    print(report)
    out_dir = os.path.join("study_data", "results_decisions")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "results.md"), "w") as f:
        f.write(report)
    print(f"Saved to {out_dir}/")


if __name__ == "__main__":
    main()