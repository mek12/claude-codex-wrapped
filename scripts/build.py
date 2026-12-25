#!/usr/bin/env python3
"""data.json, topics.tsv ve profile.json dosyalarından özet sayfasını üretir.

Kullanım: python3 scripts/build.py [klasör]   (varsayılan: output)
"""
import csv
import io
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OTHER = {"diğer", "other"}


def fail(message):
    sys.exit(f"HATA: {message}")


def read_text(path):
    """Windows araçları dosyayı BOM'lu UTF-8 ya da UTF-16 olarak kaydedebilir."""
    raw = path.read_bytes()
    try:
        return raw.decode("utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        fail(f"{path.name} UTF-8 değil, UTF-8 olarak yeniden kaydet")


def read_json(path):
    try:
        return json.loads(read_text(path))
    except json.JSONDecodeError as e:
        fail(f"{path.name} geçerli JSON değil: {e}")


def rows(path):
    with io.StringIO(read_text(path), newline="") as f:
        return [r for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE) if r and r[0].strip()]


def read_topics(folder, ids):
    """Satırlar: sohbet numarası ya da klasör:AD, sonra konu. Numara, klasör kuralından önce gelir."""
    by_id, by_folder = {}, {}
    for n, row in enumerate(rows(folder / "topics.tsv"), 1):
        if len(row) != 2 or not row[1].strip():
            fail(f"topics.tsv satır {n}: iki sütun bekleniyordu")
        key, topic = row[0].strip(), row[1].strip()
        if key.startswith("klasör:"):
            by_folder[key[len("klasör:"):].strip()] = topic
        elif key.isdigit():
            by_id[int(key)] = topic
        elif n > 1:
            fail(f"topics.tsv satır {n}: {key!r} sohbet numarası ya da klasör:AD değil")
    folders = {}
    if by_folder:
        folders = {int(r[0]): r[4] for r in rows(folder / "chats.tsv")[1:]}
    topics = {i: by_id.get(i) or by_folder.get(folders.get(i)) for i in ids}
    missing = [i for i, t in topics.items() if not t]
    if missing:
        fail(f"{len(missing)} sohbetin konusu yok: {', '.join(map(str, missing[:20]))}")
    return topics


def buckets(messages, first, last):
    """Kısa dönemde gün, uzun dönemde hafta."""
    step = 1 if (last - first).days < 28 else 7
    start = first if step == 1 else first - timedelta(days=first.weekday())
    counts = [[0, 0] for _ in range((last - start).days // step + 1)]
    for source, when, _ in messages:
        counts[(when.date() - start).days // step][source == "codex"] += 1
    return {"step": step, "start": start.isoformat(), "counts": counts}


def longest_run(days):
    """En uzun art arda gün dizisi: gün sayısı, ilk gün, son gün."""
    best, start = (1, days[0], days[0]), days[0]
    for a, b in zip(days, days[1:]):
        if (b - a).days != 1:
            start = b
        best = max(best, ((b - start).days + 1, start, b), key=lambda r: r[0])
    return best


def main():
    # Windows'ta çıktı başka bir yazı kodlamasıyla açılırsa Türkçe harfler hata verdirmesin
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "output"
    for name in ("data.json", "topics.tsv", "profile.json"):
        if not (folder / name).is_file():
            fail(f"{folder / name} yok")
    data = read_json(folder / "data.json")
    profile = read_json(folder / "profile.json")
    for field, limit in (("name", 24), ("title", 48), ("reason", 180)):
        if not profile.get(field):
            fail(f"profile.json içinde {field!r} eksik")
        if len(profile[field]) > limit:
            fail(f"{field} en fazla {limit} karakter olmalı")
    if profile.setdefault("lang", "tr") not in ("tr", "en"):
        fail("lang yalnızca 'tr' veya 'en' olabilir")

    topics = read_topics(folder, [c["id"] for c in data["chats"]])
    messages = [(c["source"], datetime.fromisoformat(t), c["id"]) for c in data["chats"] for t in c["times"]]
    days = sorted({t.date() for _, t, _ in messages})
    starts = {s: min(t for x, t, _ in messages if x == s).date().isoformat() for s in {m[0] for m in messages}}
    hours = [[0, 0] for _ in range(24)]
    for source, when, _ in messages:
        hours[when.hour][source == "codex"] += 1
    per_topic = Counter()
    for _, _, i in messages:
        per_topic[topics[i]] += 1
    per_day = Counter(t.date() for _, t, _ in messages)
    top_day = max(days, key=per_day.get)
    per_weekday = Counter(t.weekday() for _, t, _ in messages)
    streak, *streak_dates = longest_run(days)
    longest = max(data["chats"], key=lambda c: len(c["times"]))

    recap = {
        **{k: profile[k] for k in ("name", "title", "reason", "lang", "sample") if k in profile},
        "first": days[0].isoformat(), "last": days[-1].isoformat(), "span": (days[-1] - days[0]).days + 1,
        "total": len(messages), "claude": sum(m[0] == "claude" for m in messages), "codex": sum(m[0] == "codex" for m in messages),
        "chats": len(data["chats"]), "days": len(days), "streak": streak, "streakDates": [d.isoformat() for d in streak_dates], "starts": starts,
        "topDay": [top_day.isoformat(), per_day[top_day]], "weekday": max(range(7), key=lambda d: per_weekday[d]),
        "buckets": buckets(messages, days[0], days[-1]), "hours": hours, "tools": data["tools"],
        "topics": [[t, n] for t, n in per_topic.most_common() if t.lower() not in OTHER][:5],
        "long": {"n": len(longest["times"]), "topic": topics[longest["id"]], "source": longest["source"],
                 "from": longest["times"][0][:10], "to": longest["times"][-1][:10]},
    }
    html = (ROOT / "assets/template.html").read_text(encoding="utf-8")
    html = html.replace("__FONTS__", (ROOT / "assets/fonts.css").read_text(encoding="utf-8"))
    html = html.replace("__MUSIC__", (ROOT / "assets/music.js").read_text(encoding="utf-8"))
    html = html.replace("__DATA__", json.dumps(recap, ensure_ascii=False).replace("<", "\\u003c"))
    out = folder / "recap.html"
    out.write_text(html, encoding="utf-8", errors="replace")
    print(json.dumps({k: v for k, v in recap.items() if k not in ("buckets", "hours")}, ensure_ascii=False, indent=2))
    print("Tüm konular:", ", ".join(f"{t} {n}" for t, n in per_topic.most_common()))
    print(f"Yazıldı: {out}")


if __name__ == "__main__":
    main()
