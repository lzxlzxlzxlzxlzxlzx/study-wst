"""学习打卡督促器。

每天中午 / 下午 / 晚上各发一条进度提醒到 QQ 群，@ 需要打卡的人。

用法：
    python server/nudge.py --dry-run          # 只打印，不发送
    python server/nudge.py --slot evening     # 立即发一次（手动测试）
    python server/nudge.py --loop             # 常驻，按点触发

配置：data/nudge.json（群 openid、时间点、要 @ 谁）
凭据：优先读环境变量 QQBOT_APPID / QQBOT_SECRET，否则读 dsh profile 的 cordis.patch.yml
数据：走本机 http://127.0.0.1:8787/api/bot/digest（token 在 data/bot-token.txt）
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DATA = PROJECT / "data"
CONFIG_PATH = DATA / "nudge.json"
STATE_PATH = DATA / "nudge-state.json"
TOKEN_PATH = DATA / "bot-token.txt"
LOG_PATH = DATA / "nudge.log"
LOCK_PATH = DATA / "nudge.lock"
PROFILE_PATCH = Path.home() / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"
API_BASE = "http://127.0.0.1:8787"


def log(message: str) -> None:
    """pythonw 下没有 stdout，统一写日志文件（同时也打印给控制台用）。"""
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}"
    try:
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    stream = sys.stdout
    if stream is not None:
        try:
            print(line, flush=True)
        except (UnicodeEncodeError, ValueError, OSError):
            pass


def single_instance() -> bool:
    """防止计划任务和手动启动同时跑两份，导致同一时段重复推送。"""
    handle = LOCK_PATH.open("a+")
    try:
        import msvcrt

        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return False
    except ImportError:
        pass
    globals()["_lock_handle"] = handle
    return True

DEFAULT_CONFIG = {
    "enabled": True,
    "groupOpenId": "",
    "apiBase": API_BASE,
    "slots": {
        "noon": {"time": "12:30", "enabled": True},
        "afternoon": {"time": "17:30", "enabled": True},
        "evening": {"time": "21:30", "enabled": True},
    },
}

SLOT_HEAD = {
    "noon": "🕛 中午打卡提醒",
    "afternoon": "🕔 下午进度检查",
    "evening": "🌙 今天收个尾",
}


# ── 基础工具 ──────────────────────────────────────────────
def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def ensure_config() -> dict:
    if not CONFIG_PATH.exists():
        save_json(CONFIG_PATH, DEFAULT_CONFIG)
        print(f"已生成默认配置：{CONFIG_PATH}", file=sys.stderr)
        return DEFAULT_CONFIG
    config = dict(DEFAULT_CONFIG)
    config.update(load_json(CONFIG_PATH, {}))
    return config


def bot_token() -> str:
    if not TOKEN_PATH.exists():
        raise SystemExit(f"找不到 {TOKEN_PATH}，先启动一次 server/app.py 生成")
    return TOKEN_PATH.read_text(encoding="utf-8").strip()


# ── 打卡数据 ──────────────────────────────────────────────
def fetch_digest(api_base: str) -> dict:
    request = urllib.request.Request(
        f"{api_base}/api/bot/digest",
        headers={"X-Bot-Token": bot_token()},
    )
    # AI START
    # 本机接口不走系统代理，避免代理端口关着时三次督促全部连不上。
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))
    # AI END


# ── QQ 凭据 ───────────────────────────────────────────────
def qq_credentials() -> tuple[str, str]:
    app_id = os.environ.get("QQBOT_APPID", "").strip()
    secret = os.environ.get("QQBOT_SECRET", "").strip()
    if app_id and secret:
        return app_id, secret
    if not PROFILE_PATCH.exists():
        raise SystemExit("没有 QQBOT_APPID/QQBOT_SECRET 环境变量，也找不到 dsh profile 的 cordis.patch.yml")
    text = PROFILE_PATCH.read_text(encoding="utf-8")
    block = text.split("- id: im-qqbot", 1)[-1]
    match_id = re.search(r"^\s*appId:\s*[\"']?([^\"'\s]+)", block, re.MULTILINE)
    match_secret = re.search(r"^\s*appSecret:\s*[\"']?([^\"'\s]+)", block, re.MULTILINE)
    if not match_id or not match_secret:
        raise SystemExit("cordis.patch.yml 里没解析出 appId / appSecret")
    return match_id.group(1), match_secret.group(1)


def access_token(app_id: str, secret: str) -> str:
    payload = json.dumps({"appId": app_id, "clientSecret": secret}).encode("utf-8")
    request = urllib.request.Request(
        "https://bots.qq.com/app/getAppAccessToken",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        data = json.loads(response.read().decode("utf-8"))
    token = data.get("access_token")
    if not token:
        raise SystemExit(f"拿 access_token 失败：{data}")
    return token


# AI START
def study_keyboard() -> dict:
    """点按键只把草稿放进输入框，不直接发出。"""
    def button(label: str, data: str) -> dict:
        return {
            "id": label,
            "render_data": {"label": label, "visited_label": label, "style": 1},
            "action": {
                "type": 2,
                "permission": {"type": 2},
                "data": data,
                "enter": False,
                "unsupport_tips": "请升级 QQ 后再按",
            },
        }
    return {"content": {"rows": [{"buttons": [button("打卡", "打卡 ")]}]}}
# AI END


def send_group(group_openid: str, content: str, token: str) -> dict:
    payload = {"msg_seq": secrets.randbelow(100000) + 1, "msg_type": 2, "markdown": {"content": content}, "keyboard": study_keyboard()}
    request = urllib.request.Request(
        f"https://api.sgroup.qq.com/v2/groups/{group_openid}/messages",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"QQBot {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read().decode("utf-8"))


# ── 文案 ─────────────────────────────────────────────────
# AI START
MASTER_OPENID = "5409CA6A3D9D40D72EABFB51A8EA43A0"


def at(openid: str) -> str:
    return f'<qqbot-at-user id="{openid}" />'


def ensure_master_at(text: str) -> str:
    """「@主人」四个字点不到人。换成主人的 at；文里没有就补在最前。"""
    tag = at(MASTER_OPENID)
    text = re.sub(r"[@＠]\s*主人", tag, text)
    text = re.sub(r"[@＠]\s*lzx", tag, text, flags=re.IGNORECASE)
    if tag not in text:
        text = tag + "\n" + text
    return text
# AI END


def describe_member(item: dict, slot: str) -> str:
    name = item.get("name") or "同学"
    progress = item.get("progress") or {}
    total = progress.get("total", 0)
    done = progress.get("done", 0)
    percent = item.get("percent", 0)
    # 群消息 @ 成员：<qqbot-at-user id="member_openid" />，只在 markdown 消息里生效
    openid = str(item.get("openid", "")).strip()
    lines = [f'{at(openid)} {name}' if openid else f"{name}："]
    current = item.get("current")
    if current:
        span = f"{current['planned_start'] or '—'} → {current['planned_end'] or '—'}"
        if current.get("state") == "overdue":
            lines.append(f"先补：{current['name']}（{span}，已经逾期）")
        else:
            lines.append(f"今天要推：{current['name']}（{span}）")
    following = item.get("next")
    if following and current and current.get("state") == "overdue":
        lines.append(f"补完再进：{following['name']}")
    if item.get("checked_in_today"):
        lines.append("✅ 今天已打卡。别松懈，接着推下一项。")
    elif slot == "noon":
        lines.append("⏰ 今天还没打卡。中午了，先把任务开个头，别拖到晚上。")
    elif slot == "afternoon":
        lines.append("⏰ 今天还没打卡，还剩半天。几点前交？给我一个明确时间。")
    else:
        lines.append("❗ 今天没打卡。现在说清楚：卡在哪、明天怎么补。")
    overdue = item.get("overdue") or []
    if overdue:
        lines.append(
            f"⚠️ 警告：逾期 {len(overdue)} 项，最早的「{overdue[0]['name']}」今天必须补。"
        )
    if total:
        lines.append(f"进度：{done}/{total}（{percent}%）")
    return "\n".join(lines)


# AI START
PERSONA_PATH = PROJECT / "qqbot-tutor" / "cordis.patch.yml"
CREDENTIALS_PATH = Path.home() / ".dsh" / ".credentials.yaml"
SLOT_NAME = {"noon": "中午", "afternoon": "下午", "evening": "晚上"}


def persona_text() -> str:
    text = PERSONA_PATH.read_text(encoding="utf-8")
    start = text.index("prefix: |\n") + len("prefix: |\n")
    end = text.index("\n          - id: time-context")
    lines = []
    for line in text[start:end].splitlines():
        lines.append(line[16:] if line.startswith("                ") else line)
    return "\n".join(lines).strip()


def deepseek_key() -> str:
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    if not CREDENTIALS_PATH.exists():
        raise SystemExit(f"找不到 {CREDENTIALS_PATH}")
    match = re.search(r"DEEPSEEK_API_KEY:\s*(\S+)", CREDENTIALS_PATH.read_text(encoding="utf-8"))
    if not match:
        raise SystemExit("凭据里没有 DEEPSEEK_API_KEY")
    return match.group(1)


# AI START
def today_pages(api_base: str) -> list[dict]:
    """今天的图用第一次记下的那句，不再把原件重看一遍。"""
    from image_notes import recent

    del api_base
    today = datetime.now().date().isoformat()
    return [
        {"id": item.get("id"), "summary": item.get("summary")}
        for item in recent(8)
        if str(item.get("at") or "").startswith(today)
    ]
# AI END


def student_facts(digest: dict) -> list[dict]:
    people = []
    for item in digest.get("members") or []:
        if not item.get("ok") or item.get("role") == "coach":
            continue
        memory = item.get("memory") or {}
        people.append(
            {
                "name": item.get("name"),
                "openid": item.get("openid"),
                "at": at(str(item.get("openid") or "")),
                "checked_in_today": item.get("checked_in_today"),
                "progress": item.get("progress"),
                "percent": item.get("percent"),
                "due_today": item.get("due_today"),
                "overdue": item.get("overdue"),
                "current": item.get("current"),
                "next": item.get("next"),
                "promises": memory.get("promises") or [],
            }
        )
    return people


def clean_reply(text: str) -> str:
    text = re.sub(r"<konatan_planning~>[\s\S]*?</konatan_planning~>", "", text)
    # AI START
    for name in (
        "打屁股的服饰和道具.json",
        "spank2.9_spank-only.json",
        "Spank_V3.5_spank-only.json",
        "spank2.9_1.json",
        "Spank_V3.5.json",
    ):
        text = text.replace(name, "")
    text = re.sub(r"[A-Za-z]:\\[^\s<>\"]+服饰和道具\.json", "", text)
    # AI END
    return text.replace("您", "你").strip()


def write_in_character(slot: str, digest: dict, api_base: str) -> str:
    facts = {
        "today": digest.get("today"),
        "slot": SLOT_NAME.get(slot, slot),
        "students": student_facts(digest),
        "today_pages": today_pages(api_base),
        "master": {"name": "主人", "openid": MASTER_OPENID, "at": at(MASTER_OPENID)},
    }
    if not facts["students"]:
        raise SystemExit("digest 里没有要督促的学生")
    system = (
        persona_text()
        + "\n\n这是每天定时发到群里的一条督促，不是有人刚开口。数字只能用下面这份刚查到的账，不许编。"
        + "称主人，不要称您。点名学生必须原样写上学生的 at，点主人必须原样写上 master.at。禁止写成 @主人、＠主人、@lzx。"
        # AI START
        + "学习上要请求惩罚，三件必须同时成立：有 overdue 且截止日早于 today，today_pages 看得出今天没好好学，也没有正当理由。请求时 master.at 必须出现，把怎么打写详细：哪一件、什么姿势、打成什么样、多少下，并请他批准。不要说已经记上了。今天的图看得出她在做该补的内容，就只催，不请求惩罚。today_pages 为空或看不清，也不请求惩罚。截止日就是今天的，只提醒还没交。罚法参考 data/look 里的 spank2.9_1.json 和 Spank_V3.5.json。没处理过，仅供参考。写的时候只用打屁股的部分。怎么写自己定。"
        # AI END
        # AI START
        + "口吻是建议，不是已经宣判。不要写文件名、路径、json，不要写思考标签。"
        + "一句一行，每句末尾一到三个表情，句和句之间空一行。不要标题、表格、代码块。"
        + "不设字数上限。吐槽写进正文，可以损人、损规定、损已经记下的罚，不单开提问，不卡字数，不用固定开头和结尾。不要写 tucao。master.at 和学生的 at 必须原样留下，这不算禁止的尖括号。"
        + "没有行程汇报。不要向学生要上一天做了什么，也不要因为没交行程去请求惩罚。"
        # AI END
    )
    # AI START
    from cursor_chat import reply

    text = ensure_master_at(
        clean_reply(
            reply(
                "这是每天定时发到群里的督促，不是有人刚开口。时段："
                + SLOT_NAME.get(slot, slot)
                + "。今天已经看过的学习截图："
                + json.dumps(facts.get("today_pages") or [], ensure_ascii=False)
            )
        )
    )
    # AI END
    for person in facts["students"]:
        name = str(person.get("name") or "")
        tag = str(person.get("at") or "")
        if name:
            text = text.replace("{{" + name + "}}", name)
        if tag and tag not in text:
            text = tag + "\n" + text
    if not text.strip():
        raise SystemExit("人设没有写出督促")
    return text.strip()
# AI END


def compose(slot: str, digest: dict) -> str:
    members = [item for item in digest.get("members", []) if item.get("ok") and item.get("role") != "coach"]
    head = SLOT_HEAD.get(slot, "⏰ 打卡提醒")
    today = digest.get("today", date.today().isoformat())
    if not members:
        return f"{head}\n{today}：还没有绑定打卡的人，先去 data/members.json 里登记 openid。"
    blocks = [describe_member(item, slot) for item in members]
    tail = {
        "noon": "打卡方式：App 里拍照上传，或者在这里发图。",
        "afternoon": "照片发群里，我替你记。别拿「在做」当进度。",
        "evening": "没做完就报卡点，明天我接着盯着。",
    }.get(slot, "")
    body = "\n\n".join(blocks)
    return f"{head}\n{today}\n\n{body}\n\n{tail}".strip()


# ── 触发 ─────────────────────────────────────────────────
def fire(slot: str, dry_run: bool = False) -> int:
    config = ensure_config()
    if not config.get("enabled", True):
        print("督促已关闭（nudge.json enabled=false）")
        return 0
    digest = fetch_digest(config.get("apiBase") or API_BASE)
    message = write_in_character(slot, digest, config.get("apiBase") or API_BASE)
    if dry_run:
        log(f"─── {slot} 预览 ───")
        log(message)
        return 0
    group = str(config.get("groupOpenId", "")).strip()
    if not group:
        raise SystemExit("nudge.json 里还没有 groupOpenId（进群发一句话后从 ~/.dsh-qqbot/model-prefs.json 拿）")
    app_id, secret = qq_credentials()
    token = access_token(app_id, secret)
    try:
        result = send_group(group, message, token)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")
        # markdown 里的 @ 不被接受时，退回纯文本（用名字称呼），不丢消息
        if "<qqbot-at-user" in message:
            plain = re.sub(r"<qqbot-at-user id=\"[^\"]*\" ?/?> ?", "", message)
            result = send_group(group, plain, token)
        else:
            hint = ""
            if "40034105" in detail:
                hint = "→ 群主需要在手机 QQ 里：群设置 → 群机器人 → 点这个机器人 → 打开「机器人主动在群聊内发言」"
            elif "40034101" in detail or "40054003" in detail:
                hint = "→ 机器人已经不在这个群里了，重新拉一次，并确认 nudge.json 的 groupOpenId"
            elif "40034100" in detail:
                hint = "→ 主动消息超出频控，等一会儿再发"
            raise SystemExit(f"发送失败 {error.code}：{detail}\n{hint}")
    log(f"{slot} 已发送 → {result.get('id', result)}")
    return 0


def loop() -> int:
    if not single_instance():
        log("已经有一个督促进程在跑，本次退出（避免重复推送）")
        return 0
    state = load_json(STATE_PATH, {})
    fired = dict(state.get("fired", {}))
    log(f"督促常驻启动 pid={os.getpid()} 配置={CONFIG_PATH}")
    while True:
        config = ensure_config()
        now = datetime.now()
        today = now.date().isoformat()
        if config.get("enabled", True):
            for slot, rule in (config.get("slots") or {}).items():
                if not rule.get("enabled", True) or fired.get(slot) == today:
                    continue
                raw = str(rule.get("time", "00:00"))
                try:
                    hour, minute = (int(piece) for piece in raw.split(":"))
                except ValueError:
                    continue
                slot_at = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                if now < slot_at:
                    continue
                # 电脑睡眠/关机错过的时段：超过 90 分钟就不再补发，避免半夜弹一堆
                if (now - slot_at).total_seconds() > 90 * 60:
                    fired[slot] = today
                    save_json(STATE_PATH, {"fired": fired})
                    log(f"{slot} 已错过 {raw}（超 90 分钟），跳过")
                    continue
                try:
                    fire(slot)
                    fired[slot] = today
                    save_json(STATE_PATH, {"fired": fired})
                except (Exception, SystemExit) as error:
                    log(f"{slot} 失败（20 秒后重试）：{error}")
        time.sleep(20)


def main() -> int:
    parser = argparse.ArgumentParser(description="学习打卡 QQ 督促器")
    parser.add_argument("--slot", choices=["noon", "afternoon", "evening"], help="立刻发某一个时段")
    parser.add_argument("--dry-run", action="store_true", help="只打印不发送")
    parser.add_argument("--loop", action="store_true", help="常驻按点触发")
    args = parser.parse_args()
    if args.loop:
        return loop()
    if args.slot:
        return fire(args.slot, dry_run=args.dry_run)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
