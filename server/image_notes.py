# AI START
"""图片只在第一次收到时看一眼，记下一句。之后按编号再细看。"""
from __future__ import annotations

import base64
import json
import msvcrt
from datetime import datetime
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
NOTES_PATH = DATA / "image-notes.json"
VISION_CONFIG = DATA / "vision.json"
MEDIA = Path.home() / ".dsh-qqbot" / "media"
ALLOWED = (MEDIA, DATA / "files")
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}
FIRST_LOOK = "用一句到两句中文记下这张图是什么。学习笔记就说像哪一科、大概写了多少；表情、聊天截图、自拍或和学习无关的，直接说不是学习。不要写长。"


def _allowed(path: Path) -> bool:
    try:
        resolved = path.resolve()
    except OSError:
        return False
    if resolved.suffix.lower() not in IMAGE_SUFFIXES or not resolved.is_file():
        return False
    for root in ALLOWED:
        try:
            resolved.relative_to(root.resolve())
            return True
        except (OSError, ValueError):
            continue
    return False


def _load(handle_notes: dict | None = None) -> dict:
    if not NOTES_PATH.exists():
        return {"next_id": 1, "notes": []}
    try:
        data = json.loads(NOTES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"next_id": 1, "notes": []}
    if not isinstance(data, dict):
        return {"next_id": 1, "notes": []}
    notes = data.get("notes")
    if not isinstance(notes, list):
        notes = []
    try:
        next_id = int(data.get("next_id") or 1)
    except (TypeError, ValueError):
        next_id = 1
    return {"next_id": next_id, "notes": notes}


def _save(data: dict) -> None:
    NOTES_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = NOTES_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(NOTES_PATH)


def _locked():
    NOTES_PATH.parent.mkdir(parents=True, exist_ok=True)
    handle = (NOTES_PATH.parent / "image-notes.lock").open("a+b")
    handle.seek(0)
    handle.write(b" ")
    handle.flush()
    msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
    return handle


def _unlock(handle) -> None:
    try:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
    finally:
        handle.close()


def _vision(path: Path, question: str) -> str:
    try:
        cfg = json.loads(VISION_CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "这张还没看清"
    if not isinstance(cfg, dict) or not cfg.get("enabled", False):
        return "看图没开，先不当成学习"
    api_key = str(cfg.get("apiKey", "")).strip()
    if not api_key:
        return "这张还没看清"
    suffix = path.suffix.lower().lstrip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp", "gif": "gif"}.get(suffix, "png")
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    payload = {
        "model": str(cfg.get("model", "qwen3-vl-plus")),
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": question.strip() or FIRST_LOOK},
                    {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{encoded}"}},
                ],
            }
        ],
        "max_tokens": 220,
    }
    base = str(cfg.get("baseUrl", "")).rstrip("/")
    request = Request(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    opener = build_opener(ProxyHandler({}))
    with opener.open(request, timeout=45) as response:
        data = json.loads(response.read().decode("utf-8"))
    choices = data.get("choices") or []
    if not choices:
        return "这张还没看清"
    text = str(choices[0].get("message", {}).get("content", "")).strip()
    return text[:180] or "这张还没看清"


def _line(note: dict) -> str:
    return f"图{note['id']}：{note.get('summary') or '这张还没看清'}"


def ensure(raw_path: str) -> dict:
    path = Path(raw_path)
    if not _allowed(path):
        return {"id": 0, "summary": "这张不在可看的目录里", "line": "有一张图，不在可看的目录里"}
    resolved = str(path.resolve())
    handle = _locked()
    try:
        data = _load()
        for note in data["notes"]:
            if note.get("path") == resolved and note.get("summary"):
                return {"id": note["id"], "summary": note["summary"], "line": _line(note)}
    finally:
        _unlock(handle)
    summary = _vision(path, FIRST_LOOK)
    handle = _locked()
    try:
        data = _load()
        for note in data["notes"]:
            if note.get("path") == resolved and note.get("summary"):
                return {"id": note["id"], "summary": note["summary"], "line": _line(note)}
        note = {
            "id": data["next_id"],
            "path": resolved,
            "at": datetime.now().isoformat(timespec="minutes"),
            "summary": summary,
        }
        data["next_id"] += 1
        data["notes"].append(note)
        data["notes"] = data["notes"][-200:]
        _save(data)
        return {"id": note["id"], "summary": summary, "line": _line(note)}
    finally:
        _unlock(handle)


def lookup(raw_path: str) -> dict | None:
    path = Path(raw_path)
    try:
        resolved = str(path.resolve())
    except OSError:
        return None
    for note in _load()["notes"]:
        if note.get("path") == resolved and note.get("summary"):
            return {"id": note["id"], "summary": note["summary"], "line": _line(note)}
    return None


def recent(limit: int = 8) -> list[dict]:
    data = _load()
    rows = []
    for note in data["notes"][-limit:]:
        rows.append({"id": note.get("id"), "at": note.get("at"), "summary": note.get("summary")})
    return rows


def reread(note_id: int, question: str = "") -> str:
    handle = _locked()
    try:
        data = _load()
        note = next((item for item in data["notes"] if item.get("id") == note_id), None)
        if note is None:
            return "没有这张图的记录"
        path = Path(str(note.get("path") or ""))
    finally:
        _unlock(handle)
    if not _allowed(path):
        return "这张图的原件已经不在了"
    ask = question.strip() or "仔细看这一张，说清写了什么、是不是在学习、量够不够。用几句说完。"
    return _vision(path, ask)
# AI END
