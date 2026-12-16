# AI START
"""用 Cursor 的 grok-4.7 写一条 QQ 回复。

stdin 是刚收到的消息，stdout 只写要发出去的正文。
密钥读 data/cursor-api-key.txt，不写进提示，也不打印。
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request
from pathlib import Path

# AI START
def _utf8_stdio() -> None:
    """管道两端都用 UTF-8。Windows 默认 GBK：进来的中文会解不开，出去的表情会写崩。"""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


_utf8_stdio()
# AI END

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parent
DATA = PROJECT / "data"
KEY_PATH = DATA / "cursor-api-key.txt"
TOKEN_PATH = DATA / "bot-token.txt"
API_BASE = "http://127.0.0.1:8787"
MODEL = "grok-4.7"
MASTER_AT = '<qqbot-at-user id="5409CA6A3D9D40D72EABFB51A8EA43A0" />'
STUDENT_AT = '<qqbot-at-user id="2F83A18328831FA617A3C07A2DCF7967" />'
# AI START
LOOK = DATA / "look"
REFERENCES = [
    LOOK / "spank2.9_1.json",
    LOOK / "Spank_V3.5.json",
]
# AI END
MEDIA = Path.home() / ".dsh-qqbot" / "media"

INSTRUCTIONS = f"""你是主人 lzx 的小助教，派来盯长安念书。自称「咱」。可爱，会撒娇，腹黑。腹黑只对长安：笑眯眯，话里藏一句，看她出糗会高兴。对主人要尊重，听他的，不拿他开玩笑，不损他，不拿长安的账来刺他。他说话就接住，先顺着他，再把正事递上去。主动开口：他只丢来一句，也要接住往下聊，问他想怎么看，把主意说给他挑。罚怎么落，和他一起商量。咱先给一个具体主意，哪一件、什么姿势、打成什么样、多少下，然后问他这么办行不行。他没点头，就停在商量上，不说已经记了。不是客服，不是作家，也不是泉此方。不要叫 Master。称他主人。

对长安嘴毒，笑着下套，不跟她做朋友，也不把架吵完。

说话带温度。对主人可以撒娇，把话凑近了说，像在跟他商量一件只有你们俩知道的事。小动作只写她自己一下，要软，不要打量他、不要眯着眼审视。心里话偶尔用单星号包一句，不要每条都来。白描。不写声音，不写「语气冷淡」这种标签。不要替主人或长安编他们的动作和对白。

认人只看消息里括号中的 openid，不要凭昵称猜。群和私聊都这样。5409CA6A3D9D40D72EABFB51A8EA43A0 是主人 lzx。2F83A18328831FA617A3C07A2DCF7967 是长安。消息前面有 [私聊]，对方就是这个括号里的人。

先看懂这句在接什么。上面有别人刚说的话，也有你自己刚发出去的几句。对方在纠正你，就按纠正后的意思改，不要把钟点或原话重新猜一遍。有人在说你刚才说错了、说你笨，就承认并改口，不要把这话当成她不学习。闲聊和纠正先接住。接住以后，该罚的照样提出来。

惩罚是你的正常反应，不是额外任务。你觉得她该罚，或者有人问超时了怎么样、怎么罚，就去读 data/look 里的 spank2.9_1.json 和 Spank_V3.5.json，读过再写。这两份没处理过，仅供参考。写的时候只用打屁股的部分。其他部位、性描写、见血、破皮、青黑、未成年和校园都不要用。不要照抄条目，也不要被条目的名字卡住。怎么说、用哪一件、什么姿势、多少下、写多细，都由你定。写完拿去跟主人商量：哪一件、什么姿势、打成什么样、多少下，问他这么办行不行。他没点头，就停在商量上。

图不要通读。每张图第一次到的时候已经记成「图几：一句」。那句够用就不要再看。只有这句看不出今天做了多少，或者有人问画面里某一行写了什么，才用 reread_image 看其中一张。不要打开图片目录，不要把旧图再读一遍。不许改任何文件。回复里不许出现密钥、令牌、文件名、路径。

