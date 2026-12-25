#!/usr/bin/env python3
"""Bu bilgisayardaki Claude Code ve Codex kayıtlarından sayıları toplar.

Yalnızca okur, ağa bağlanmaz ve yalnızca standart kütüphaneyi kullanır.
Kullanım: python3 scripts/topla.py [--bas 2026-01-01] [--son 2026-12-31]

cikti/veri.json      yalnızca sohbet numarası, zaman ve sayılar
cikti/sohbetler.tsv  konulara ayırmak için sohbet başlıkları (paylaşma)
"""
import argparse
import csv
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "cikti"
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
CODEX = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
# Kişinin yazmadığı, araçların eklediği mesajlar
AUTOMATIC = re.compile(r"\s*(<(bash-|command-|local-command|task-notification|environment_context|user_instructions|turn_aborted|teammate-message)"
                       r"|\[Request interrupted|# AGENTS\.md instructions|Caveat: The messages below)")
SECRET = re.compile(r"(sk-|ghp_|gho_|github_pat_|xox[a-z]-|AKIA|AIza|eyJ)[\w\-.]{8,}|(?i:(password|passwd|token|secret|api[_-]?key|parola|şifre)\s*[:=]\s*\S+)")

SKIPPED = []  # okunamayan dosyalar


def local(value):
    """ISO metni ya da epoch değerini yerel saate çevirir."""
    try:
        if isinstance(value, (int, float)):
            return datetime.fromtimestamp(value / 1000 if value > 1e11 else value)
        value = re.sub(r"\.(\d+)", lambda m: "." + (m.group(1) + "000000")[:6], value.replace("Z", "+00:00"))
        return datetime.fromisoformat(value).astimezone().replace(tzinfo=None)
    except (ValueError, TypeError, AttributeError, OSError, OverflowError):
        return None


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text") or "" for b in content or [] if isinstance(b, dict))


def headline(text):
    text = re.sub(r"(?s)<system-reminder>.*?</system-reminder>", "", text)
    if "## My request" in text:
        text = text.split("## My request", 1)[1].lstrip(" :")
    text = re.sub(r"<[^>]{1,200}>", " ", text)
    return SECRET.sub("[gizlendi]", re.sub(r"\s+", " ", text)).strip()[:90]


def read_lines(path):
    """Okunamayan dosya bütün işlemi durdurmasın, atlanıp sonda bildirilsin."""
    try:
        with open(path, encoding="utf-8", errors="ignore") as f:
            yield from f
    except OSError:
        SKIPPED.append(path)


def parse(lines):
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            yield row


class Chat:
    def __init__(self, source, key, folder=""):
        self.source, self.key, self.folder, self.title = source, key, folder, ""
        self.times, self.tools = [], []

    def say(self, when, text):
        self.times.append(when)
        if not self.title:
            self.title = headline(text)


def claude_chats():
    chats, seen = {}, set()
    kinds = {"Bash": "cmd", "PowerShell": "cmd", "Edit": "file", "MultiEdit": "file", "Write": "file", "NotebookEdit": "file", "WebSearch": "web"}
    for path in sorted((CLAUDE / "projects").glob("**/*.jsonl")):
        side = "subagents" in path.parts
        for row in parse(read_lines(path)):
            when, message = local(row.get("timestamp")), row.get("message")
            if row.get("type") not in ("user", "assistant") or not when or not isinstance(message, dict):
                continue
            key = row.get("sessionId") or path.stem
            chat = chats.setdefault(key, Chat("claude", key, row.get("cwd") or ""))
            content = message.get("content")
            if row["type"] == "assistant":
                for block in content if isinstance(content, list) else []:
                    if isinstance(block, dict) and block.get("type") == "tool_use" and block.get("id") not in seen:
                        seen.add(block.get("id"))
                        if block.get("name") in kinds:
                            chat.tools.append((when, kinds[block["name"]]))
                continue
            if side or row.get("isMeta") or row.get("isSidechain") or row.get("isCompactSummary") or row.get("uuid") in seen:
                continue
            seen.add(row.get("uuid"))
            if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
                continue
            origin = row.get("origin")
            if isinstance(origin, dict) and origin.get("kind") not in (None, "human"):
                continue
            text = text_of(content)
            if not AUTOMATIC.match(re.sub(r"(?s)<system-reminder>.*?</system-reminder>", "", text)):
                chat.say(when, text)
    return chats


