# AI START
from __future__ import annotations

import base64
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import subprocess
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import Request as UrlRequest, urlopen as urlopen_request

# AI START
import memory as memory_store
import discipline as discipline_book
# AI END

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DATA = PROJECT / "data"
FILES = DATA / "files"
DB_PATH = DATA / "study.sqlite"
PASSWORD_PATH = DATA / "password.txt"
# AI START
BOT_TOKEN_PATH = DATA / "bot-token.txt"
MEMBERS_PATH = DATA / "members.json"
# AI END
STATIC = ROOT / "static"
HOST = "127.0.0.1"
PORT = 8787
MAX_UPLOAD = 32 * 1024 * 1024
BLOCKED_SUFFIXES = {
    ".exe", ".bat", ".cmd", ".ps1", ".dll", ".msi", ".com", ".scr", ".vbs", ".js", ".hta", ".jar",
}
# AI START
PHONE_FILES = ("m.html", "m.css", "m.js", "manifest.webmanifest")


def app_version() -> str:
    stamps = [int(Path(__file__).stat().st_mtime)]
    for name in PHONE_FILES:
        path = STATIC / name
        if path.exists():
            stamps.append(int(path.stat().st_mtime))
    return str(max(stamps))
# AI END

db_lock = threading.RLock()


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    FILES.mkdir(parents=True, exist_ok=True)
    if not PASSWORD_PATH.exists():
        PASSWORD_PATH.write_text(secrets.token_urlsafe(9), encoding="utf-8")
    # AI START
    if not BOT_TOKEN_PATH.exists():
        BOT_TOKEN_PATH.write_text(secrets.token_urlsafe(18), encoding="utf-8")
    memory_store.init_db()
    discipline_book.init_db()
    # AI END
    with db_lock:
        conn = connect()
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS plans (
                id INTEGER PRIMARY KEY,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY,
                plan_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                pass_requirement TEXT NOT NULL DEFAULT '',
                planned_start TEXT,
                planned_end TEXT,
                completed_at TEXT,
                note TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY(plan_id) REFERENCES plans(id)
            );
            CREATE TABLE IF NOT EXISTS attachments (
                id INTEGER PRIMARY KEY,
                task_id INTEGER NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                mime TEXT NOT NULL,
                size INTEGER NOT NULL,
                uploaded_at TEXT NOT NULL,
                FOREIGN KEY(task_id) REFERENCES tasks(id)
            );
            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                created_at TEXT NOT NULL
            );
            """
        )
        count = conn.execute("SELECT COUNT(*) AS n FROM plans").fetchone()["n"]
        if count == 0:
            seed_plan(conn)
        conn.commit()
        conn.close()


def seed_plan(conn: sqlite3.Connection) -> None:
    created = now_text()
    cur = conn.execute(
        """
        INSERT INTO plans (title, summary, created_at)
        VALUES (?, ?, ?)
        """,
        (
            "数学分析第一轮",
            "华东师范大学《数学分析》第五版。以每章课后习题全部完成为该章结束标准。日期是建议节奏，可以延期。",
            created,
        ),
    )
    plan_id = cur.lastrowid
    requirement = "正文与定理已学习；例题已研究；课本后本章习题全部完成，不会的题回头独立做完。"
    rows = [
        ("第1章 实数集与函数", "理解实数集、区间、邻域、确界及函数基本性质。", requirement, "2026-12-06", "2026-12-07"),
        ("第2章 数列极限", "掌握数列极限定义、收敛性质及相关定理。", requirement, "2026-12-08", "2026-12-10"),
        ("第3章 函数极限", "掌握函数极限、无穷小与无穷大、极限运算法则。", requirement, "2026-12-11", "2026-12-13"),
        ("第4章 函数的连续性", "掌握连续性、间断点及连续函数性质。", requirement, "2026-12-14", "2026-12-15"),
        ("第5章 导数和微分", "掌握导数定义、求导法则、高阶导数和微分。", requirement, "2026-12-16", "2026-12-18"),
        ("机动日：前五章缓冲", "补做前五章未完成的习题。若有考试或课程任务，可以继续顺延。", "最早未完成的习题已补做，或已明确写下待补题目。", "2026-12-19", "2026-12-19"),
        ("第6章 微分中值定理及其应用", "学习罗尔、拉格朗日、柯西中值定理及泰勒公式。", requirement, "2026-12-20", "2026-12-23"),
        ("第7章 实数的完备性", "理解实数完备性相关定理及其联系。", requirement, "2026-12-24", "2026-12-26"),
        ("第8章 不定积分", "掌握原函数、基本积分方法及典型积分。", requirement, "2026-12-27", "2026-12-28"),
        ("第9章 定积分", "掌握定积分定义、性质、可积性及微积分基本定理。", requirement, "2026-12-29", "2026-12-31"),
        ("第10章 定积分的应用", "学习定积分在几何等方面的应用。", requirement, "2027-01-01", "2027-01-02"),
        ("第11章 反常积分", "掌握反常积分定义、收敛性及判别方法。", requirement, "2027-01-03", "2027-01-04"),
        ("第12章 数项级数", "掌握级数收敛、正项级数及常见判别方法。", requirement, "2027-01-05", "2027-01-08"),
        ("第13章 函数列与函数项级数", "学习逐点收敛、一致收敛及相关性质。", requirement, "2027-01-09", "2027-01-12"),
        ("第14章 幂级数", "掌握收敛半径、收敛区间、幂级数性质与展开。", requirement, "2027-01-13", "2027-01-15"),
        ("第15章 傅里叶级数", "学习三角级数与傅里叶级数的基本内容。", requirement, "2027-01-16", "2027-01-17"),
        ("第16章 多元函数的极限与连续", "掌握多元极限、连续性及相关性质。", requirement, "2027-01-18", "2027-01-20"),
        ("第17章 多元函数微分学", "掌握偏导数、全微分、方向导数。", requirement, "2027-01-21", "2027-01-24"),
        ("第18章 隐函数定理及其应用", "学习隐函数、反函数定理及其应用。", requirement, "2027-01-25", "2027-01-27"),
        ("第19章 含参量积分", "掌握含参量积分及相关求导、积分性质。", requirement, "2027-01-28", "2027-01-30"),
        ("第20章 曲线积分", "学习第一类、第二类曲线积分及计算。", requirement, "2027-01-31", "2027-02-01"),
        ("第21章 重积分", "掌握二重积分、三重积分及常见计算。", requirement, "2027-02-02", "2027-02-04"),
        ("机动日：进度检查", "优先补齐前面章节未完成的习题，检查是否有整章尚未达标。", "遗留章节已列出，并补做了最早未完成的部分。", "2027-02-05", "2027-02-05"),
        ("春节弹性安排", "不推进新章。可以轻量复习、补做少量习题，有家庭活动或出行时可以暂停。", "没有强制完成项。若有补做，在进度备注里写明做了什么。", "2027-02-06", "2027-02-12"),
        ("第22章 曲面积分", "学习曲面积分相关概念、性质与计算。", requirement, "2027-02-13", "2027-02-15"),
        ("第23章 向量函数微分学", "学习向量函数的极限、连续与微分。", requirement, "2027-02-16", "2027-02-17"),
        ("总机动：全书验收", "逐章检查课后习题是否全部完成，补做遗留题，整理第二轮清单。", "各章习题完成情况已核对，未掌握内容已写成第二轮清单。", "2027-02-18", "2027-02-19"),
    ]
    for index, row in enumerate(rows):
        name, description, rule, start, end = row
        conn.execute(
            """
            INSERT INTO tasks (
                plan_id, name, description, pass_requirement,
                planned_start, planned_end, completed_at, note, sort_order, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL, '', ?, ?)
            """,
            (plan_id, name, description, rule, start, end, index, created),
        )


def password() -> str:
    chosen = os.environ.get("STUDY_PASSWORD", "").strip()
    if chosen:
        PASSWORD_PATH.write_text(chosen, encoding="utf-8")
        return chosen
    return PASSWORD_PATH.read_text(encoding="utf-8").strip()


def task_state(task: sqlite3.Row, today: str) -> str:
    if task["completed_at"]:
        return "done"
    if task["planned_end"] and task["planned_end"] < today:
        return "overdue"
    return "open"


def attachments_for(conn: sqlite3.Connection, task_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT id, original_name, mime, size, uploaded_at
        FROM attachments WHERE task_id = ? ORDER BY id
        """,
        (task_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def task_dict(conn: sqlite3.Connection, task: sqlite3.Row, today: str) -> dict:
    item = dict(task)
    item["state"] = task_state(task, today)
    item["attachments"] = attachments_for(conn, task["id"])
    return item


def plan_payload(conn: sqlite3.Connection, plan_id: int) -> dict | None:
    plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
    if plan is None:
        return None
    today = date.today().isoformat()
    tasks = conn.execute(
        "SELECT * FROM tasks WHERE plan_id = ? ORDER BY sort_order, planned_start, id",
        (plan_id,),
    ).fetchall()
    items = [task_dict(conn, task, today) for task in tasks]
    return {
        "plan": dict(plan),
        "progress": {
            "total": len(items),
            "done": sum(1 for item in items if item["state"] == "done"),
            "overdue": sum(1 for item in items if item["state"] == "overdue"),
            "open": sum(1 for item in items if item["state"] == "open"),
        },
        "tasks": items,
    }


# AI START
def pick_task(tasks: list[dict], today: str) -> dict | None:
    """挑「现在该做的」任务：先补逾期的（最早到期在前），再是进行中，最后是未来。"""
    open_tasks = [task for task in tasks if not task["completed_at"]]
    if not open_tasks:
        return None
    overdue = sorted(
        (task for task in open_tasks if task["planned_end"] and task["planned_end"] < today),
        key=lambda task: task["planned_end"],
    )
    if overdue:
        return overdue[0]
    active = [
        task
        for task in open_tasks
        if task["planned_start"]
        and task["planned_start"] <= today
        and (not task["planned_end"] or task["planned_end"] >= today)
    ]
    if active:
        return active[0]
    due = [task for task in open_tasks if task["planned_end"] and task["planned_end"] <= today]
    if due:
        return due[0]
    future = [task for task in open_tasks if task["planned_start"] and task["planned_start"] > today]
    return future[0] if future else open_tasks[0]


def brief_task(task: dict | None) -> dict | None:
    if task is None:
        return None
    return {
        "id": task["id"],
        "name": task["name"],
        "planned_start": task["planned_start"],
        "planned_end": task["planned_end"],
        "state": task["state"],
        "attachments": len(task["attachments"]),
        "note": task["note"],
    }
# AI END


OCR_SCRIPT = ROOT / "ocr.ps1"
VISION_CONFIG = DATA / "vision.json"
OCR_ALLOWED = (
    Path.home() / ".dsh-qqbot" / "media",
    DATA / "files",
)


def vision_config() -> dict:
    if not VISION_CONFIG.exists():
        return {}
    try:
        data = json.loads(VISION_CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def run_vision(path: Path, question: str = "") -> str:
    cfg = vision_config()
    if not cfg.get("enabled", False):
        raise RuntimeError("vision.json 里 enabled=false")
    api_key = str(cfg.get("apiKey", "")).strip()
    if not api_key:
        raise RuntimeError("vision.json 没有 apiKey")
    model = str(cfg.get("model", "qwen3-vl-plus"))
    base = str(cfg.get("baseUrl", "")).rstrip("/")
    suffix = path.suffix.lower().lstrip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp", "gif": "gif"}.get(suffix, "png")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    prompt = question.strip() or str(cfg.get("prompt", "描述这张图的内容"))
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{encoded}"}},
                ],
            }
        ],
        "max_tokens": int(cfg.get("maxTokens", 700)),
    }
    request = UrlRequest(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urlopen_request(request, timeout=60) as response:
        data = json.loads(response.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"模型没有返回内容：{str(data)[:200]}")
    return str(choices[0].get("message", {}).get("content", "")).strip()


def ocr_allowed(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    roots = [root.resolve() for root in OCR_ALLOWED if root.exists()]
    temp = Path(os.environ.get("TEMP", "")).resolve() if os.environ.get("TEMP") else None
    for root in roots + ([temp] if temp else []):
        try:
            resolved.relative_to(root)
            return True
        except ValueError:
            continue
    return False


def run_ocr(path: Path) -> str:
    out_file = Path(os.environ.get("TEMP", ".")) / f"ocr-{secrets.token_hex(6)}.txt"
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(OCR_SCRIPT),
            "-Path",
            str(path),
            "-OutFile",
            str(out_file),
        ],
        capture_output=True,
        timeout=60,
    )
    raw = proc.stdout.decode("utf-8", "replace").strip()
    if raw.startswith("OCR_FAILED"):
        out_file.unlink(missing_ok=True)
        raise RuntimeError(raw)
    if not out_file.exists():
        raise RuntimeError(raw or "OCR 脚本没有产生结果")
    text = out_file.read_text(encoding="utf-8", errors="replace")
    out_file.unlink(missing_ok=True)
    # 中文 OCR 会在字之间插空格，合并掉
    text = re.sub(r"(?<=[\u4e00-\u9fff])[ \t]+(?=[\u4e00-\u9fff])", "", text)
    # OCR 常把连字符识别成「一」，在数字之间还原成 -
    text = re.sub(r"(?<=\d)\s*[一—–]\s*(?=\d)", "-", text)
    return text.strip()