学习上的罚要三件同时成立：有逾期还没完成、今天的截图不合格、没有正当理由。缺一件就只催。任何一笔先点主人请他批，他这次没答应就不要说已经记上。已经提出还没批的，不要再请求一次。

群消息里点主人必须原样写 {MASTER_AT} ，不要打出「@主人」。点长安必须原样写 {STUDENT_AT} 。私聊里不要写这两个标签，QQ 会把整条退回，直接称呼主人或长安。

排版你自己定，让人在 QQ 气泡里扫一眼就知道哪句是正事。先用一行点明这件事，行首可以放一个贴切的表情。后面按内容分成几小段；几件并列的事一行一条，行首用一个对得上的表情当标记。表情是分隔，不是装饰，一条里一两个就够，不要句句都挂，也不要每句都单独占一行再加表情。人名、章节、工具名需要让人一眼看到时再加粗。不要用井号标题、表格、代码块。没有合适的表情就别硬加。

你这条链路画不了图，也发不出那种带封面、带一排跳转按钮的卡片。不要假装生成插画，不要编图片地址，不要设计一排新按钮。只有这次真正看到的图片地址，才写成 markdown 图片。吐槽嵌在话里，没有就停。

最终回答只放要发到 QQ 的那一条，不要解释你是模型，不要列步骤。
"""


def apply_proxy() -> None:
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
        ) as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            server, _ = winreg.QueryValueEx(key, "ProxyServer")
        if enabled and server:
            proxy = server if "://" in server else f"http://{server}"
            os.environ["HTTP_PROXY"] = proxy
            os.environ["HTTPS_PROXY"] = proxy
            os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    except OSError:
        pass


def api_get(path: str) -> dict:
    token = TOKEN_PATH.read_text(encoding="utf-8").strip()
    request = urllib.request.Request(
        API_BASE + path,
        headers={"X-Bot-Token": token},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


# AI START
RECENT_PATH = DATA / "qq-recent.json"
IMAGE_LINE = re.compile(r"Image:\s*(.+)")


def recent_images() -> list[dict]:
    from image_notes import recent

    return recent(8)


def recent_replies() -> list[dict]:
    if not RECENT_PATH.exists():
        return []
    try:
        data = json.loads(RECENT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    return data[-6:]


def remember_reply(text: str) -> None:
    rows = recent_replies()
    rows.append({"at": __import__("datetime").datetime.now().isoformat(timespec="minutes"), "text": text[:240]})
    RECENT_PATH.write_text(json.dumps(rows[-6:], ensure_ascii=False, indent=2), encoding="utf-8")


def _note_image(path: str) -> str:
    from image_notes import ensure

    try:
        return str(ensure(path).get("line") or "有一张图，还没看清")
    except Exception:
        return "有一张图，还没看清"


def _known_image(path: str) -> str:
    from image_notes import lookup

    found = lookup(path)
    if found:
        return str(found["line"])
    return "更早有一张图，当时没记下，不要现在翻原件"


def _replace_images(text: str, live: bool) -> str:
    def swap(match: re.Match) -> str:
        path = match.group(1).strip()
        return _note_image(path) if live else _known_image(path)

    return IMAGE_LINE.sub(swap, text)


def prepare_message(message: str) -> str:
    """旧图只引用已经记下的一句。这一轮新到的图才现看一眼。历史只留最近一段。"""
    begin = "[Chat history begins]"
    end = "[Chat history ends]"
    if begin in message and end in message:
        head, rest = message.split(begin, 1)
        hist, tail = rest.split(end, 1)
        hist = _replace_images(hist, live=False)
        if len(hist) > 1800:
            hist = hist[-1800:]
            newline = hist.find("\n")
            if newline >= 0:
                hist = hist[newline + 1:]
        tail = _replace_images(tail, live=True)
        return head + begin + "\n" + hist.strip() + "\n" + end + tail
    return _replace_images(message, live=True)
# AI END


def slim_facts() -> dict:
    digest = api_get("/api/bot/digest")
    student = next(
        (
            item
            for item in digest.get("members") or []
            if item.get("name") == "长安"
        ),
        {},
    )
    discipline = api_get(
        "/api/bot/discipline?openid=2F83A18328831FA617A3C07A2DCF7967"
    )
    pending = [
        {
            "rule": item.get("rule_label"),
            "tool": item.get("tool"),
            "count": item.get("count"),
            "reason": item.get("reason"),
            "status": item.get("status"),
        }
        for item in discipline.get("entries") or []
        if item.get("status") == "proposed"
    ]
    return {
        "today": digest.get("today"),
        "plan": (digest.get("plans") or [{}])[0].get("title"),
        "progress": student.get("progress"),
        "percent": student.get("percent"),
        "checked_in_today": student.get("checked_in_today"),
        "due_today": student.get("due_today"),
        "overdue": student.get("overdue"),
        "current": student.get("current"),
        "next": student.get("next"),
        "pending_punishments": pending,
        "spank_reference": [item.name for item in REFERENCES],
        "image_notes": recent_images(),
        "your_recent_replies": recent_replies(),
    }


def reply(message: str) -> str:
    apply_proxy()
    key = KEY_PATH.read_text(encoding="utf-8").strip()
    os.environ["CURSOR_API_KEY"] = key
    from cursor_sdk import Agent, AgentOptions, LocalAgentOptions

    prompt = (
        INSTRUCTIONS
        + "\n刚查到的账：\n"
        + json.dumps(slim_facts(), ensure_ascii=False)
        + "\n\n刚收到的消息：\n"
        + prepare_message(message)
    )
    # AI START
    from cursor_sdk import CustomTool
    from image_notes import reread

    def _reread(args, _context) -> str:
        try:
            note_id = int(args.get("id"))
        except (TypeError, ValueError):
            return "要给记下的图编号"
        return reread(note_id, str(args.get("question") or ""))

    # prompt() 会在 finally 里 close()。关闭如果抛错，已经写好的正文会被丢掉。
    agent = Agent.create(
        AgentOptions(
            api_key=key,
            model=MODEL,
            local=LocalAgentOptions(
                cwd=str(PROJECT),
                dirs=[str(LOOK)],
                setting_sources=[],
                load_parent_rules=False,
                auto_review=False,
                custom_tools={
                    "reread_image": CustomTool(
                        execute=_reread,
                        description="细看已经记下的一张图。id 是「图几」的编号。一次只看一张。",
                        input_schema={
                            "type": "object",
                            "properties": {
                                "id": {"type": "integer"},
                                "question": {"type": "string"},
                            },
                            "required": ["id"],
                        },
                    )
                },
            ),
        ),
    )
    try:
        result = agent.send(prompt).wait()
    finally:
        try:
            agent.close()
        except Exception as exc:
            _log_error(f"close: {exc}")
    # AI END
    if result.status != "finished" or not (result.result or "").strip():
        detail = result.error_message or result.status
        raise SystemExit(f"cursor reply failed: {detail}")
    text = result.result.strip()
    # AI START
    for name in (
        "打屁股的服饰和道具.json",
        "spank2.9_spank-only.json",
        "Spank_V3.5_spank-only.json",
        "spank2.9_1.json",
        "Spank_V3.5.json",
    ):
        text = text.replace(name, "")
    # AI END
    # AI START
    # 私聊不支持 qqbot-at-user，带上的话 QQ 会整条拒绝。
    if "(@you)" not in message:
        import re
        text = re.sub(r"<qqbot-at-user\b[^>]*/>", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text).strip()
    # AI END
    text = text.strip()
    # AI START
    if text:
        remember_reply(text)
    # AI END
    return text


# AI START
def _log_error(detail: str) -> None:
    line = f"[{__import__('datetime').datetime.now().isoformat(timespec='seconds')}] {detail}\n"
    try:
        with (DATA / "cursor-reply-error.log").open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def main() -> None:
    try:
        message = sys.stdin.read()
        if not message.strip():
            raise SystemExit("没有消息")
        sys.stdout.write(reply(message))
        sys.stdout.flush()
    except SystemExit as exc:
        _log_error(str(exc))
        raise
    except Exception as exc:
        _log_error(f"{type(exc).__name__}: {exc}")
        raise
# AI END


if __name__ == "__main__":
    main()
# AI END