def unzstd(path):
    """Codex eski kayıtları sıkıştırır. Açabilen ilk yöntemi kullanır."""
    try:
        from compression import zstd  # Python 3.14+
        with zstd.open(path, "rb") as f:
            return f.read()
    except ImportError:
        pass
    try:
        import zstandard
        with open(path, "rb") as f:
            return zstandard.ZstdDecompressor().stream_reader(f).read()
    except ImportError:
        pass
    if shutil.which("zstd"):
        return subprocess.run(["zstd", "-dcq", str(path)], capture_output=True).stdout
    return None


def safe_rollout(path):
    try:
        return read_rollout(path)
    except Exception:  # bozuk sıkıştırmanın hata türü kullanılan kitaplığa göre değişir
        SKIPPED.append(path)
        return False


def read_rollout(path):
    data = unzstd(path) if path.suffix == ".zst" else path.read_bytes()
    if data is None:
        return None
    chat, by_user, child = Chat("codex", path.name), True, False
    new, legacy, raw = [], [], []
    tools = {"item": [], "event": [], "call": []}
    items = {"CommandExecution": "cmd", "FileChange": "file", "WebSearch": "web"}
    events = {"exec_command_end": "cmd", "patch_apply_end": "file", "web_search_end": "web"}
    calls = {"shell": "cmd", "shell_command": "cmd", "exec_command": "cmd", "local_shell_call": "cmd", "apply_patch": "file", "web_search_call": "web"}
    for row in parse(data.decode("utf-8", "ignore").splitlines()):
        body, when = row.get("payload"), local(row.get("timestamp"))
        if not isinstance(body, dict):
            continue
        kind = body.get("type")
        if row.get("type") == "session_meta" and not child:
            child = True
            chat.key, chat.folder = body.get("id") or path.name, body.get("cwd") or ""
            by_user = body.get("thread_source") in (None, "user") and not isinstance(body.get("source"), dict)
        elif not when:
            continue
        elif row.get("type") == "event_msg":
            item = body.get("item")
            if kind == "item_completed" and isinstance(item, dict):
                when = local(body.get("completed_at_ms")) or when
                if item.get("type") == "UserMessage":
                    new.append((item.get("id"), when, text_of(item.get("content"))))
                elif item.get("type") in items:
                    tools["item"].append((when, items[item["type"]]))
                elif item.get("type") == "Extension" and re.search(r"web.?search", json.dumps(item)[:400], re.I):
                    tools["item"].append((when, "web"))
            elif kind == "user_message":
                legacy.append((None, when, str(body.get("message") or "")))
            elif kind in events:
                tools["event"].append((when, events[kind]))
        elif row.get("type") == "response_item":
            if kind == "message" and body.get("role") == "user":
                raw.append((None, when, text_of(body.get("content"))))
            name = body.get("name") if kind in ("function_call", "custom_tool_call") else kind
            if name in calls:
                tools["call"].append((when, calls[name]))
    if by_user:
        for _, when, text in new or legacy or raw:
            if not AUTOMATIC.match(text):
                chat.say(when, text)
    # Aynı işlem birden fazla biçimde yazılmış olabilir, her tür için en eksiksiz olanı al.
    for kind in ("cmd", "file", "web"):
        for form in ("item", "event", "call"):
            found = [t for t in tools[form] if t[1] == kind]
            if found:
                chat.tools += found
                break
    return chat


def history_chats(skip):
    """Sıkıştırılmış kayıtlar açılamazsa Codex'in yerel veritabanını dener."""
    found = {}
    try:
        db = sqlite3.connect(f"{(CODEX / 'thread_history_1.sqlite').as_uri()}?mode=ro", uri=True)
        state = sqlite3.connect(f"{(CODEX / 'state_5.sqlite').as_uri()}?mode=ro", uri=True)
        info = {r[0]: r[1:] for r in state.execute("select id, cwd, thread_source from threads")}
        kinds = {"commandExecution": "cmd", "fileChange": "file", "webSearch": "web"}
        rows = db.execute("select thread_id, item_type, created_at_ms, case when item_type = 'userMessage' then item_json end from thread_items order by created_at_ms")
        for key, kind, when, body in rows:
            if key in skip or key not in info:
                continue
            folder, source = info[key]
            chat = found.setdefault(key, Chat("codex", key, folder or ""))
            if kind in kinds:
                chat.tools.append((local(when), kinds[kind]))
            elif body and source in (None, "user"):
                chat.say(local(when), text_of(json.loads(body).get("content")))
    except (sqlite3.Error, ValueError):
        pass
    return found


