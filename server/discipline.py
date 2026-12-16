"""管教规则簿 —— 触发原因、工具清单、记录。

只做两件事：
1. 给模型一份罪名。打法不在这里，回复时自己参考 data/look 里的两份资料。
2. 把每次「因为什么、用什么、多少下、认没认」记下来，方便事后算总账。

不设次数上限、不设安全词——数字由模型自己定，这里只记录。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
CONFIG_PATH = DATA / "discipline.json"
DB_PATH = DATA / "discipline.sqlite"
# AI START
LOOK = DATA / "look"
REFERENCE_FILES = [
    LOOK / "spank2.9_1.json",
    LOOK / "Spank_V3.5.json",
]
# AI END

_lock = threading.Lock()

DEFAULT_CONFIG = {
    "enabled": True,
    "rules": [{"id": "overtime", "label": "超时未交", "note": ""}],
}


# AI START
RULE_ALIASES = {
    "delay": "overtime",
    "nocheck": "overtime",
    "resist": "spot",
    "retort": "spot",
}
# AI END


def load_config() -> dict:
    if not CONFIG_PATH.exists():
        return DEFAULT_CONFIG
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return DEFAULT_CONFIG
    merged = dict(DEFAULT_CONFIG)
    merged.update(data if isinstance(data, dict) else {})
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
            CREATE TABLE IF NOT EXISTS entries (
                id INTEGER PRIMARY KEY,
                openid TEXT NOT NULL,
                rule_id TEXT NOT NULL,
                rule_label TEXT NOT NULL,
                tool TEXT NOT NULL,
                count INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'proposed',
                created_at TEXT NOT NULL,
                done_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_entries_openid ON entries(openid, id);
            """
        )
        conn.commit()
        conn.close()


def find_rule(config: dict, rule_id: str) -> dict | None:
    for rule in config.get("rules") or []:
        if str(rule.get("id")) == str(rule_id):
            return rule
    return None


# AI START
def catalog_names() -> list[str]:
    """不把整份资料的条目名列出来。写罚的时候自己去读文件，只用打屁股的部分。"""
    return []


