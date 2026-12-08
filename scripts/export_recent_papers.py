#!/usr/bin/env python3
"""Export posted arXiv papers for readers without loading bot state."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from arxiv_bot import CONFIG_PATH, LOG_PATH, atomic_write_json  # noqa: E402


def recent_papers(rows: list[dict], now: datetime) -> list[dict]:
    cutoff = now - timedelta(hours=72)
    recent = []
    for row in rows:
        if not row.get("id") or not row.get("posted_at"):
            continue
        try:
            posted_at = datetime.fromisoformat(row["posted_at"])
        except (TypeError, ValueError):
            continue
        if posted_at.tzinfo is None:
            posted_at = posted_at.replace(tzinfo=timezone.utc)
        if cutoff <= posted_at <= now:
            recent.append((posted_at, row))

    papers = {}
    for _, row in sorted(recent, key=lambda item: item[0], reverse=True):
        arxiv_id = re.sub(r"v\d+$", "", row["id"])
        authors = row.get("authors") or []
        if isinstance(authors, str):
            authors = re.split(r",\s*|\s+and\s+", authors)
        paper = papers.setdefault(arxiv_id, {
            "arxiv_id": arxiv_id,
            "title": row["title"],
            "authors": [author.strip() for author in authors if author.strip()],
            "published_at": row.get("published_at") or None,
            "abstract": row.get("abstract_en", ""),
            "genre_ids": [],
        })
        if not paper["published_at"]:
            paper["published_at"] = row.get("published_at") or None
        genre_ids = row.get("genre_ids") or [row.get("genre_id")]
        paper["genre_ids"] = list(dict.fromkeys(
            [*paper["genre_ids"], *(genre for genre in genre_ids if genre)]))
    return list(papers.values())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()

    rows = json.loads(LOG_PATH.read_text(encoding="utf-8"))
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc).replace(microsecond=0)
    papers = recent_papers(rows, now)
    genres = {genre["id"] for genre in config["genres"]}
    genres.update(genre for paper in papers for genre in paper["genre_ids"])
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", genre) for genre in genres):
        raise ValueError("Genre IDs must be safe filename components")

    genre_dir = args.output_dir / "recent_papers"
    genre_dir.mkdir(parents=True, exist_ok=True)
    generated_at = now.isoformat().replace("+00:00", "Z")
    for genre in sorted(genres):
        atomic_write_json(genre_dir / f"{genre}.json", {
            "generated_at": generated_at,
            "papers": [paper for paper in papers if genre in paper["genre_ids"]],
        }, ensure_ascii=False)
    for old_file in genre_dir.glob("*.json"):
        if old_file.stem not in genres:
            old_file.unlink()
    atomic_write_json(args.output_dir / "recent_papers.json", {
        "generated_at": generated_at, "papers": papers,
    }, ensure_ascii=False)
    print(f"Exported {len(papers)} papers from the last 72 hours")


if __name__ == "__main__":
    main()