def codex_chats():
    paths = [p for d in ("sessions", "archived_sessions") for p in (CODEX / d).glob("**/rollout-*.jsonl*") if p.suffix in (".jsonl", ".zst")]
    chats, unread = {}, 0
    with ThreadPoolExecutor(4) as pool:
        for chat in pool.map(safe_rollout, paths):
            if chat is None:
                unread += 1
            elif chat is False:
                continue
            elif chat.key not in chats or len(chat.times) > len(chats[chat.key].times):
                chats[chat.key] = chat
    extra = history_chats(set(chats)) if unread else {}
    return {**chats, **extra}, max(0, unread - len(extra))


def main():
    # Windows'ta çıktı başka bir yazı kodlamasıyla açılırsa Türkçe harfler hata verdirmesin
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    now = datetime.now()
    year = now.year - 1 if now.month == 1 else now.year
    ap = argparse.ArgumentParser()
    ap.add_argument("--bas", type=date.fromisoformat, default=date(year, 1, 1), help="ilk gün")
    ap.add_argument("--son", type=date.fromisoformat, default=min(date(year, 12, 31), now.date() - timedelta(days=1)), help="son gün, varsayılan dün")
    args = ap.parse_args()
    inside = lambda t: t and args.bas <= t.date() <= args.son

    claude, (codex, unread) = claude_chats(), codex_chats()
    chats, tools = [], Counter()
    for chat in [*claude.values(), *codex.values()]:
        tools.update(kind for when, kind in chat.tools if inside(when))
        chat.times = sorted(t for t in chat.times if inside(t))
        if chat.times:
            chats.append(chat)
    if SKIPPED:
        print(f"UYARI: {len(SKIPPED)} kayıt dosyası okunamadı ya da bozuk, sayılar eksik olabilir. İlki: {SKIPPED[0]}")
    if not chats:
        sys.exit(f"HATA: {args.bas} – {args.son} arasında Claude Code ya da Codex kaydı bulunamadı.\nBakılan yerler: {CLAUDE / 'projects'} ve {CODEX / 'sessions'}")
    chats.sort(key=lambda c: c.times[0])

    OUT.mkdir(exist_ok=True)
    data = {"chats": [{"id": i, "source": c.source, "times": [t.isoformat(timespec="minutes") for t in c.times]} for i, c in enumerate(chats, 1)],
            "tools": {k: tools[k] for k in ("cmd", "file", "web")}}
    (OUT / "veri.json").write_text(json.dumps(data), encoding="utf-8")
    with open(OUT / "sohbetler.tsv", "w", encoding="utf-8", errors="replace", newline="") as f:
        out = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, escapechar="\\")
        out.writerow(["no", "arac", "tarih", "mesaj", "klasor", "baslik"])
        for i, c in enumerate(chats, 1):
            out.writerow([i, c.source, c.times[0].date(), len(c.times), re.split(r"[\\/]", c.folder.rstrip("\\/"))[-1], c.title])

    for source, name in (("claude", "Claude Code"), ("codex", "Codex")):
        own = [t for c in chats if c.source == source for t in c.times]
        count = sum(c.source == source for c in chats)
        print(f"{name}: {count} sohbet, {len(own)} mesaj, {min(own).date()} – {max(own).date()}" if own else f"{name}: bu dönemde kayıt yok")
    print(f"Komut: {tools['cmd']}, dosya değişikliği: {tools['file']}, web araması: {tools['web']}")
    if unread:
        print(f"UYARI: {unread} Codex kaydı sıkıştırılmış olduğu için okunamadı, sayılar eksik. 'zstd' kurulursa okunur.")
    print(f"Yazıldı: {OUT / 'veri.json'} ve {OUT / 'sohbetler.tsv'}")


if __name__ == "__main__":
    main()
