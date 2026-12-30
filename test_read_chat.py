"""Tries read_chat.py on a made-up chat. Run: python test_read_chat.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEY = "sk-" + "a1b2c3d4" * 5


def row(kind, content, minute, **more):
    return {"type": kind, "uuid": f"u{minute}", "timestamp": f"2026-01-05T10:{minute:02d}:00.000Z", "message": {"content": content}, **more}


CHAT = [
    row("user", "please fix the login <system-reminder>not typed by me</system-reminder>", 1),
    row("assistant", [{"type": "text", "text": "On it."}, {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "cat .env", "description": "Look"}}], 2),
    row("user", [{"type": "tool_result", "tool_use_id": "t1", "content": f"API_KEY={KEY}"}], 3),
    {"type": "attachment", "uuid": "u4", "timestamp": "2026-01-05T10:04:00.000Z", "attachment": {"type": "queued_command", "prompt": "wait, stop that"}},
    row("assistant", [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "pytest"}}], 5),
    row("user", [{"type": "tool_result", "tool_use_id": "t2", "is_error": True, "content": "1 failed"}], 6),
    row("assistant", [{"type": "tool_use", "id": "t3", "name": "Bash", "input": {"command": "echo hi > out.txt"}}], 7),
    row("user", [{"type": "tool_result", "tool_use_id": "t3", "content": "Traceback (most recent call last)"}], 8),
    row("assistant", "All tests pass.", 9),
]


def run(project, home, *words):
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(home), "CLAUDE_CODE_SESSION_ID": "another"}
    done = subprocess.run([sys.executable, str(HERE / "read_chat.py"), *words], cwd=project, env=env, capture_output=True, encoding="utf-8")
    return done.stdout + done.stderr


def main():
    with tempfile.TemporaryDirectory() as folder:
        sys.path.insert(0, str(HERE))
        import re
        home, project = Path(folder).resolve() / "home", Path(folder).resolve() / "my project"
        saved = home / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))
        saved.mkdir(parents=True)
        project.mkdir()
        (saved / "abc123.jsonl").write_text("\n".join(map(json.dumps, CHAT)) + "\nnot json\n", encoding="utf-8")
        chats, read, full = run(project, home, "chats"), run(project, home, "read", "last"), run(project, home, "show", "abc", "3")
        checks = {
            "the chat is listed": "abc123" in chats and "please fix the login" in chats,
            "what the program added is left out": "not typed by me" not in read,
            "keys are hidden": KEY not in read + full and "<hidden>" in full,
            "typed while it worked": "(typed while it was working) wait, stop that" in read,
            "a failure is counted": "failed: 1 (numbers 5)" in read,
            "a hidden failure is named": "speaks of one: 1 (numbers 6)" in read,
            "a written file is noticed": "written, moved or deleted files: 1" in read,
            "words are found": "All tests pass" in run(project, home, "find", "tests pass"),
            "an unknown chat is said so": "There is no chat" in run(project, home, "read", "nosuch"),
        }
    for what, right in checks.items():
        print("right" if right else "WRONG", what)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