def parse_multipart(body: bytes, content_type: str) -> list[tuple[str, str | None, bytes]]:
    boundary = ""
    for piece in content_type.split(";"):
        piece = piece.strip()
        if piece.lower().startswith("boundary="):
            boundary = piece.split("=", 1)[1].strip().strip('"')
    if not boundary:
        raise ValueError("缺少上传边界")
    delimiter = b"--" + boundary.encode("utf-8", "replace")
    parts: list[tuple[str, str | None, bytes]] = []
    for chunk in body.split(delimiter):
        if chunk in (b"", b"--", b"--\r\n") or chunk.startswith(b"--"):
            continue
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        if chunk.endswith(b"\r\n"):
            chunk = chunk[:-2]
        header_blob, sep, data = chunk.partition(b"\r\n\r\n")
        if not sep:
            continue
        headers = header_blob.decode("utf-8", "replace")
        disposition = ""
        for line in headers.split("\r\n"):
            if line.lower().startswith("content-disposition:"):
                disposition = line.split(":", 1)[1]
        name = ""
        filename = None
        for piece in disposition.split(";"):
            piece = piece.strip()
            if piece.startswith("name="):
                name = piece.split("=", 1)[1].strip().strip('"')
            elif piece.startswith("filename="):
                filename = piece.split("=", 1)[1].strip().strip('"')
        if name:
            parts.append((name, filename, data))
    return parts