def save_config(config: dict) -> None:
    CONFIG_PATH.write_text(
        json.dumps(config, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def resolve_tool(tool: str) -> dict | None:
    """记下当次用的名字。参考资料不是封闭清单，不要求对上某一条。"""
    name = (tool or "").strip()
    if not name or len(name) > 40:
        return None
    return {"name": name, "note": "当次"}
# AI END


def rulebook() -> dict:
    """给模型看的底稿：规则、工具、当前累计。"""
    config = load_config()
    return {
        "ok": True,
        "enabled": bool(config.get("enabled", True)),
        "rules": config.get("rules") or [],
        # AI START
        "catalog": catalog_names(),
        # AI END
    }


# AI START
def _compact(text: str) -> str:
    return "".join((text or "").split())


def find_same_case(conn: sqlite3.Connection, openid: str, reason: str):
    """同一件事已经记过，就不要因为翻旧对话再记一笔。"""
    needle = _compact(reason)
    if len(needle) < 6:
        return None
    rows = conn.execute(
        "SELECT * FROM entries WHERE openid = ? ORDER BY id DESC LIMIT 40",
        (openid,),
    ).fetchall()
    for row in rows:
        hay = _compact(row["reason"] or "")
        if len(hay) < 6:
            continue
        if needle in hay or hay in needle:
            return row
    return None
# AI END


def propose(
    openid: str,
    rule_id: str,
    reason: str = "",
    tool: str = "",
    count: int = 0,
    due_on: str = "",
) -> dict:
    config = load_config()
    if not config.get("enabled", True):
        return {"ok": False, "error": "管教功能已关闭"}
    # AI START
    rule_id = RULE_ALIASES.get(rule_id, rule_id)
    # AI END
    rule = find_rule(config, rule_id)
    if rule is None:
        choices = "、".join(f"{r['id']}={r['label']}" for r in config.get("rules") or [])
        return {"ok": False, "error": f"没有这条规则，可选：{choices}"}
    # AI START
    today = date.today().isoformat()
    if rule["id"] == "overtime":
        due = (due_on or "").strip()[:10]
        if not due or due >= today:
            return {"ok": False, "error": "规定时间还没过去。当天不算超时，不记账。"}
    chosen = resolve_tool(tool)
    if chosen is None:
        return {
            "ok": False,
            "error": "要写上这一次用的哪一件，放进 tool。",
        }
    count = int(count or 0)
    if count <= 0:
        return {"ok": False, "error": "下数自己定，写进 count。这里不设档位。"}
    # AI END
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with _lock:
        conn = connect()
        # AI START
        same = find_same_case(conn, openid, reason)
        if same is not None:
            conn.close()
            # AI START
            cancelled = same["status"] == "cancelled"
            summary = (
                f"主人已取消，不要再记：{same['reason']}"
                if cancelled
                else f"已经记过：{same['tool']} {same['count']} 下（{same['rule_label']}，{same['created_at']}）"
            )
            # AI END
            return {
                "ok": True,
                "duplicate": True,
                "id": same["id"],
                "tool": same["tool"],
                "count": same["count"],
                "reason": same["reason"],
                "created_at": same["created_at"],
                "status": same["status"],
                "summary": summary,
            }
        # AI END
        cur = conn.execute(
            """
            INSERT INTO entries (openid, rule_id, rule_label, tool, count, reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (openid, rule["id"], rule["label"], chosen["name"], count, reason.strip(), stamp),
        )
        entry = conn.execute("SELECT * FROM entries WHERE id = ?", (cur.lastrowid,)).fetchone()
        conn.commit()
        used = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status != 'cancelled' AND created_at LIKE ?",
            (openid, f"{date.today().isoformat()}%"),
        ).fetchone()["n"]
        pending = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status = 'proposed'",
            (openid,),
        ).fetchone()["n"]
        paid = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status = 'done'",
            (openid,),
        ).fetchone()["n"]
        conn.close()
    item = dict(entry)
    item.update(
        {
            "ok": True,
            "tool_note": chosen.get("note", ""),
            "used_today": int(used),
            "pending_total": int(pending),
            "paid_total": int(paid),
            "summary": f"{chosen['name']} {count} 下（{rule['label']}）",
        }
    )
    return item


def mark_done(entry_id: int, done: bool = True) -> dict:
    with _lock:
        conn = connect()
        entry = conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
        if entry is None:
            conn.close()
            return {"ok": False, "error": "没有这条记录"}
        status = "done" if done else "refused"
        conn.execute(
            "UPDATE entries SET status = ?, done_at = ? WHERE id = ?",
            (status, datetime.now().strftime("%Y-%m-%d %H:%M"), entry_id),
        )
        conn.commit()
        total = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status = 'done'",
            (entry["openid"],),
        ).fetchone()["n"]
        pending = conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE openid = ? AND status = 'proposed'",
            (entry["openid"],),
        ).fetchone()["n"]
        refused = conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE openid = ? AND status = 'refused'",
            (entry["openid"],),
        ).fetchone()["n"]
        conn.close()
    return {
        "ok": True,
        "id": entry_id,
        "status": status,
        "paid_total": int(total),
        "pending": int(pending),
        "refused": int(refused),
    }


# AI START
def cancel(entry_id: int, note: str) -> dict:
    """主人取消一笔。事由原文留着，避免同一件事被重新记上。"""
    with _lock:
        conn = connect()
        entry = conn.execute("SELECT * FROM entries WHERE id = ?", (entry_id,)).fetchone()
        if entry is None:
            conn.close()
            return {"ok": False, "error": "没有这条记录"}
        reason = entry["reason"] or ""
        mark = f"（主人取消：{note}）"
        if "主人取消" not in reason:
            reason = f"{reason}{mark}"
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            "UPDATE entries SET status = 'cancelled', reason = ?, done_at = ? WHERE id = ?",
            (reason, stamp, entry_id),
        )
        conn.commit()
        conn.close()
    return {"ok": True, "id": entry_id, "status": "cancelled", "reason": reason, "done_at": stamp}
# AI END


def history(openid: str, limit: int = 10) -> list[dict]:
    with _lock:
        conn = connect()
        rows = conn.execute(
            "SELECT * FROM entries WHERE openid = ? ORDER BY id DESC LIMIT ?",
            (openid, limit),
        ).fetchall()
        conn.close()
    return [dict(row) for row in rows]


def summary(openid: str) -> dict:
    today = date.today().isoformat()
    with _lock:
        conn = connect()
        used = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status != 'cancelled' AND created_at LIKE ?",
            (openid, f"{today}%"),
        ).fetchone()["n"]
        paid = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status = 'done'",
            (openid,),
        ).fetchone()["n"]
        pending = conn.execute(
            "SELECT COALESCE(SUM(count), 0) AS n FROM entries WHERE openid = ? AND status = 'proposed'",
            (openid,),
        ).fetchone()["n"]
        refused = conn.execute(
            "SELECT COUNT(*) AS n FROM entries WHERE openid = ? AND status = 'refused'",
            (openid,),
        ).fetchone()["n"]
        conn.close()
    return {
        "used_today": int(used),
        "paid_total": int(paid),
        "pending": int(pending),
        "refused": int(refused),
    }
