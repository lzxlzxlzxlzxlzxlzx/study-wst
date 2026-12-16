"""机器人的长期记忆 —— 独立存储，跟打卡库分开。

两层结构：
- memos   ：最近说过的事，原始记录，每轮带最近 N 条（默认 100）
- digests ：把旧的 memos 压缩成的一段长期记忆，每轮只带最新一条（可以很长）

打卡库记「任务完成情况」，这里记「关于人的事」。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
DB_PATH = DATA / "memory.sqlite"
CONFIG_PATH = DATA / "memory.json"

_lock = threading.Lock()

KINDS = ("note", "plan", "blocker", "mood", "promise", "moment")
STATUSES = ("open", "done", "void")

DEFAULT_CONFIG = {
    "recentLimit": 100,
    "memoMaxChars": 200,
    "digestEveryDays": 7,
    "digestFirstMin": 10,
    "digestMaxChars": 1200,
}


def config() -> dict:
    merged = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            loaded = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                merged.update(loaded)
        except (OSError, json.JSONDecodeError):
            pass
    return merged


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    with _lock:
        conn = connect()
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS memos (
                id INTEGER PRIMARY KEY,
                openid TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'note',
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_memos_openid ON memos(openid, id);
            CREATE TABLE IF NOT EXISTS digests (
                id INTEGER PRIMARY KEY,
                openid TEXT NOT NULL,
                text TEXT NOT NULL,
                covers_until INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_digests_openid ON digests(openid, id);
            """
        )
        # 老库补两列：due_on（承诺的期限）和 status（open/done/void）
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(memos)")}
        if "due_on" not in columns:
            conn.execute("ALTER TABLE memos ADD COLUMN due_on TEXT")
        if "status" not in columns:
            conn.execute("ALTER TABLE memos ADD COLUMN status TEXT NOT NULL DEFAULT 'open'")
        conn.commit()
        conn.close()


def add(
    openid: str,
    text: str,
    kind: str = "note",
    due_on: str | None = None,
    status: str = "open",
) -> dict:
    text = text.strip()
    if not text:
        raise ValueError("记忆内容不能为空")
    limit = int(config().get("memoMaxChars", 200))
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    kind = kind if kind in KINDS else "note"
    status = status if status in STATUSES else "open"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _lock:
        conn = connect()
        cur = conn.execute(
            "INSERT INTO memos (openid, kind, text, due_on, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (openid, kind, text, (due_on or None), status, stamp),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM memos WHERE id = ?", (cur.lastrowid,)).fetchone()
        conn.close()
    return dict(row)


def recent(openid: str, limit: int | None = None) -> list[dict]:
    limit = int(limit or config().get("recentLimit", 100))
    with _lock:
        conn = connect()
        rows = conn.execute(
            "SELECT id, kind, text, due_on, status, created_at FROM memos WHERE openid = ? ORDER BY id DESC LIMIT ?",
            (openid, limit),
        ).fetchall()
        conn.close()
    return [dict(row) for row in reversed(rows)]


def promises(openid: str, limit: int = 20) -> list[dict]:
    """还没兑现的承诺/安排 —— 被她自己说过的话，用来对账。"""
    with _lock:
        conn = connect()
        rows = conn.execute(
            """
            SELECT id, kind, text, due_on, status, created_at FROM memos
            WHERE openid = ? AND status = 'open' AND kind IN ('promise', 'plan')
            ORDER BY id DESC LIMIT ?
            """,
            (openid, limit),
        ).fetchall()
        conn.close()
    return [dict(row) for row in rows]


def set_status(memo_id: int, status: str) -> dict:
    status = status if status in STATUSES else "open"
    with _lock:
        conn = connect()
        row = conn.execute("SELECT * FROM memos WHERE id = ?", (memo_id,)).fetchone()
        if row is None:
            conn.close()
            return {"ok": False, "error": "没有这条记忆"}
        conn.execute("UPDATE memos SET status = ? WHERE id = ?", (status, memo_id))
        conn.commit()
        conn.close()
    return {"ok": True, "id": memo_id, "status": status}


def latest_digest(openid: str) -> dict | None:
    with _lock:
        conn = connect()
        row = conn.execute(
            "SELECT * FROM digests WHERE openid = ? ORDER BY id DESC LIMIT 1",
            (openid,),
        ).fetchone()
        conn.close()
    return dict(row) if row else None


def pending(openid: str, limit: int = 200) -> list[dict]:
    """还没被摘要覆盖的原始记忆。"""
    latest = latest_digest(openid)
    since = latest["covers_until"] if latest else 0
    with _lock:
        conn = connect()
        rows = conn.execute(
            "SELECT id, kind, text, created_at FROM memos WHERE openid = ? AND id > ? ORDER BY id LIMIT ?",
            (openid, since, limit),
        ).fetchall()
        conn.close()
    return [dict(row) for row in rows]


def save_digest(openid: str, text: str, covers_until: int) -> dict:
    text = text.strip()
    if not text:
        raise ValueError("摘要内容不能为空")
    limit = int(config().get("digestMaxChars", 1200))
    if len(text) > limit:
        text = text[: limit - 1] + "…"
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _lock:
        conn = connect()
        cur = conn.execute(
            "INSERT INTO digests (openid, text, covers_until, created_at) VALUES (?, ?, ?, ?)",
            (openid, text, int(covers_until), stamp),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM digests WHERE id = ?", (cur.lastrowid,)).fetchone()
        conn.close()
    return dict(row)


def stats(openid: str) -> dict:
    latest = latest_digest(openid)
    since = latest["covers_until"] if latest else 0
    with _lock:
        conn = connect()
        total = conn.execute("SELECT COUNT(*) AS n FROM memos WHERE openid = ?", (openid,)).fetchone()["n"]
        undigested = conn.execute(
            "SELECT COUNT(*) AS n FROM memos WHERE openid = ? AND id > ?", (openid, since)
        ).fetchone()["n"]
        open_promises = conn.execute(
            "SELECT COUNT(*) AS n FROM memos WHERE openid = ? AND status = 'open' AND kind IN ('promise','plan')",
            (openid,),
        ).fetchone()["n"]
        conn.close()
    cfg = config()
    every = int(cfg.get("digestEveryDays", 7))
    first_min = int(cfg.get("digestFirstMin", 10))
    days = None
    if latest is not None:
        try:
            days = (datetime.now() - datetime.strptime(latest["created_at"], "%Y-%m-%d %H:%M")).days
        except ValueError:
            days = None
    if latest is None:
        need = int(undigested) >= first_min
    else:
        need = int(undigested) > 0 and days is not None and days >= every
    return {
        "total": int(total),
        "undigested": int(undigested),
        "open_promises": int(open_promises),
        "recent_limit": int(cfg.get("recentLimit", 100)),
        "digest_chars": len(latest["text"]) if latest else 0,
        "digest_at": latest["created_at"] if latest else "",
        "days_since_digest": days,
        "digest_every_days": every,
        "need_digest": need,
    }


def brief(item: dict) -> dict:
    return {
        "id": item["id"],
        "kind": item["kind"],
        "text": item["text"],
        "due_on": item.get("due_on"),
        "status": item.get("status", "open"),
        "created_at": item["created_at"],
    }


def forget(memo_id: int) -> bool:
    with _lock:
        conn = connect()
        cur = conn.execute("DELETE FROM memos WHERE id = ?", (memo_id,))
        conn.commit()
        conn.close()
    return cur.rowcount > 0
