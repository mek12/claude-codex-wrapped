#!/usr/bin/env python3
"""Özeti kişinin klasörüne kopyalar, sonra geçici klasöre indirilmiş bu depoyu siler.

Kullanım: python3 scripts/deliver.py KİŞİNİN_KLASÖRÜ
Depo sistemin geçici klasöründe değilse hiçbir şey silinmez.
"""
import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "output"
FILES = ("recap.html", "card.png", "recap.mp4")


def temporary(path):
    """Yalnızca sistemin geçici klasörünün altındaki, bu projeye ait klasör silinebilir."""
    roots = {Path(tempfile.gettempdir()).resolve()}
    if os.name != "nt":
        roots |= {Path("/tmp").resolve(), Path("/var/tmp").resolve()}
    return any(r in path.parents for r in roots) and (path / "INSTRUCTIONS.md").is_file() and path not in Path.home().resolve().parents


def force(func, path, _):
    """Windows'ta git dosyaları salt okunurdur, izni açıp yeniden dener."""
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    except OSError:
        pass


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        sys.exit("HATA: kişinin klasörünü yaz: deliver.py KLASÖR")
    base = Path(sys.argv[1]).expanduser().resolve()
    if not base.is_dir():
        sys.exit(f"HATA: {base} klasörü yok. Hiçbir şey silinmedi.")
    if base == ROOT or ROOT in base.parents:
        sys.exit("HATA: özet bu deponun içine konamaz, kişinin kendi klasörünü yaz. Hiçbir şey silinmedi.")
    if not (OUT / "recap.html").is_file():
        sys.exit(f"HATA: {OUT / 'recap.html'} yok, önce özeti üret. Hiçbir şey silinmedi.")

    # Önceki özetin üzerine yazma
    target, n = base / "claude-codex-recap", 2
    while target.exists():
        target, n = base / f"claude-codex-recap-{n}", n + 1
    try:
        target.mkdir()
        for name in FILES:
            if (OUT / name).is_file():
                shutil.copyfile(OUT / name, target / name)
                if (target / name).stat().st_size != (OUT / name).stat().st_size:
                    raise OSError(f"{name} eksik kopyalandı")
    except OSError as e:
        sys.exit(f"HATA: özet kopyalanamadı: {e}. Hiçbir şey silinmedi.")
    for name in FILES:
        print(f"Kopyalandı: {target / name}" if (target / name).is_file() else f"Üretilmemiş: {name}")

    if not temporary(ROOT):
        print(f"SİLİNMEDİ: {ROOT} geçici klasörde değil.")
        return
    os.chdir(base)
    # Sohbet başlıkları önce silinsin
    for path in (OUT, ROOT):
        shutil.rmtree(path, onerror=force)
    if ROOT.exists():
        print(f"UYARI: geçici klasör tamamen silinemedi: {ROOT}")
    else:
        print("Geçici klasör silindi.")


if __name__ == "__main__":
    main()
