from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat()


def uid(prefix):
    return f"{prefix}-{uuid4().hex[:16]}"


def digest(data: bytes):
    return hashlib.sha256(data).hexdigest()


def dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "knowledge.sqlite3"
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS records (
                    kind TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
                    PRIMARY KEY(kind,id));
                CREATE VIRTUAL TABLE IF NOT EXISTS evidence_fts USING fts5(
                    id UNINDEXED, paper_id UNINDEXED, text, tokenize='unicode61');
            """)

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.db_path, timeout=30)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def put(self, kind, record):
        with self.connect() as db:
            self.put_in(db, kind, record)
        return record

    @staticmethod
    def put_in(db, kind, record):
        db.execute("INSERT INTO records VALUES (?,?,?) ON CONFLICT(kind,id) DO UPDATE SET payload=excluded.payload",
                   (kind, record["id"], dump(record)))

    def get(self, kind, record_id):
        with self.connect() as db:
            row = db.execute("SELECT payload FROM records WHERE kind=? AND id=?", (kind, record_id)).fetchone()
        if row is None:
            raise ValueError(f"{kind} not found: {record_id}")
        return json.loads(row[0])

    def all(self, kind):
        with self.connect() as db:
            return [json.loads(r[0]) for r in db.execute("SELECT payload FROM records WHERE kind=? ORDER BY id", (kind,))]

    def save_paper(self, paper, evidence):
        has_passages=any(e["kind"]=="passage" for e in evidence)
        with self.connect() as db:
            self.put_in(db, "paper", paper)
            db.execute("DELETE FROM evidence_fts WHERE paper_id=?",(paper["id"],))
            current_ids={e["id"] for e in evidence}
            existing=db.execute("SELECT payload FROM records WHERE kind='evidence'").fetchall()
            for row in existing:
                old=json.loads(row[0])
                if old["paper_id"]==paper["id"] and old["kind"]=="passage" and old["id"] not in current_ids:
                    old["superseded"]=True
                    self.put_in(db,"evidence",old)
            for item in evidence:
                self.put_in(db, "evidence", item)
                if has_passages and item["kind"]=="text":
                    continue
                db.execute("INSERT INTO evidence_fts VALUES (?,?,?)",(item["id"],paper["id"],item["text"]))

    def search(self, query, limit=8, paper_id=None, *, include_low_priority=False):
        from .retrieval import expand_query, rank_candidates
        expansion=expand_query(query)
        if not expansion["terms"]:
            return []
        # Prefix matching handles English singular/plural variants without a model.
        expression=" OR ".join('"'+t+'"*' for t in expansion["terms"])
        with self.connect() as db:
            sql="SELECT id, bm25(evidence_fts) AS bm25 FROM evidence_fts WHERE evidence_fts MATCH ?"
            params=[expression]
            if paper_id:
                sql+=" AND paper_id=?";params.append(paper_id)
            sql+=" ORDER BY bm25 LIMIT 1000"
            rows=db.execute(sql,params).fetchall()
        candidates=[dict(self.get("evidence",row["id"]),bm25=row["bm25"]) for row in rows]
        return rank_candidates(candidates,expansion,include_low_priority=include_low_priority)[:max(1,min(int(limit),50))]

    def rebuild_index(self):
        items=self.all("evidence")
        prepared={e["paper_id"] for e in items if e["kind"]=="passage"}
        searchable=[e for e in items if not e.get("superseded") and not(e["kind"]=="text" and e["paper_id"] in prepared)]
        with self.connect() as db:
            db.execute("DELETE FROM evidence_fts")
            db.executemany("INSERT INTO evidence_fts VALUES (?,?,?)",[(e["id"],e["paper_id"],e["text"]) for e in searchable])
        return {"indexed_evidence":len(searchable),"stored_evidence":len(items)}
