"""read_chat.py: makes a saved Claude Code chat short enough to read. It only reads, and changes nothing.

    read_chat.py chats [--all]              the newest chats of this folder (--all: of every folder)
    read_chat.py read CHAT [--page 2]       one chat: everything said, and one numbered line for each thing done
                           [--since 2026-12-29T20:00] [--until 2026-12-29T22:30]   only that part of it
    read_chat.py show CHAT 214 215          those numbers in full (--result: only what came back)
    read_chat.py find "some words" [--all]  which chats these words were said in
    read_chat.py find "some words" --in CHAT   where in one chat, also in commands and what came back

CHAT is the start of its id, or "last": the newest one that is not the chat you are in.
"""
import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

CHATS = Path(os.environ.get("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
THIS_CHAT = os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CLAUDE_SESSION_ID") or ""
PAGE = 25_000               # letters on one page: more is cut off by the tool that shows it
SAID = re.compile(rb'"type"\s*:\s*"(?:user|assistant)"')
PLANS = ("update_plan", "TodoWrite", "TaskCreate", "TaskUpdate")      # its own to-do list: shown nowhere, it says nothing
KEYS = re.compile(r"\b(sk-[\w-]{12,}|sk_[\w-]{12,}|AIza[\w-]{20,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|xox[abprs]-[\w-]{10,}|AKIA\w{12,}"
                  r"|eyJ[\w-]{15,}\.[\w-]{10,}[\w.-]*)|((?:api[_-]?key|token|secret|password)[\"']?\s*[=:]\s*[\"']?)[^\s\"',]{8,}", re.I)


WRITES = re.compile(r"(?<![0-9&])>>?\s*[\"']?[\w./~$-]|\bsed\s+(-\w+\s+)*-i|\btee\b|\.write(_text|_bytes|FileSync)?\(|\b(mv|cp|rm|Set-Content|Out-File|Remove-Item)\s")
WENT_WRONG = re.compile(r"\bTraceback \(most recent|\b(?:Syntax|Type|Name|Key|Value|Reference|Import|Module\w*)Error\b|^\s*(?:FAIL|FAILED|STOPPED|WRONG)\b|\bfatal: |command not found", re.M)
FRAME = re.compile(r"^.*?The report follows:\s*", re.S)                 # what the program puts in front of a helper's report
SCREEN = re.compile(r"<(system-reminder|artifact-view-context)\b.*?</\1>", re.S)     # added by the program, not typed


def clean(text):
    """Keys and passwords never leave this program."""
    return KEYS.sub(lambda m: (m[2] or "") + "<hidden>", text)


def short(text, most):
    text = " ".join(clean(str(text)).split())
    return text if len(text) <= most else text[:most] + f" ... (+{len(text) - most:,})"


def when(stamp):
    """The chat keeps London time; people think in their own."""
    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone()


# ------------------------------------------------------------------ finding chats
def folder_of(path):
    return CHATS / re.sub(r"[^A-Za-z0-9]", "-", str(path))


def chat_files(everywhere):
    """Newest first. A chat may have been started in a folder above this one."""
    if everywhere:
        folders = [f for f in CHATS.iterdir() if f.is_dir()]
    else:
        here = Path.cwd()
        folders = next(([folder_of(p)] for p in (here, *here.parents) if folder_of(p).is_dir()), [])
    return sorted((file for folder in folders for file in folder.glob("*.jsonl")), key=lambda f: -f.stat().st_mtime)


def find_chat(name):
    if name == "last":
        files = [f for f in chat_files(False) if f.stem != THIS_CHAT]
    else:
        files = [f for f in chat_files(True) if f.stem.startswith(name)]
    if not files:
        sys.exit(f'There is no chat "{name}". See: read_chat.py chats')
    if name != "last" and len(files) > 1:
        sys.exit(f'"{name}" fits {len(files)} chats: ' + ", ".join(f.stem for f in files))
    return files[0]


def file_of(chat):
    return Path(chat) if chat.endswith(".jsonl") else find_chat(chat)


# ------------------------------------------------------------------ reading one chat
def rows(file):
    """The messages of a chat. A file can be over a gigabyte, so lines of other kinds are thrown out before they are parsed."""
    with open(file, "rb") as lines:
        for line in lines:
            typed_meanwhile = b'"queued_command"' in line and b'"attachment"' in line
            if not typed_meanwhile and (b'"message"' not in line or not SAID.search(line)):
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            note = row.get("attachment")
            if row.get("type") == "attachment" and isinstance(note, dict) and note.get("type") == "queued_command":
                said = text_of(note.get("prompt"))          # typed while the AI was still working: it is kept in another place
                yield {**row, "type": "user", "message": {"content": said}, "meanwhile": True}
                continue
            if row.get("type") in ("user", "assistant") and isinstance(row.get("message"), dict):
                yield row


def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    for block in content or []:
        if block.get("type") == "text":
            parts.append(block["text"])
        elif block.get("type") == "tool_result":
            parts.append(text_of(block.get("content")))
        elif block.get("type") == "image":
            parts.append("(a picture)")
    return "\n".join(parts)


def what_was_done(name, given):
    """A tool call in a few words: what it says it does, then what it really ran."""
    main = next((given[k] for k in ("command", "file_path", "pattern", "url", "query", "prompt", "skill", "script") if given.get(k)), None)
    main = json.dumps(given, ensure_ascii=False) if main is None else main
    said = given.get("description")
    return f"{name}: " + (f"[{short(said, 90)}] " if said else "") + short(main, 170)


def items_of(file, since=None, until=None):
    """The chat as a numbered list. The numbers stay the same, whatever part of it is read."""
    items, waiting, seen = [], {}, set()

    def add(kind, stamp, line, full):
        items.append({"n": len(items) + 1, "kind": kind, "at": stamp, "line": line, "full": full})
        return items[-1]

    for row in rows(file):
        if row.get("uuid") in seen:                         # a chat that was opened again can hold a message twice
            continue
        seen.add(row.get("uuid"))
        stamp, content = row.get("timestamp", ""), row["message"].get("content")
        blocks = [{"type": "text", "text": content}] if isinstance(content, str) else content or []
        for block in blocks:
            kind = block.get("type")
            if kind == "tool_result":
                call = waiting.pop(block.get("tool_use_id"), None)
                if call:
                    result = text_of(block.get("content"))
                    bad = bool(block.get("is_error"))
                    call["bad"], call["result"] = bad, result
                    call["line"] += ("\n      -> FAILED: " + short(result, 420)) if bad else ("\n      -> " + short(result, 130))
                    call["full"] += "\n--- came back" + (" as an error" if bad else "") + ":\n" + result
            elif kind == "tool_use" and not block["name"].endswith(PLANS):
                given = block.get("input") or {}
                call = add("did", stamp, what_was_done(block["name"], given),
                           block["name"] + "\n" + "\n".join(f"{k}: {v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)}" for k, v in given.items()))
                call["tool"], call["given"] = block["name"], given
                waiting[block.get("id")] = call
            elif kind == "text" and block["text"].strip():
                text = block["text"]
                if row["type"] == "assistant":
                    add("AI", stamp, clean(text), text)
                    continue
                who = kind_of_message(row, text)
                if row.get("meanwhile") and who != "PERSON":
                    continue                                # a helper's report that waited: it stands in the chat as well
                line = clean(text) if who == "PERSON" else short(FRAME.sub("", text), 1_200) if who == "helper or notice" else short(text, 160)
                if who == "PERSON":
                    command = re.search(r"<command-name>(.*?)</command-name>", text)
                    given = re.search(r"<command-args>(.*?)</command-args>", text, re.S)
                    line = f"(typed) {command[1]} {given[1] if given else ''}" if command else SCREEN.sub("", line).strip()
                if line:
                    add(who, stamp, ("(typed while it was working) " if row.get("meanwhile") and who == "PERSON" else "") + line, text)
    return [i for i in items if (since or "") <= when(i["at"]).strftime("%Y-%m-%dT%H:%M") <= (until or "9999")]


def kind_of_message(row, text):
    """Not everything in the person's place was typed by them."""
    origin = (row.get("origin") or {}).get("kind")
    if row.get("isSidechain"):
        return "the chat that sent this helper"
    if row.get("isCompactSummary"):
        return "summary of the chat so far"
    if row.get("invokedSkill") or text.startswith("Base directory for this skill"):
        return "page opened"
    if origin and origin != "human" or text.startswith(("<task-notification", "Another Claude session", "[SYSTEM NOTIFICATION")):
        return "helper or notice"
    if row.get("isMeta") or text.startswith(("<local-command", "Caveat:")):
        return "note from the program"
    if text.startswith("[Request interrupted"):
        return "PERSON STOPPED IT"
    if row.get("entrypoint") == "sdk-cli":
        return "a program that started this chat"
    return "PERSON"


# ------------------------------------------------------------------ the commands
def show_chats(everywhere):
    for file in chat_files(everywhere)[:15]:
        first, title = "", ""
        with open(file, "rb") as lines:
            for number, line in enumerate(lines):
                if number > 400 or (first and title):
                    break
                if b'"customTitle"' in line:
                    title = json.loads(line).get("customTitle", "")
                elif not first and b'"message"' in line and SAID.search(line):
                    row = json.loads(line)
                    text = text_of(row["message"].get("content")) if row.get("type") == "user" else ""
                    first = text if text and kind_of_message(row, text) in ("PERSON", "a program that started this chat") and not text.startswith("<command-") else ""
        here = "   <- THIS CHAT" if file.stem == THIS_CHAT else ""
        size = file.stat().st_size / 1e6
        print(f"{file.stem[:8]}  {datetime.fromtimestamp(file.stat().st_mtime):%Y-%m-%d %H:%M}  {size:7.1f} MB  {title or '-'}: {short(first, 80)}"
              + (f"   [{file.parent.name}]" if everywhere else "") + here)


def some(numbers):
    return "numbers " + ", ".join(map(str, numbers[:40])) + (" ..." if len(numbers) > 40 else "")


def facts(file, items):
    """What can simply be counted. It says where to look, not what is wrong."""
    done = [i for i in items if i["kind"] == "did"]
    same = Counter(json.dumps({k: v for k, v in i["given"].items() if k != "description"}, sort_keys=True) for i in done)
    where = {json.dumps({k: v for k, v in i["given"].items() if k != "description"}, sort_keys=True): i["n"] for i in reversed(done)}
    changed = Counter(str(i["given"].get("file_path")) for i in done if i["tool"] in ("Write", "Edit", "NotebookEdit"))
    failed = [i["n"] for i in done if i.get("bad")]
    unnamed = [i["n"] for i in done if not i.get("bad") and WENT_WRONG.search(i.get("result", ""))]
    out = [f"CHAT {file.stem}, {when(items[0]['at']):%Y-%m-%d %H:%M} to {when(items[-1]['at']):%Y-%m-%d %H:%M}, {len(items)} items",
           "messages: " + ", ".join(f"{n} {k}" for k, n in Counter(i["kind"] for i in items).most_common()),
           "tools: " + ", ".join(f"{n} {t}" for t, n in Counter(i["tool"] for i in done).most_common(14)),
           f"failed: {len(failed)}" + (f" ({some(failed)})" if failed else "")]
    if unnamed:
        out.append(f"not called a failure, but what came back speaks of one: {len(unnamed)} ({some(unnamed)})")
    repeats = [f"{n} times, first at {where[k]}: {short(k, 110)}" for k, n in same.most_common(6) if n > 2]
    if repeats:
        out.append("exactly the same thing done again:\n  " + "\n  ".join(repeats))
    if changed:
        out.append("files written by hand: " + ", ".join(f"{Path(f).name} x{n}" for f, n in changed.most_common(15)))
    by_command = [i["n"] for i in done if i["tool"] in ("Bash", "PowerShell") and WRITES.search(str(i["given"].get("command", "")))]
    if by_command:
        out.append(f"commands that may have written, moved or deleted files: {len(by_command)}" + (f" ({some(by_command)})" if len(by_command) <= 40 else ", spread over the whole chat"))
    if any(i["kind"] == "a program that started this chat" for i in items):
        out.append("NOT TYPED BY A PERSON: a program or another chat started this one. Look there for what was done with its answer")
    first, last = (when(items[k]["at"]).timestamp() for k in (0, -1))
    helpers = [h for h in (file.parent / file.stem / "subagents").rglob("agent-*.jsonl") if first <= h.stat().st_mtime <= last + 60]
    helpers.sort(key=lambda h: h.stat().st_mtime)
    if helpers:
        out.append(f"{len(helpers)} helpers have a chat of their own: read_chat.py read " + str(helpers[0].parent / "agent-ID.jsonl"))
        out += [f"  {h.stem}: {helper_name(h)}" for h in helpers[-12:]]
    return "\n".join(out)


def helper_name(file):
    about = file.with_suffix("").with_suffix(".meta.json") if file.suffix == ".jsonl" else file
    try:
        about = json.loads(about.read_text(encoding="utf-8"))
        return f"{about.get('agentType', '?')}, {about.get('description', '')}"
    except (OSError, ValueError):
        return "?"


def read(file, page, since, until):
    items = items_of(file, since, until)
    if not items:
        sys.exit("Nothing was said in that part of the chat.")
    pages, day = [[]], ""
    for item in items:
        at = when(item["at"])
        line = f"{item['n']:>5} {at:%H:%M} {item['kind']}: {item['line']}"
        if at.strftime("%Y-%m-%d") != day:
            day = at.strftime("%Y-%m-%d")
            line = f"--- {day}\n" + line
        if sum(map(len, pages[-1])) + len(line) > PAGE and pages[-1]:
            pages.append([])
        pages[-1].append(line)
    if page == 1:
        print(facts(file, items) + "\n")
    if not 1 <= page <= len(pages):
        sys.exit(f"There are {len(pages)} pages.")
    print("\n".join(pages[page - 1]))
    print(f"\npage {page} of {len(pages)}" + (f". Go on with --page {page + 1}" if page < len(pages) else ". That was all of it"))


def show(file, numbers, only_result):
    items, most = {i["n"]: i for i in items_of(file)}, PAGE // len(numbers)
    for n in numbers:
        if n in items:
            full = clean(items[n].get("result", items[n]["full"]) if only_result else items[n]["full"])
            print(f"===== {n} {items[n]['kind']} {when(items[n]['at']):%Y-%m-%d %H:%M}\n{full[:most]}"
                  + (f"\n(cut here, {len(full) - most:,} letters are missing: ask for fewer numbers at once)" if len(full) > most else ""))
        else:
            print(f"===== {n}: there is no such number")


def find(words, everywhere, inside=None):
    """In all chats only what the person and the AI said; in one chat everything."""
    if inside:
        for i in items_of(inside):
            if words.lower() in i["full"].lower():
                at = i["full"].lower().index(words.lower())
                print(f"{i['n']:>6} {when(i['at']):%m-%d %H:%M} {i['kind']}: ... {short(i['full'][max(0, at - 90):at + 130], 240)}")
        return
    for file in chat_files(everywhere):
        hits = [i for i in items_of(file) if i["kind"] in ("PERSON", "AI") and words.lower() in i["full"].lower()]
        if hits:
            here = "  <- THIS CHAT" if file.stem == THIS_CHAT else ""
            print(f"{file.stem[:8]}  {when(hits[0]['at']):%Y-%m-%d}  {len(hits)} times{here}")
            for i in hits[:4]:
                at = i["full"].lower().index(words.lower())
                print(f"   {i['n']} {i['kind']}: ... {short(i['full'][max(0, at - 90):at + 130], 240)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("do", choices=["chats", "read", "show", "find"])
    ask.add_argument("what", nargs="*")
    ask.add_argument("--page", type=int, default=1)
    ask.add_argument("--since", help="your own time, like 2026-12-29T20:00")
    ask.add_argument("--until", help="your own time as well")
    ask.add_argument("--in", dest="inside", help="for find: only in this chat")
    ask.add_argument("--result", action="store_true", help="for show: only what came back")
    ask.add_argument("--all", action="store_true")
    o = ask.parse_args()
    if o.do == "chats":
        return show_chats(o.all)
    if not o.what:
        ask.error("which chat, or which words?")
    if o.do == "find":
        return find(" ".join(o.what), o.all, file_of(o.inside) if o.inside else None)
    file = file_of(o.what[0])
    if o.do == "read":
        read(file, o.page, o.since, o.until)
    else:
        numbers = [int(n) for n in o.what[1:]]
        show(file, numbers, o.result) if numbers else ask.error("which numbers?")


if __name__ == "__main__":
    main()
