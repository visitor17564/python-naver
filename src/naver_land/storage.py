"""Simple storage backends (JSONL & SQLite)."""
from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path
from typing import Iterable
from .models import ArticleSummary, ArticleDetail


class JSONLWriter:
    def __init__(self, path: Path):
        self.path = path

    def write_articles(self, articles: Iterable[ArticleSummary]):
        with self.path.open("a", encoding="utf-8") as f:
            for a in articles:
                f.write(json.dumps(asdict(a), ensure_ascii=False) + "\n")

    def write_detail(self, detail: ArticleDetail):
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(detail), ensure_ascii=False) + "\n")


class SQLiteStore:
    def __init__(self, path: Path):
        self.path = path
        self._init()

    def _init(self):
        conn = sqlite3.connect(self.path)
        cur = conn.cursor()
        cur.execute(
            """CREATE TABLE IF NOT EXISTS article_summary (
                article_no TEXT PRIMARY KEY,
                latitude REAL,
                longitude REAL,
                price TEXT,
                trade_type TEXT,
                real_estate_type TEXT,
                title TEXT,
                floor TEXT,
                area_m2 REAL,
                raw_json TEXT
            )"""
        )
        cur.execute(
            """CREATE TABLE IF NOT EXISTS article_detail (
                article_no TEXT PRIMARY KEY,
                description TEXT,
                images_json TEXT,
                options_json TEXT,
                raw_json TEXT,
                fetched_at REAL
            )"""
        )
        conn.commit()
        conn.close()

    def upsert_articles(self, articles: Iterable[ArticleSummary]):
        conn = sqlite3.connect(self.path)
        cur = conn.cursor()
        for a in articles:
            cur.execute(
                """INSERT OR REPLACE INTO article_summary VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    a.article_no,
                    a.latitude,
                    a.longitude,
                    a.price,
                    a.trade_type,
                    a.real_estate_type,
                    a.title,
                    a.floor,
                    a.area_m2,
                    json.dumps(a.raw, ensure_ascii=False),
                ),
            )
        conn.commit()
        conn.close()

    def upsert_detail(self, detail: ArticleDetail):
        conn = sqlite3.connect(self.path)
        cur = conn.cursor()
        cur.execute(
            """INSERT OR REPLACE INTO article_detail VALUES (?,?,?,?,?,?)""",
            (
                detail.article_no,
                detail.description,
                json.dumps(detail.images, ensure_ascii=False),
                json.dumps(detail.options, ensure_ascii=False),
                json.dumps(detail.raw, ensure_ascii=False),
                detail.fetched_at,
            ),
        )
        conn.commit()
        conn.close()


__all__ = [
    "JSONLWriter",
    "SQLiteStore",
]
