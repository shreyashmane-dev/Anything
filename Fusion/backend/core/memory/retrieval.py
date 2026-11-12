"""
FUSION-AI — SQLite FTS5 Keyword & BM25 Relevance Retrieval Engine
Combines full-text search, BM25 scoring, recency decay, and confidence weighting.
100% provider-independent, deterministic, and isolated per user.
"""

from datetime import datetime
import logging
import math
import re
import sqlite3
from typing import Any, Dict, List, Optional

from backend.core.database import get_db
from backend.core.memory.models import MemoryCategory, MemoryRecord

logger = logging.getLogger("fusion.memory.retrieval")


class MemoryRetriever:
    """Retrieves relevant memories using SQLite FTS5 BM25 scoring and multi-factor ranking."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def _sanitize_fts_query(self, query: str) -> str:
        """Extracts alphanumeric keywords and formats them safely for FTS5 prefix search."""
        tokens = re.findall(r"[a-zA-Z0-9_\-\u0900-\u097F]+", query)
        if not tokens:
            return ""
        # Prefix match on each token: e.g. "python"* OR "database"*
        safe_parts = [f'"{token}"*' for token in tokens if len(token) > 1]
        if not safe_parts:
            safe_parts = [f'"{tokens[0]}"*']
        return " OR ".join(safe_parts)

    def _calculate_recency_score(self, updated_at_str: Optional[str]) -> float:
        """Computes a decaying recency score between 0.0 and 1.0 based on days elapsed."""
        if not updated_at_str:
            return 0.5
        try:
            # Handle ISO and standard SQLite timestamp formats
            clean_ts = updated_at_str.replace("T", " ").split(".")[0]
            dt = datetime.strptime(clean_ts, "%Y-%m-%d %H:%M:%S")
            days_diff = (datetime.utcnow() - dt).total_seconds() / 86400.0
            return max(0.1, math.exp(-0.05 * max(0.0, days_diff)))
        except Exception:
            return 0.5

    def search(
        self,
        user_id: str,
        query: str = "",
        category: Optional[str] = None,
        project_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        limit: int = 10,
        deduplicate: bool = False,
    ) -> List[MemoryRecord]:
        """
        Executes a scoped, ranked memory search.
        Enforces strict user isolation, deduplication, and expiration filtering.
        """
        if not user_id:
            return []

        clean_query = query.strip()
        fts_query = self._sanitize_fts_query(clean_query) if clean_query else ""
        bounded_limit = max(1, min(limit, 50))

        records: List[MemoryRecord] = []

        with get_db(self.db_path) as conn:
            # 1. Attempt FTS5 Full-Text Search when query keywords are present
            if fts_query:
                try:
                    sql = """
                        SELECT m.*, ( -1.0 * bm25(memories_fts) ) AS raw_fts_score
                        FROM memories m
                        JOIN memories_fts ON memories_fts.id = m.id
                        WHERE memories_fts MATCH ?
                          AND m.user_id = ?
                          AND m.is_deleted = 0
                          AND (m.expires_at IS NULL OR m.expires_at > CURRENT_TIMESTAMP)
                    """
                    params: List[Any] = [fts_query, user_id]

                    if category and category != "all":
                        sql += " AND m.category = ?"
                        params.append(category)
                    if project_id:
                        sql += " AND m.project_id = ?"
                        params.append(project_id)
                    if conversation_id:
                        sql += " AND m.conversation_id = ?"
                        params.append(conversation_id)

                    sql += " ORDER BY raw_fts_score DESC, m.updated_at DESC LIMIT ?"
                    params.append(bounded_limit * 2)

                    rows = conn.execute(sql, tuple(params)).fetchall()
                    for r in rows:
                        rec = MemoryRecord.from_row(r)
                        fts_score = float(r["raw_fts_score"])
                        recency = self._calculate_recency_score(rec.updated_at)
                        confidence = rec.confidence
                        # Weighted composite relevance score
                        rec.relevance_score = round(
                            (0.55 * fts_score) + (0.30 * recency) + (0.15 * confidence), 4
                        )
                        records.append(rec)
                except Exception as e:
                    logger.debug(f"FTS5 query failed ({e}), falling back to standard SQL search.")

            # 2. Fallback or Supplementary SQL search (for exact LIKE match, empty query, or few FTS results)
            if len(records) < bounded_limit:
                sql_fb = """
                    SELECT m.*
                    FROM memories m
                    WHERE m.user_id = ?
                      AND m.is_deleted = 0
                      AND (m.expires_at IS NULL OR m.expires_at > CURRENT_TIMESTAMP)
                """
                params_fb: List[Any] = [user_id]

                if category and category != "all":
                    sql_fb += " AND m.category = ?"
                    params_fb.append(category)
                if project_id:
                    sql_fb += " AND m.project_id = ?"
                    params_fb.append(project_id)
                if conversation_id:
                    sql_fb += " AND m.conversation_id = ?"
                    params_fb.append(conversation_id)

                if clean_query:
                    sql_fb += " AND (m.title LIKE ? OR m.content LIKE ?)"
                    like_term = f"%{clean_query}%"
                    params_fb.extend([like_term, like_term])

                sql_fb += " ORDER BY m.updated_at DESC LIMIT ?"
                params_fb.append(bounded_limit * 2)

                rows_fb = conn.execute(sql_fb, tuple(params_fb)).fetchall()
                existing_ids = {r.id for r in records}

                for r in rows_fb:
                    if r["id"] not in existing_ids:
                        rec = MemoryRecord.from_row(r)
                        recency = self._calculate_recency_score(rec.updated_at)
                        rec.relevance_score = round(0.5 * recency + 0.5 * rec.confidence, 4)
                        records.append(rec)

        # 3. Sort by relevance_score descending, tie-breaking on recency
        records.sort(key=lambda x: (x.relevance_score, x.updated_at or ""), reverse=True)

        if not deduplicate:
            return records[:bounded_limit]

        # 4. Deduplicate near-identical content if requested (for prompt generation)
        seen_texts = set()
        deduped: List[MemoryRecord] = []
        for r in records:
            norm = r.content.strip().lower()
            if norm not in seen_texts:
                seen_texts.add(norm)
                deduped.append(r)
            if len(deduped) >= bounded_limit:
                break

        return deduped

