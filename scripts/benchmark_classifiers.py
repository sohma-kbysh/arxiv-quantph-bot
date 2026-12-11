"""Evaluate one classifier on editorial label fixtures and external review cases."""

import argparse
from collections import defaultdict
from pathlib import Path
import json
import os
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

import arxiv_bot as bot
from test_classification_quality import CASES, case_paper

# A single model's skip vote is scored directly here. Production requires consensus.
EXTERNAL_CASES = [
    ("css-codes", "cs.IT", "Sparse quantum CSS codes",
     "We construct quantum CSS codes with improved minimum distance and sparse parity checks.",
     {"qec"}, {"qec"}),
    ("classical-capacity", "cs.IT", "Coding theorem for a classical fading channel",
     "We prove capacity for a classical wireless fading model. Quantum networking is mentioned only as future work.",
     {"skip"}, {"skip"}),
    ("pqc-lattice", "cs.CR", "Module lattice signatures with quantum reductions",
     "We construct a post-quantum signature scheme and prove its security against quantum adversaries from module lattice assumptions.",
     {"pqc"}, {"pqc"}),
    ("classical-access", "cs.CR", "Access controls for a web application",
     "We study the adoption of role-based access control at hospitals. No quantum or post-quantum result is presented.",
     {"skip"}, {"skip"}),
    ("query-complexity", "cs.CC", "Tight quantum query lower bounds for graph problems",
     "We use the adversary method to derive tight lower bounds for quantum queries to a graph adjacency oracle.",
     {"complexity"}, {"complexity", "algo"}),
    ("classical-complexity", "cs.CC", "Classical circuit lower bounds for monotone functions",
     "We prove a lower bound for classical monotone circuits. The quantum version remains an open question.",
     {"skip"}, {"skip"}),
]


def evaluate(model: str, cfg: dict) -> dict:
    genres = cfg["genres"]
    genre_map = {genre["id"]: genre for genre in genres}
    groups = {None: [(case_paper(case), *case[3:]) for case in CASES]}
    for name, category, title, abstract, required, allowed in EXTERNAL_CASES:
        groups.setdefault(category, []).append((
            {"id": name, "title": title, "abstract": abstract, "source_feed": category,
             "primary": category, "announce_type": "external", "categories": [category]},
            required, allowed))
    scores = defaultdict(lambda: dict(total=0, completed=0, passed=0, missing=0, extra=0))
    spec = {"provider": "gemini", "model": model, "name": model}
    batch_size = cfg.get("translate_batch_size", 5)
    limit = cfg.get("max_translate_chars", 2000)
    started = time.monotonic()
    for category, cases in groups.items():
        score = scores["external" if category else "normal"]
        for offset in range(0, len(cases), batch_size):
            chunk = cases[offset:offset + batch_size]
            texts = [f"Title: {p['title']}\n\nAbstract: {p['abstract'][:limit]}"
                     for p, _, _ in chunk]
            if category:
                rule = cfg["external_arxiv_queries"][category]
                outputs = bot.classify_external_llm_batch(texts, cfg, genres, category, rule, spec)
            else:
                outputs = bot.classify_llm_batch(texts, cfg, genres, spec)
            for (paper, required, allowed), labels in zip(chunk, outputs, strict=True):
                if labels and category and labels != ["skip"]:
                    labels = bot.apply_external_qec_policy(
                        paper, labels, set(bot.external_allowed_genre_ids(rule, genres)), cfg)
                elif labels and not category:
                    labels = [genre["id"] for genre in bot.postprocess_genres(
                        paper, [genre_map[gid] for gid in labels], genres, cfg)]
                observed = set(labels)
                passed = required <= observed <= allowed
                score["total"] += 1
                score["completed"] += bool(labels)
                score["passed"] += passed
                score["missing"] += len(required - observed)
                score["extra"] += len(observed - allowed)
                if not passed:
                    print(f"[case] {paper['id']} expected={sorted(required)} "
                          f"allowed={sorted(allowed)} predicted={sorted(observed)}",
                          flush=True)
    return {"model": model, "seconds": round(time.monotonic() - started, 1), **scores}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model")
    args = parser.parse_args()
    config = bot.load_json(bot.CONFIG_PATH, {})
    if not os.environ.get("GEMINI_API_KEY"):
        parser.error("GEMINI_API_KEY is required")
    print("[benchmark] " + json.dumps(evaluate(args.model, config)), flush=True)