class App(BaseHTTPRequestHandler):
    server_version = "StudyCheck/1.0"

    def log_message(self, fmt: str, *args) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        # AI START
        if path.startswith("/api/bot/") and self.bot_get(path):
            return
        # AI END
        if path in ("/", "/index.html"):
            self.send_file(STATIC / "index.html", "text/html; charset=utf-8", cache=False)
            return
        if path == "/app.css":
            self.send_file(STATIC / "app.css", "text/css; charset=utf-8", cache=False)
            return
        if path == "/app.js":
            self.send_file(STATIC / "app.js", "text/javascript; charset=utf-8", cache=False)
            return
        # AI START
        if path in ("/m", "/m/"):
            self.send_file(STATIC / "m.html", "text/html; charset=utf-8", cache=False)
            return
        if path == "/m.css":
            self.send_file(STATIC / "m.css", "text/css; charset=utf-8", cache=False)
            return
        if path == "/m.js":
            self.send_file(STATIC / "m.js", "text/javascript; charset=utf-8", cache=False)
            return
        if path == "/api/version":
            self.send_json({"version": app_version()})
            return
        # AI END
        if path == "/manifest.webmanifest":
            self.send_file(STATIC / "manifest.webmanifest", "application/manifest+json")
            return
        if path == "/api/me":
            if not self.authorized():
                self.send_json({"ok": False}, 401)
                return
            self.send_json({"ok": True})
            return
        if path == "/api/plans":
            # AI START
            with db_lock:
                conn = connect()
                rows = conn.execute("SELECT id, title, summary, created_at FROM plans ORDER BY id").fetchall()
                conn.close()
            self.send_json({"plans": [dict(row) for row in rows]})
            return
        if path.startswith("/api/plans/"):
            # AI START
            plan_id = self.int_tail(path, "/api/plans/")
            if plan_id is None:
                self.send_json({"error": "计划不存在"}, 404)
                return
            with db_lock:
                conn = connect()
                payload = plan_payload(conn, plan_id)
                conn.close()
            if payload is None:
                self.send_json({"error": "计划不存在"}, 404)
                return
            self.send_json(payload)
            return
        if path.startswith("/api/attachments/"):
            # AI START
            attachment_id = self.int_tail(path, "/api/attachments/")
            self.send_attachment(attachment_id)
            return
        self.send_json({"error": "没有这个地址"}, 404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        # AI START
        if path.startswith("/api/bot/") and self.bot_post(path):
            return
        # AI END
        if path == "/api/login":
            data = self.read_json()
            given = str(data.get("password", ""))
            if not secrets.compare_digest(given, password()):
                self.send_json({"error": "口令不对"}, 401)
                return
            token = secrets.token_urlsafe(24)
            with db_lock:
                conn = connect()
                conn.execute("INSERT INTO sessions (token, created_at) VALUES (?, ?)", (token, now_text()))
                conn.commit()
                conn.close()
            secure = self.headers.get("X-Forwarded-Proto", "http") == "https"
            # AI START
            cookie = f"study_session={token}; HttpOnly; Path=/; Max-Age=34560000; SameSite=Lax"
            # AI END
            if secure:
                cookie += "; Secure"
            self.send_json({"ok": True}, extra_headers={"Set-Cookie": cookie})
            return
        if path == "/api/logout":
            token = self.session_token()
            if token:
                with db_lock:
                    conn = connect()
                    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                    conn.commit()
                    conn.close()
            self.send_json({"ok": True}, extra_headers={"Set-Cookie": "study_session=; HttpOnly; Path=/; Max-Age=0"})
            return
        # AI START
        if path.startswith("/api/tasks/") and path.endswith("/complete"):
            task_id = self.int_tail(path[: -len("/complete")], "/api/tasks/")
            data = self.read_json()
            done = bool(data.get("done"))
            completed = now_text() if done else None
            with db_lock:
                conn = connect()
                found = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
                if found is None:
                    conn.close()
                    self.send_json({"error": "任务不存在"}, 404)
                    return
                # AI START
                if done:
                    count = conn.execute(
                        "SELECT COUNT(*) AS n FROM attachments WHERE task_id = ?",
                        (task_id,),
                    ).fetchone()["n"]
                    if count == 0:
                        conn.close()
                        self.send_json({"error": "标记完成前需要先上传附件"}, 400)
                        return
                # AI END
                conn.execute("UPDATE tasks SET completed_at = ? WHERE id = ?", (completed, task_id))
                conn.commit()
                conn.close()
            self.send_json({"completed_at": completed})
            return
        if path.startswith("/api/tasks/") and path.endswith("/attachments"):
            task_id = self.int_tail(path[: -len("/attachments")], "/api/tasks/")
            self.save_upload(task_id)
            return
        # AI END
        if not self.require_auth():
            return
        if path == "/api/plans":
            data = self.read_json()
            title = str(data.get("title", "")).strip()
            if not title:
                self.send_json({"error": "计划需要一个名称"}, 400)
                return
            summary = str(data.get("summary", "")).strip()
            with db_lock:
                conn = connect()
                cur = conn.execute(
                    "INSERT INTO plans (title, summary, created_at) VALUES (?, ?, ?)",
                    (title, summary, now_text()),
                )
                plan_id = cur.lastrowid
                conn.commit()
                conn.close()
            self.send_json({"id": plan_id}, 201)
            return
        if path.startswith("/api/plans/") and path.endswith("/tasks"):
            plan_id = self.int_tail(path[: -len("/tasks")], "/api/plans/")
            data = self.read_json()
            self.save_task(plan_id, None, data)
            return
        self.send_json({"error": "没有这个地址"}, 404)

    def do_PATCH(self) -> None:
        path = urlparse(self.path).path
        # AI START
        if path.startswith("/api/tasks/"):
            task_id = self.int_tail(path, "/api/tasks/")
            data = self.read_json()
            # AI START
            if self.authorized() and "name" in data:
                self.save_task(None, task_id, data)
            else:
                self.save_note_only(task_id, data)
            # AI END
            return
        # AI END
        self.send_json({"error": "没有这个地址"}, 404)

    def save_note_only(self, task_id: int | None, data: dict) -> None:
        # AI START
        if task_id is None:
            self.send_json({"error": "任务不存在"}, 404)
            return
        note = str(data.get("note", "")).strip()
        with db_lock:
            conn = connect()
            found = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if found is None:
                conn.close()
                self.send_json({"error": "任务不存在"}, 404)
                return
            conn.execute("UPDATE tasks SET note = ? WHERE id = ?", (note, task_id))
            conn.commit()
            conn.close()
        self.send_json({"id": task_id})
        # AI END

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        # AI START
        if path.startswith("/api/attachments/"):
            attachment_id = self.int_tail(path, "/api/attachments/")
            with db_lock:
                conn = connect()
                row = conn.execute("SELECT stored_name FROM attachments WHERE id = ?", (attachment_id,)).fetchone()
                if row is None:
                    conn.close()
                    self.send_json({"error": "附件不存在"}, 404)
                    return
                conn.execute("DELETE FROM attachments WHERE id = ?", (attachment_id,))
                conn.commit()
                conn.close()
            stored = FILES / row["stored_name"]
            if stored.exists():
                stored.unlink()
            self.send_json({"ok": True})
            return
        if not self.require_auth():
            return
        # AI END
        if path.startswith("/api/tasks/"):
            task_id = self.int_tail(path, "/api/tasks/")
            with db_lock:
                conn = connect()
                rows = conn.execute("SELECT stored_name FROM attachments WHERE task_id = ?", (task_id,)).fetchall()
                found = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
                if found is None:
                    conn.close()
                    self.send_json({"error": "任务不存在"}, 404)
                    return
                conn.execute("DELETE FROM attachments WHERE task_id = ?", (task_id,))
                conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
                conn.commit()
                conn.close()
            for row in rows:
                stored = FILES / row["stored_name"]
                if stored.exists():
                    stored.unlink()
            self.send_json({"ok": True})
            return
        self.send_json({"error": "没有这个地址"}, 404)

    def save_task(self, plan_id: int | None, task_id: int | None, data: dict) -> None:
        name = str(data.get("name", "")).strip()
        if not name:
            self.send_json({"error": "任务需要一个名称"}, 400)
            return
        description = str(data.get("description", "")).strip()
        rule = str(data.get("pass_requirement", "")).strip()
        note = str(data.get("note", "")).strip()
        start = self.clean_date(data.get("planned_start"))
        end = self.clean_date(data.get("planned_end"))
        if start and end and end < start:
            self.send_json({"error": "计划结束日期要在开始日期之后"}, 400)
            return
        with db_lock:
            conn = connect()
            if task_id is None:
                plan = conn.execute("SELECT id FROM plans WHERE id = ?", (plan_id,)).fetchone()
                if plan is None:
                    conn.close()
                    self.send_json({"error": "计划不存在"}, 404)
                    return
                order = conn.execute(
                    "SELECT COALESCE(MAX(sort_order), -1) + 1 AS n FROM tasks WHERE plan_id = ?",
                    (plan_id,),
                ).fetchone()["n"]
                cur = conn.execute(
                    """
                    INSERT INTO tasks (
                        plan_id, name, description, pass_requirement,
                        planned_start, planned_end, completed_at, note, sort_order, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, NULL, ?, ?, ?)
                    """,
                    (plan_id, name, description, rule, start, end, note, order, now_text()),
                )
                new_id = cur.lastrowid
            else:
                found = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
                if found is None:
                    conn.close()
                    self.send_json({"error": "任务不存在"}, 404)
                    return
                conn.execute(
                    """
                    UPDATE tasks
                    SET name = ?, description = ?, pass_requirement = ?,
                        planned_start = ?, planned_end = ?, note = ?
                    WHERE id = ?
                    """,
                    (name, description, rule, start, end, note, task_id),
                )
                new_id = task_id
            conn.commit()
            conn.close()
        self.send_json({"id": new_id})

    def save_upload(self, task_id: int | None) -> None:
        if task_id is None:
            self.send_json({"error": "任务不存在"}, 404)
            return
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > MAX_UPLOAD:
            self.send_json({"error": "附件为空或超过 32MB"}, 400)
            return
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        try:
            parts = parse_multipart(body, content_type)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)
            return
        saved = []
        with db_lock:
            conn = connect()
            found = conn.execute("SELECT id FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if found is None:
                conn.close()
                self.send_json({"error": "任务不存在"}, 404)
                return
            for _name, filename, data in parts:
                if not filename:
                    continue
                original = Path(filename).name
                suffix = Path(original).suffix.lower()
                if suffix in BLOCKED_SUFFIXES:
                    conn.close()
                    self.send_json({"error": "这个文件类型不能上传"}, 400)
                    return
                if not data:
                    continue
                stored = secrets.token_hex(16) + suffix
                (FILES / stored).write_bytes(data)
                mime = mimetypes.guess_type(original)[0] or "application/octet-stream"
                cur = conn.execute(
                    """
                    INSERT INTO attachments (task_id, original_name, stored_name, mime, size, uploaded_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (task_id, original, stored, mime, len(data), now_text()),
                )
                saved.append({"id": cur.lastrowid, "original_name": original, "size": len(data)})
            conn.commit()
            conn.close()
        if not saved:
            self.send_json({"error": "没有收到文件"}, 400)
            return
        self.send_json({"attachments": saved}, 201)

    def send_attachment(self, attachment_id: int | None) -> None:
        if attachment_id is None:
            self.send_json({"error": "附件不存在"}, 404)
            return
        with db_lock:
            conn = connect()
            row = conn.execute("SELECT * FROM attachments WHERE id = ?", (attachment_id,)).fetchone()
            conn.close()
        if row is None:
            self.send_json({"error": "附件不存在"}, 404)
            return
        stored = FILES / row["stored_name"]
        if not stored.exists():
            self.send_json({"error": "附件文件已丢失"}, 404)
            return
        data = stored.read_bytes()
        disposition = "inline" if str(row["mime"]).startswith("image/") else "attachment"
        filename = quote(row["original_name"])
        self.send_bytes(
            data,
            200,
            row["mime"],
            {"Content-Disposition": f"{disposition}; filename*=UTF-8''{filename}"},
        )

    # AI START
    # ── 机器人接口：给 QQ 机器人（dsh-qqbot）用，token 鉴权，只绑 127.0.0.1 ──
    def bot_token(self) -> str:
        if not BOT_TOKEN_PATH.exists():
            BOT_TOKEN_PATH.write_text(secrets.token_urlsafe(18), encoding="utf-8")
        return BOT_TOKEN_PATH.read_text(encoding="utf-8").strip()

    def bot_allowed(self) -> bool:
        expected = self.bot_token()
        given = self.headers.get("X-Bot-Token", "").strip()
        if not given:
            given = (parse_qs(urlparse(self.path).query).get("token") or [""])[0].strip()
        return bool(given) and secrets.compare_digest(given, expected)

    def members_doc(self) -> dict:
        if not MEMBERS_PATH.exists():
            return {}
        try:
            data = json.loads(MEMBERS_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def members(self) -> dict:
        members = self.members_doc().get("members")
        return members if isinstance(members, dict) else {}

    def ensure_member(self, openid: str, name: str = "") -> tuple[dict | None, bool]:
        """查成员；查不到且开了 autoRegister 就登记成打卡的人（不是教练的那个）。"""
        member = self.members().get(openid)
        if member is not None:
            return member, False
        if not self.members_doc().get("autoRegister", True):
            return None, False
        with db_lock:
            conn = connect()
            try:
                first = conn.execute("SELECT id FROM plans ORDER BY id LIMIT 1").fetchone()
            finally:
                conn.close()
        if first is None:
            return None, False
        member = {
            "name": name.strip() or "同学",
            "role": "student",
            "plan_id": int(first["id"]),
            "tone": "温和但坚定，先肯定再催",
        }
        self.save_member(openid, member)
        return member, True

    def save_member(self, openid: str, member: dict) -> None:
        data = {}
        if MEMBERS_PATH.exists():
            try:
                loaded = json.loads(MEMBERS_PATH.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    data = loaded
            except (OSError, json.JSONDecodeError):
                data = {}
        members = data.get("members")
        if not isinstance(members, dict):
            members = {}
        members[openid] = member
        data["members"] = members
        MEMBERS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def member_snapshot(self, conn: sqlite3.Connection, openid: str, today: str) -> dict:
        member = self.members().get(openid)
        if member is None:
            return {
                "ok": False,
                "known": False,
                "openid": openid,
                "error": "这个 openid 还没登记，需要写进 data/members.json",
            }
        latest = memory_store.latest_digest(openid)
        base = {
            "ok": True,
            "known": True,
            "openid": openid,
            "name": str(member.get("name", "")),
            "role": str(member.get("role", "student")),
            "tone": str(member.get("tone", "")),
            "memory": {
                "digest": latest["text"] if latest else "",
                "digest_at": latest["created_at"] if latest else "",
                "promises": [memory_store.brief(item) for item in memory_store.promises(openid)],
                "recent": [memory_store.brief(item) for item in memory_store.recent(openid)],
                "stats": memory_store.stats(openid),
            },
        }
        plan_id = member.get("plan_id")
        if str(member.get("role", "student")) == "coach" and not isinstance(plan_id, int):
            base["note"] = "监督者，没有自己的打卡计划；看整体用 /api/bot/digest"
            return base
        if not isinstance(plan_id, int):
            base.update({"ok": False, "error": "还没绑定计划（members.json 里补 plan_id）"})
            return base
        payload = plan_payload(conn, plan_id)
        if payload is None:
            base.update({"ok": False, "error": f"计划 {plan_id} 不存在"})
            return base
        tasks = payload["tasks"]
        open_tasks = [task for task in tasks if not task["completed_at"]]
        done_today = [task for task in tasks if str(task["completed_at"] or "").startswith(today)]
        overdue = [task for task in open_tasks if task["planned_end"] and task["planned_end"] < today]
        due_today = [
            task
            for task in open_tasks
            if task["planned_start"]
            and task["planned_start"] <= today
            and (not task["planned_end"] or task["planned_end"] >= today)
        ]
        current = pick_task(tasks, today)
        rest = [task for task in tasks if current is None or task["id"] != current["id"]]
        next_task = pick_task(rest, today)
        progress = payload["progress"]
        base.update(
            {
                "today": today,
                "plan": {"id": payload["plan"]["id"], "title": payload["plan"]["title"]},
                "progress": progress,
                "percent": round(100 * progress["done"] / max(1, progress["total"])),
                "checked_in_today": bool(done_today),
                "done_today": [brief_task(task) for task in done_today],
                "due_today": [brief_task(task) for task in due_today],
                "overdue": [brief_task(task) for task in overdue],
                "current": brief_task(current),
                "next": brief_task(next_task),
            }
        )
        return base

    def read_image_target(self) -> tuple[Path | None, bool, dict]:
        """从 multipart 文件或 JSON 的 path 解析出图片；失败时已经回过包，返回 (None, False, {})。"""
        content_type = self.headers.get("Content-Type", "")
        length = int(self.headers.get("Content-Length", "0") or "0")
        if content_type.startswith("multipart/form-data"):
            if length <= 0 or length > MAX_UPLOAD:
                self.send_json({"error": "图片为空或超过 32MB"}, 400)
                return None, False, {}
            body = self.rfile.read(length)
            try:
                parts = parse_multipart(body, content_type)
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 400)
                return None, False, {}
            blob = next((item for item in parts if item[1]), None)
            if blob is None:
                self.send_json({"error": "没收到图片"}, 400)
                return None, False, {}
            suffix = Path(blob[1] or "img.png").suffix or ".png"
            target = Path(os.environ.get("TEMP", ".")) / f"img-{secrets.token_hex(6)}{suffix}"
            target.write_bytes(blob[2])
            fields = {
                name: data.decode("utf-8", "replace")
                for name, filename, data in parts
                if not filename
            }
            return target, True, fields
        data = self.read_json()
        raw = str(data.get("path", "")).strip()
        if not raw:
            self.send_json({"error": "需要 path 或图片文件"}, 400)
            return None, False, {}
        if raw.startswith(("http://", "https://")):
            # QQ 有时只给临时下载链接（没落到本地），这里兜底抓一次
            if not any(host in raw for host in ("qq.com", "gtimg.cn", "qpic.cn")):
                self.send_json({"error": "只允许拉取 QQ 的图片链接"}, 403)
                return None, False, {}
            try:
                with urlopen_request(UrlRequest(raw, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as resp:
                    blob = resp.read(MAX_UPLOAD + 1)
            except Exception as exc:  # noqa: BLE001
                self.send_json({"error": f"下载图片失败：{exc}"}, 502)
                return None, False, {}
            if len(blob) > MAX_UPLOAD:
                self.send_json({"error": "图片超过 32MB"}, 400)
                return None, False, {}
            suffix = ".png"
            for candidate in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
                if candidate in raw.lower():
                    suffix = candidate
                    break
            target = Path(os.environ.get("TEMP", ".")) / f"img-{secrets.token_hex(6)}{suffix}"
            target.write_bytes(blob)
            return target, True, data
        target = Path(raw)
        if not target.exists():
            self.send_json({"error": "找不到这个图片"}, 404)
            return None, False, {}
        if not ocr_allowed(target):
            self.send_json({"error": "只允许读 QQ 媒体目录和打卡附件目录里的图片"}, 403)
            return None, False, {}
        return target, False, data

    def bot_get(self, path: str) -> bool:
        if not self.bot_allowed():
            self.send_json({"error": "缺少或错误的 X-Bot-Token"}, 401)
            return True
        query = parse_qs(urlparse(self.path).query)
        openid = (query.get("openid") or [""])[0].strip()
        today = date.today().isoformat()
        with db_lock:
            conn = connect()
            try:
                if path == "/api/bot/whoami":
                    name = (query.get("name") or [""])[0]
                    member, created = self.ensure_member(openid, name)
                    if member is None:
                        self.send_json({"ok": False, "known": False, "openid": openid})
                    else:
                        self.send_json(
                            {
                                "ok": True,
                                "known": True,
                                "openid": openid,
                                "name": str(member.get("name", "")),
                                "role": str(member.get("role", "student")),
                                "tone": str(member.get("tone", "")),
                                "plan_id": member.get("plan_id"),
                                "auto_registered": created,
                            }
                        )
                    return True
                if path == "/api/bot/progress":
                    if not openid:
                        self.send_json({"error": "缺少 openid"}, 400)
                        return True
                    self.ensure_member(openid, (query.get("name") or [""])[0])
                    self.send_json(self.member_snapshot(conn, openid, today))
                    return True
                if path == "/api/bot/memo":
                    if not openid:
                        self.send_json({"error": "缺少 openid"}, 400)
                        return True
                    raw_limit = (query.get("limit") or [""])[0]
                    limit = int(raw_limit) if raw_limit.isdigit() else None
                    latest = memory_store.latest_digest(openid)
                    self.send_json(
                        {
                            "ok": True,
                            "openid": openid,
                            "digest": latest["text"] if latest else "",
                            "digest_at": latest["created_at"] if latest else "",
                            "memos": [
                                memory_store.brief(item)
                                for item in memory_store.recent(openid, limit)
                            ],
                            "stats": memory_store.stats(openid),
                        }
                    )
                    return True
                if path == "/api/bot/memo/pending":
                    if not openid:
                        self.send_json({"error": "缺少 openid"}, 400)
                        return True
                    items = memory_store.pending(openid)
                    self.send_json(
                        {
                            "ok": True,
                            "openid": openid,
                            "count": len(items),
                            "covers_until": max((item["id"] for item in items), default=0),
                            "memos": [memory_store.brief(item) for item in items],
                        }
                    )
                    return True
                if path == "/api/bot/rules":
                    self.send_json(discipline_book.rulebook())
                    return True
                if path == "/api/bot/discipline":
                    if not openid:
                        self.send_json({"error": "缺少 openid"}, 400)
                        return True
                    self.send_json(
                        {
                            "ok": True,
                            "summary": discipline_book.summary(openid),
                            "entries": discipline_book.history(openid, 10),
                        }
                    )
                    return True
                if path == "/api/bot/media":
                    minutes = (query.get("minutes") or ["30"])[0]
                    limit = (query.get("limit") or ["10"])[0]
                    try:
                        window = max(1, min(int(minutes), 24 * 60))
                    except ValueError:
                        window = 30
                    try:
                        top = max(1, min(int(limit), 30))
                    except ValueError:
                        top = 10
                    media_dir = Path.home() / ".dsh-qqbot" / "media"
                    cutoff = time.time() - window * 60
                    items = []
                    if media_dir.exists():
                        for entry in sorted(
                            media_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True
                        ):
                            if not entry.is_file():
                                continue
                            stat = entry.stat()
                            if stat.st_mtime < cutoff:
                                continue
                            items.append(
                                {
                                    "path": str(entry),
                                    "name": entry.name,
                                    "minutes_ago": int((time.time() - stat.st_mtime) / 60),
                                    "size": stat.st_size,
                                }
                            )
                            if len(items) >= top:
                                break
                    self.send_json({"ok": True, "minutes": window, "files": items})
                    return True
                if path == "/api/bot/digest":
                    members = self.members()
                    items = [
                        self.member_snapshot(conn, key, today)
                        for key in members
                        if not key.startswith("_")
                    ]
                    pending = [item for item in items if not item.get("known")]
                    plans = []
                    for row in conn.execute("SELECT id FROM plans ORDER BY id").fetchall():
                        payload = plan_payload(conn, row["id"])
                        if payload is None:
                            continue
                        tasks = payload["tasks"]
                        plans.append(
                            {
                                "id": payload["plan"]["id"],
                                "title": payload["plan"]["title"],
                                "progress": payload["progress"],
                                "current": brief_task(pick_task(tasks, today)),
                                "overdue": [
                                    brief_task(task)
                                    for task in tasks
                                    if not task["completed_at"]
                                    and task["planned_end"]
                                    and task["planned_end"] < today
                                ][:3],
                            }
                        )
                    self.send_json(
                        {
                            "ok": True,
                            "today": today,
                            "plans": plans,
                            "members": items,
                            "unknown_count": len(pending),
                        }
                    )
                    return True
            finally:
                conn.close()
        self.send_json({"error": "没有这个地址"}, 404)
        return True

    def bot_post(self, path: str) -> bool:
        if not self.bot_allowed():
            self.send_json({"error": "缺少或错误的 X-Bot-Token"}, 401)
            return True
        if path == "/api/bot/claim":
            query = parse_qs(urlparse(self.path).query)
            openid = (query.get("openid") or [""])[0].strip()
            name = (query.get("name") or [""])[0].strip()
            if not openid:
                self.send_json({"error": "缺少 openid"}, 400)
                return True
            existing = self.members().get(openid)
            if existing:
                self.send_json({"ok": True, "created": False, "member": existing})
                return True
            with db_lock:
                conn = connect()
                try:
                    first = conn.execute("SELECT id FROM plans ORDER BY id LIMIT 1").fetchone()
                finally:
                    conn.close()
            if first is None:
                self.send_json({"error": "系统里还没有计划，先建一个"}, 400)
                return True
            member = {
                "name": name or "同学",
                "role": "student",
                "plan_id": int(first["id"]),
                "tone": "温和但坚定，先肯定再催",
            }
            self.save_member(openid, member)
            self.send_json({"ok": True, "created": True, "member": member})
            return True
        if path in ("/api/bot/ocr", "/api/bot/vision"):
            target_path, temp_written, fields = self.read_image_target()
            if target_path is None:
                return True
            try:
                if path == "/api/bot/ocr":
                    text = run_ocr(target_path)
                    payload_out = {"ok": True, "chars": len(text), "text": text}
                else:
                    question = str(fields.get("question", "")).strip()
                    description = run_vision(target_path, question)
                    cfg = vision_config()
                    payload_out = {
                        "ok": True,
                        "model": cfg.get("model", ""),
                        "chars": len(description),
                        "description": description,
                    }
            except Exception as exc:  # noqa: BLE001
                self.send_json({"error": f"识别失败：{exc}"}, 500)
                return True
            finally:
                if temp_written:
                    target_path.unlink(missing_ok=True)
            self.send_json(payload_out)
            return True
        if path == "/api/bot/memo/digest":
            data = self.read_json()
            digest_openid = str(data.get("openid", "")).strip()
            digest_text = str(data.get("text", "")).strip()
            covers = data.get("covers_until", 0)
            if not digest_openid or not digest_text:
                self.send_json({"error": "需要 openid 和 text"}, 400)
                return True
            if not isinstance(covers, int) or covers <= 0:
                covers = max((item["id"] for item in memory_store.pending(digest_openid)), default=0)
            try:
                saved = memory_store.save_digest(digest_openid, digest_text, covers)
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 400)
                return True
            self.send_json(
                {
                    "ok": True,
                    "digest": saved["text"],
                    "covers_until": saved["covers_until"],
                    "stats": memory_store.stats(digest_openid),
                }
            )
            return True
        if path == "/api/bot/memo/status":
            data = self.read_json()
            memo_id = data.get("id")
            status = str(data.get("status", "done")).strip()
            if not isinstance(memo_id, int):
                self.send_json({"error": "需要记忆 id"}, 400)
                return True
            self.send_json(memory_store.set_status(memo_id, status))
            return True
        if path == "/api/bot/memo":
            query = parse_qs(urlparse(self.path).query)
            data = self.read_json()
            openid = ((query.get("openid") or [""])[0] or str(data.get("openid", ""))).strip()
            text = str(data.get("text", "")).strip()
            kind = str(data.get("kind", "note")).strip()
            if not openid or not text:
                self.send_json({"error": "需要 openid 和 text"}, 400)
                return True
            if self.members().get(openid) is None:
                self.send_json({"ok": False, "known": False, "error": "这个 openid 还没登记"}, 403)
                return True
            try:
                item = memory_store.add(
                    openid,
                    text,
                    kind,
                    str(data.get("due_on", "")).strip() or None,
                    str(data.get("status", "open")).strip() or "open",
                )
            except ValueError as exc:
                self.send_json({"error": str(exc)}, 400)
                return True
            self.send_json({"ok": True, "memo": memory_store.brief(item)})
            return True
        if path == "/api/bot/discipline":
            data = self.read_json()
            openid = str(data.get("openid", "")).strip()
            rule = str(data.get("rule", "")).strip()
            reason = str(data.get("reason", "")).strip()
            if not openid or not rule:
                self.send_json({"error": "需要 openid 和 rule"}, 400)
                return True
            if self.members().get(openid) is None:
                self.send_json({"ok": False, "known": False, "error": "这个 openid 还没登记"}, 403)
                return True
            # AI START
            result = discipline_book.propose(
                openid,
                rule,
                reason,
                str(data.get("tool", "")).strip(),
                int(data.get("count", 0) or 0),
                str(data.get("due_on", "")).strip(),
            )
            # AI END
            self.send_json(result, 200 if result.get("ok") else 400)
            return True
        if path == "/api/bot/discipline/done":
            data = self.read_json()
            entry_id = data.get("id")
            if not isinstance(entry_id, int):
                self.send_json({"error": "需要记录 id"}, 400)
                return True
            self.send_json(discipline_book.mark_done(entry_id, bool(data.get("done", True))))
            return True
        if path != "/api/bot/checkin":
            self.send_json({"error": "没有这个地址"}, 404)
            return True
        openid = (parse_qs(urlparse(self.path).query).get("openid") or [""])[0].strip()
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0 or length > MAX_UPLOAD:
            self.send_json({"error": "打卡内容为空或超过 32MB"}, 400)
            return True
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")
        try:
            parts = parse_multipart(body, content_type)
        except ValueError as exc:
            self.send_json({"error": str(exc)}, 400)
            return True
        fields: dict[str, str] = {}
        files = []
        for name, filename, data in parts:
            if filename:
                files.append((name, filename, data))
            else:
                fields[name] = data.decode("utf-8", "replace")
        openid = openid or fields.get("openid", "").strip()
        if not openid:
            self.send_json({"error": "缺少 openid"}, 400)
            return True
        member = self.ensure_member(openid, fields.get("name", ""))[0]
        if member is None:
            self.send_json(
                {"ok": False, "known": False, "openid": openid, "error": "这个 openid 还没登记"},
                403,
            )
            return True
        plan_id = member.get("plan_id")
        if not isinstance(plan_id, int):
            self.send_json({"ok": False, "error": "还没绑定计划"}, 400)
            return True
        note = fields.get("note", "").strip()
        name_hint = fields.get("task", "").strip()
        today = date.today().isoformat()
        with db_lock:
            conn = connect()
            try:
                payload = plan_payload(conn, plan_id)
                if payload is None:
                    self.send_json({"ok": False, "error": f"计划 {plan_id} 不存在"}, 404)
                    return True
                tasks = payload["tasks"]
                wanted = fields.get("task_id", "").strip()
                if wanted.isdigit():
                    target = next((task for task in tasks if task["id"] == int(wanted)), None)
                    if target is None:
                        self.send_json({"error": "这个任务不属于该成员的计划"}, 400)
                        return True
                elif name_hint:
                    target = next((task for task in tasks if name_hint in task["name"]), None)
                    if target is None:
                        self.send_json(
                            {
                                "ok": False,
                                "reason": "no-match",
                                "error": f"没有名字含「{name_hint}」的任务",
                                "candidates": [brief_task(task) for task in tasks if not task["completed_at"]][:5],
                            },
                            404,
                        )
                        return True
                else:
                    open_tasks = [task for task in tasks if not task["completed_at"]]
                    if not open_tasks:
                        self.send_json({"ok": False, "reason": "all-done", "error": "计划里已经没有未完成的任务"}, 409)
                        return True
                    if len(open_tasks) > 1:
                        # 有不止一项没完成：不替她猜，先问清楚是哪一章
                        ranked: list[dict] = []
                        pool = list(open_tasks)
                        while pool and len(ranked) < 4:
                            head = pick_task(pool, today)
                            if head is None:
                                break
                            ranked.append(brief_task(head))
                            pool = [task for task in pool if task["id"] != head["id"]]
                        self.send_json(
                            {
                                "ok": False,
                                "reason": "need-task",
                                "question": "这是第几章？",
                                "hint": "让她回一个章节名/序号，再用 task= 重新提交",
                                "candidates": ranked,
                            },
                            409,
                        )
                        return True
                    target = open_tasks[0]
                if target["completed_at"]:
                    self.send_json(
                        {"ok": False, "reason": "already-done", "task": brief_task(target)},
                        409,
                    )
                    return True
                saved, error = self.save_parts(conn, target["id"], files)
                if error:
                    conn.rollback()
                    self.send_json({"error": error}, 400)
                    return True
                if not saved and not target["attachments"]:
                    conn.rollback()
                    self.send_json({"error": "打卡至少要带一张图或一个文件"}, 400)
                    return True
                if note:
                    conn.execute("UPDATE tasks SET note = ? WHERE id = ?", (note, target["id"]))
                conn.execute(
                    "UPDATE tasks SET completed_at = ? WHERE id = ?", (now_text(), target["id"])
                )
                conn.commit()
                fresh = plan_payload(conn, plan_id)
                done_task = next((task for task in fresh["tasks"] if task["id"] == target["id"]), None)
                self.send_json(
                    {
                        "ok": True,
                        "task": brief_task(done_task),
                        "attachments": saved,
                        "progress": fresh["progress"],
                        "next": brief_task(pick_task(fresh["tasks"], today)),
                        "name": str(member.get("name", "")),
                    }
                )
                return True
            finally:
                conn.close()

    def save_parts(
        self, conn: sqlite3.Connection, task_id: int, parts: list[tuple[str, str | None, bytes]]
    ) -> tuple[list[dict], str | None]:
        saved: list[dict] = []
        for _name, filename, data in parts:
            if not filename:
                continue
            original = Path(filename).name
            suffix = Path(original).suffix.lower()
            if suffix in BLOCKED_SUFFIXES:
                return saved, "这个文件类型不能上传"
            if not data:
                continue
            stored = secrets.token_hex(16) + suffix
            (FILES / stored).write_bytes(data)
            mime = mimetypes.guess_type(original)[0] or "application/octet-stream"
            cur = conn.execute(
                """
                INSERT INTO attachments (task_id, original_name, stored_name, mime, size, uploaded_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (task_id, original, stored, mime, len(data), now_text()),
            )
            saved.append({"id": cur.lastrowid, "original_name": original, "size": len(data)})
        return saved, None
    # AI END

    def authorized(self) -> bool:
        token = self.session_token()
        if not token:
            return False
        with db_lock:
            conn = connect()
            row = conn.execute("SELECT token FROM sessions WHERE token = ?", (token,)).fetchone()
            conn.close()
        return row is not None

    def require_auth(self) -> bool:
        if self.authorized():
            return True
        self.send_json({"error": "请先登录"}, 401)
        return False

    def session_token(self) -> str:
        raw = self.headers.get("Cookie", "")
        for piece in raw.split(";"):
            piece = piece.strip()
            if piece.startswith("study_session="):
                return piece.split("=", 1)[1]
        return ""

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError:
            return {}
        return data if isinstance(data, dict) else {}

    def clean_date(self, value) -> str | None:
        text = str(value or "").strip()
        if not text:
            return None
        try:
            return date.fromisoformat(text).isoformat()
        except ValueError:
            return None

    def int_tail(self, path: str, prefix: str) -> int | None:
        tail = path[len(prefix):].strip("/")
        if not tail.isdigit():
            return None
        return int(tail)

    def send_file(self, path: Path, content_type: str, cache: bool = True) -> None:
        if not path.exists():
            self.send_json({"error": "页面文件缺失"}, 500)
            return
        # AI START
        headers = None if cache else {"Cache-Control": "no-store"}
        self.send_bytes(path.read_bytes(), 200, content_type, headers)
        # AI END

    def send_json(self, payload: dict, status: int = 200, extra_headers: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {"Cache-Control": "no-store"}
        if extra_headers:
            headers.update(extra_headers)
        self.send_bytes(body, status, "application/json; charset=utf-8", headers)

    def send_bytes(self, body: bytes, status: int, content_type: str, extra_headers: dict | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    init_db()
    print(f"STUDY_URL=http://{HOST}:{PORT}", flush=True)
    print("STUDY_READY=1", flush=True)
    server = ThreadingHTTPServer((HOST, PORT), App)
    server.serve_forever()


if __name__ == "__main__":
    main()
# AI END
