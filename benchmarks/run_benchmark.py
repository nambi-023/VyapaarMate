"""Benchmark: naive keyword matching vs the real Superlinked SIE retrieval.

Both systems read the SAME labelled rows from ``benchmarks/dataset.json`` and are
scored with the same decision thresholds, so the comparison is like for like.

Honesty rules baked into this script:
  * the labels were written by the agent and need human review before any
    accuracy number is quoted outside this repository;
  * the SIE arm uses the real API (``SIE_API_KEY`` from ``.env``) and any failure
    is reported as an error, never silently scored as a wrong answer;
  * the SIE arm runs the engine's own path - extraction, retrieval, decision -
    so pack traps are judged with the pack rules the desk actually applies;
  * quantity extraction is NOT measured here - the engine still takes quantity
    as an argument, so ``expected_qty`` is recorded but unscored;
  * the keyword arm is a short baseline written for this comparison, not a
    product feature.

Usage:  .venv/bin/python benchmarks/run_benchmark.py
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)  # matcher.py opens "products.json" relative to the working directory

from config import (  # noqa: E402  (path setup must happen first)
    BENCHMARK_DATASET_PATH,
    BENCHMARK_REPORT_PATH,
    CATALOGUE_PATH,
    CONFIRM_THRESHOLD,
    MATCH_THRESHOLD,
    SIE_MODEL,
)

TOKEN = re.compile(r"[0-9a-z\u0b80-\u0bff]+")

# Units, counts and Tamil quantifiers carry no product identity; both systems may
# ignore them. Nothing here knows about brands.
STOPWORDS = {
    "and", "the", "of", "for", "with", "please", "packet", "packets", "pack",
    "packs", "kg", "kgs", "kilo", "kilos", "gm", "gms", "gram", "grams", "g",
    "l", "ltr", "litre", "litres", "liter", "liters", "ml", "pcs", "piece",
    "pieces", "oru", "rendu", "moonu", "naalu", "aanju", "venum", "anuppunga",
    "chahiye", "chaiye", "bhejo", "bhejna", "ek", "do", "teen", "paanch", "saat",
    "das", "kilo", "litre", "liters",
    "1", "2", "3", "4", "5", "6", "10", "12", "20", "100", "250", "500",
}


def tokens(text: str) -> list[str]:
    return TOKEN.findall(text.lower())


def decide(score: float) -> str:
    if score >= MATCH_THRESHOLD:
        return "MATCH"
    if score >= CONFIRM_THRESHOLD:
        return "CONFIRM"
    return "CLARIFY"


# --------------------------------------------------------------------- keyword arm


def keyword_match(text: str, catalogue: list[dict]) -> tuple[str, list[str], float]:
    query = {token for token in tokens(text) if token not in STOPWORDS}
    scored: list[tuple[float, str]] = []

    for product in catalogue:
        name_tokens = set(tokens(product["name"]))
        if query:
            overlap = len(query & name_tokens) / len(query)
        else:
            overlap = 0.0
        scored.append((overlap, product["id"]))

    scored.sort(key=lambda item: item[0], reverse=True)
    ranking = [product_id for _, product_id in scored]
    return decide(scored[0][0]), ranking, scored[0][0]


# ------------------------------------------------------------------------- scoring


def summarise(outcomes: list[dict]) -> dict:
    targeted = [row for row in outcomes if row["expected"]]
    open_rows = [row for row in outcomes if not row["expected"]]
    latencies = sorted(row["latency_ms"] for row in outcomes)

    def rate(hits: int, total: int) -> float | None:
        return round(hits / total, 4) if total else None

    top1_strict = sum(
        1 for row in targeted if row["decision"] == "MATCH" and row["ranking"][:1] == [row["expected"]]
    )
    top1_lenient = sum(
        1
        for row in targeted
        if row["decision"] in {"MATCH", "CONFIRM"} and row["ranking"][:1] == [row["expected"]]
    )
    top3 = sum(1 for row in targeted if row["expected"] in row["ranking"][:3])

    reciprocal = []
    for row in targeted:
        if row["expected"] in row["ranking"]:
            reciprocal.append(1.0 / (row["ranking"].index(row["expected"]) + 1))
        else:
            reciprocal.append(0.0)

    abstain_strict = sum(1 for row in open_rows if row["decision"] == "CLARIFY")
    abstain_lenient = sum(1 for row in open_rows if row["decision"] in {"CLARIFY", "CONFIRM"})
    false_match = sum(1 for row in open_rows if row["decision"] == "MATCH")

    def percentile(values: list[float], fraction: float) -> float | None:
        if not values:
            return None
        position = min(len(values) - 1, int(round(fraction * (len(values) - 1))))
        return round(values[position], 1)

    groups: dict[str, dict] = {}
    for row in outcomes:
        bucket = groups.setdefault(row["group"], {"rows": 0, "targeted": 0, "lenient_hits": 0, "open": 0, "abstain_strict": 0, "false_match": 0})
        bucket["rows"] += 1
        if row["expected"]:
            bucket["targeted"] += 1
            if row["decision"] in {"MATCH", "CONFIRM"} and row["ranking"][:1] == [row["expected"]]:
                bucket["lenient_hits"] += 1
        else:
            bucket["open"] += 1
            if row["decision"] == "CLARIFY":
                bucket["abstain_strict"] += 1
            if row["decision"] == "MATCH":
                bucket["false_match"] += 1

    for bucket in groups.values():
        bucket["top1_lenient"] = rate(bucket["lenient_hits"], bucket["targeted"])
        bucket["abstain_strict"] = rate(bucket["abstain_strict"], bucket["open"])
        bucket["false_match"] = rate(bucket["false_match"], bucket["open"])

    return {
        "rows": len(outcomes),
        "rows_with_target": len(targeted),
        "rows_expecting_abstain": len(open_rows),
        "top1_strict": rate(top1_strict, len(targeted)),
        "top1_lenient": rate(top1_lenient, len(targeted)),
        "top3_recall": rate(top3, len(targeted)),
        "mrr": round(statistics.fmean(reciprocal), 4) if reciprocal else None,
        "abstain_strict": rate(abstain_strict, len(open_rows)),
        "abstain_lenient": rate(abstain_lenient, len(open_rows)),
        "false_match_rate": rate(false_match, len(open_rows)),
        "latency_p50_ms": percentile(latencies, 0.50),
        "latency_p95_ms": percentile(latencies, 0.95),
        "errors": sum(1 for row in outcomes if row.get("error")),
        "groups": {
            name: {k: v for k, v in bucket.items()} for name, bucket in sorted(groups.items())
        },
    }


def fmt(value) -> str:
    if value is None:
        return "-"
    if isinstance(value, float):
        return f"{value:.2f}"
    return str(value)


def main() -> int:
    dataset_path = Path(BENCHMARK_DATASET_PATH)
    raw = dataset_path.read_bytes()
    dataset = json.loads(raw)
    rows = dataset["rows"]
    catalogue = json.loads(Path(CATALOGUE_PATH).read_text(encoding="utf-8"))
    catalogue_ids = {product["id"] for product in catalogue}

    unknown = {row["expected_product_id"] for row in rows} - catalogue_ids - {None}
    if unknown:
        raise SystemExit(f"dataset refers to SKUs that are not in the catalogue: {sorted(unknown)}")

    print(f"dataset  : {dataset_path.relative_to(ROOT)}")
    print(f"rows     : {len(rows)}")
    print(f"sha256   : {hashlib.sha256(raw).hexdigest()}")
    print(f"model    : {SIE_MODEL}")
    print(f"labels   : authored by the agent - review before quoting these numbers")
    print()

    # Keyword arm.
    keyword_outcomes = []
    for row in rows:
        started = time.perf_counter()
        decision, ranking, score = keyword_match(row["text"], catalogue)
        latency = (time.perf_counter() - started) * 1000
        keyword_outcomes.append(
            {
                "id": row["id"],
                "group": row["group"],
                "expected": row["expected_product_id"],
                "decision": decision,
                "score": round(score, 4),
                "ranking": ranking,
                "latency_ms": latency,
                "error": None,
            }
        )
    keyword_metrics = summarise(keyword_outcomes)

    # SIE arm: real API, real model, same path the engine takes.
    import_started = time.perf_counter()
    try:
        from services.aliases import load_aliases
        from services.extraction import parse_order
        from services.matching import candidates, decide as decide_candidates
        from services.sie_client import default_embedder

        embedder = default_embedder()
        aliases = load_aliases()
        label_to_decision = {
            "match": "MATCH",
            "needs_confirmation": "CONFIRM",
            "abstain": "CLARIFY",
        }
    except Exception as exc:  # noqa: BLE001
        print(f"SIE arm unavailable: {type(exc).__name__}: {exc}")
        print("Set SIE_API_KEY in .env and rerun. No report written.")
        return 1
    catalogue_seconds = time.perf_counter() - import_started
    print(f"catalogue embedded in {catalogue_seconds:.2f}s (real SIE calls, import time)")
    print()

    sie_outcomes = []
    for row in rows:
        started = time.perf_counter()
        error = None
        decision = "ERROR"
        ranking: list[str] = []
        score = None
        try:
            extracted = parse_order(row["text"]).lines
            if not extracted:
                decision = "CLARIFY"
                ranking = []
                score = None
            else:
                line = extracted[0]
                pack_hint = (
                    (line.pack_value, line.pack_unit) if line.pack_value else None
                )
                ranked = candidates(
                    line.product_phrase,
                    catalogue,
                    embedder=embedder,
                    aliases=aliases,
                    context=line.raw,
                )
                outcome = decide_candidates(ranked, pack_hint=pack_hint)
                decision = label_to_decision[outcome.label]
                ranking = [item.product_id for item in ranked]
                score = ranked[0].score if ranked else None
        except Exception as exc:  # noqa: BLE001
            error = f"{type(exc).__name__}: {exc}"
        latency = (time.perf_counter() - started) * 1000
        sie_outcomes.append(
            {
                "id": row["id"],
                "group": row["group"],
                "expected": row["expected_product_id"],
                "decision": decision,
                "score": score,
                "ranking": ranking,
                "latency_ms": latency,
                "error": error,
            }
        )
        status = error or f"{decision} {score:.3f} -> {ranking[0] if ranking else '-'}"
        print(f"  {row['id']:<5} {row['group']:<17} {status}")

    sie_metrics = summarise(sie_outcomes)
    print()

    header = (
        f"{'system':<9}{'n':>4}{'top1_strict':>13}{'top1_lenient':>14}{'top3':>7}"
        f"{'mrr':>7}{'abstain':>9}{'false_match':>13}{'p50_ms':>9}{'p95_ms':>9}{'errors':>8}"
    )
    print(header)
    print("-" * len(header))
    for name, metrics in (("keyword", keyword_metrics), ("sie", sie_metrics)):
        print(
            f"{name:<9}{metrics['rows']:>4}{fmt(metrics['top1_strict']):>13}"
            f"{fmt(metrics['top1_lenient']):>14}{fmt(metrics['top3_recall']):>7}"
            f"{fmt(metrics['mrr']):>7}{fmt(metrics['abstain_strict']):>9}"
            f"{fmt(metrics['false_match_rate']):>13}{fmt(metrics['latency_p50_ms']):>9}"
            f"{fmt(metrics['latency_p95_ms']):>9}{metrics['errors']:>8}"
        )
    print()
    print("per group (lenient = top-1 right and either matched or sent to confirm):")
    group_header = (
        f"{'group':<18}{'rows':>5}{'kw_lenient':>12}{'sie_lenient':>12}"
        f"{'kw_abstain':>11}{'sie_abstain':>12}{'sie_false':>10}"
    )
    print(group_header)
    print("-" * len(group_header))
    for name in sie_metrics["groups"]:
        kw = keyword_metrics["groups"].get(name, {})
        sie = sie_metrics["groups"][name]
        print(
            f"{name:<18}{sie['rows']:>5}{fmt(kw.get('top1_lenient')):>12}"
            f"{fmt(sie['top1_lenient']):>12}{fmt(kw.get('abstain_strict')):>11}"
            f"{fmt(sie['abstain_strict']):>12}{fmt(sie['false_match']):>10}"
        )
    print()
    print("top1_strict  = top-1 correct AND labelled MATCH")
    print("top1_lenient = top-1 correct and the system asks to confirm or matches")
    print("abstain      = share of open rows answered with CLARIFY (higher is safer)")
    print("false_match  = share of open rows auto-matched anyway (lower is safer)")

    report = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dataset": str(dataset_path.relative_to(ROOT)),
            "dataset_sha256": hashlib.sha256(raw).hexdigest(),
            "rows": len(rows),
            "sie_model": SIE_MODEL,
            "thresholds": {"match": MATCH_THRESHOLD, "confirm": CONFIRM_THRESHOLD},
            "labels_authored_by": "agent (needs human review)",
            "not_measured": ["quantity extraction", "end-to-end latency", "cost"],
            "catalogue_embedding_seconds": round(catalogue_seconds, 2),
        },
        "systems": {"keyword": keyword_metrics, "sie": sie_metrics},
        "rows": [
            {
                "id": row["id"],
                "group": row["group"],
                "language": row["language"],
                "text": row["text"],
                "expected_product_id": row["expected_product_id"],
                "expected_qty": row["expected_qty"],
                "keyword": keyword_outcomes[index],
                "sie": sie_outcomes[index],
            }
            for index, row in enumerate(rows)
        ],
    }

    report_path = Path(BENCHMARK_REPORT_PATH)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print()
    print(f"report   : {report_path.relative_to(ROOT)}")

    if sie_metrics["errors"] == len(rows):
        print("every SIE row failed - treat this run as unavailable, not as a score")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
