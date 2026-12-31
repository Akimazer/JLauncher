#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
publish.py — публикация канала обновлений JLauncher на GitHub.

Запуск:
  py publish.py           пересобрать channel.json (подпись HMAC + SHA256/SHA1)
  py publish.py --push    то же + git add / commit / push на GitHub

Откуда берутся данные:
  - новости / сборки / ссылки  -> channel_payload.json (редактируйте его)
  - версия и ключ подписи     -> JLauncher.py (LAUNCHER_VERSION, UPDATE_KEY)
  - обновление лаунчера       -> dist/JLauncher.exe (SHA256 считается автоматически)
  - моды                      -> mods/*.jar (SHA1 и raw-ссылки считаются автоматически)

Типовой выпуск обновления:
  1. поменяли код -> подняли LAUNCHER_VERSION в JLauncher.py
  2. build.bat    -> новый dist/JLauncher.exe
  3. обновили новости в channel_payload.json, положили новые моды в mods/
  4. py publish.py --push
Лаунчеры пользователей подхватят всё сами при следующем старте.
"""
import ast
import hashlib
import hmac
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

OWNER = "Akimazer"
REPO = "JLauncher"
BRANCH = "main"
RAW = f"https://raw.githubusercontent.com/{OWNER}/{REPO}/{BRANCH}"

BASE = Path(__file__).resolve().parent
SRC = BASE / "JLauncher.py"
EXE = BASE / "dist" / "JLauncher.exe"
PAYLOAD = BASE / "channel_payload.json"
CHANNEL = BASE / "channel.json"
MODS_DIR = BASE / "mods"
# Паки проектов: (id проекта, папка с jar). Файлы кладутся в mods/files/<sha1>.jar
MODS_SOURCES = [("jazzer", BASE.parent / "jazzer_pack_1.20.1" / "mods")]
# Крупные моды (>100 МБ, не лезут в git) — раздаются напрямую с CDN автора
EXTERNAL_MODS = [
    {"name": "ConquestReforged-forge-1.20.1-1.7.0.jar",
     "url": "https://cdn.modrinth.com/data/s93iojuG/versions/dpfs1fNi/ConquestReforged-forge-1.20.1-1.7.0.jar",
     "local": BASE.parent / "conquest-1.7.0.jar",
     "project": "jazzer"},
]


def read_source_const(name, literal=True):
    m = re.search(rf"^{name}\s*=\s*(.+?)(?:\s*#.*)?$", SRC.read_text(encoding="utf-8"), re.M)
    if not m:
        sys.exit(f"Не нашёл {name} в {SRC.name}")
    return ast.literal_eval(m.group(1).strip()) if literal else m.group(1).strip()


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha1_file(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build_payload():
    key = read_source_const("UPDATE_KEY")
    version = read_source_const("LAUNCHER_VERSION")
    payload = json.loads(PAYLOAD.read_text(encoding="utf-8"))

    if EXE.exists():
        # Версионированное имя: новый URL не попадает под старый кэш GitHub,
        # поэтому канал и exe всегда согласованы по SHA256.
        ver_exe = EXE.with_name(f"JLauncher-{version}.exe")
        digest = sha256_file(EXE)
        if not ver_exe.exists() or sha256_file(ver_exe) != digest:
            shutil.copy2(EXE, ver_exe)
        payload["launcher"] = {
            "version": version,
            "url": f"{RAW}/dist/{quote(ver_exe.name)}",
            "sha256": digest,
        }
        print(f"Лаунчер: v{version}, SHA256 {digest[:16]}…")
    else:
        print(f"ВНИМАНИЕ: {EXE} нет — блок launcher не добавлен. Соберите build.bat.")

    mods = []
    for project, src in MODS_SOURCES:
        if not src.exists():
            continue
        for jar in sorted(src.glob("*.jar")):
            s1 = sha1_file(jar)
            store = MODS_DIR / "files" / f"{s1}.jar"
            store.parent.mkdir(parents=True, exist_ok=True)
            if not store.exists():
                shutil.copy2(jar, store)
            mods.append({"name": jar.name,
                         "url": f"{RAW}/mods/files/{s1}.jar",
                         "sha1": s1, "size": jar.stat().st_size, "project": project})
        print(f"Моды проекта {project}: {len(list(src.glob('*.jar')))}")
    for e in EXTERNAL_MODS:
        lp = Path(e["local"])
        if not lp.exists():
            print(f"ВНИМАНИЕ: внешний мод {e['name']} не найден локально ({lp})")
            continue
        mods.append({"name": e["name"], "url": e["url"],
                     "sha1": sha1_file(lp), "size": lp.stat().st_size,
                     "project": e["project"]})
        print(f"Внешний мод: {e['name']} ({lp.stat().st_size // 1048576} МБ) -> {e['url']}")
    payload["mods"] = mods

    canon = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    sig = hmac.new(key, canon.encode("utf-8"), hashlib.sha256).hexdigest()
    CHANNEL.write_text(json.dumps({"payload": payload, "sig": sig}, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    print(f"channel.json подписан и записан ({CHANNEL.stat().st_size} байт)")
    return version


def git(*args):
    r = subprocess.run(["git", *args], cwd=BASE)
    if r.returncode != 0:
        sys.exit(f"git {' '.join(args)} завершился с ошибкой {r.returncode}")


def push(version):
    git("add", "-A")
    r = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=BASE)
    if r.returncode == 0:
        print("Нечего коммитить — изменений нет.")
    else:
        git("commit", "-m", f"Release v{version}")
    git("push", "origin", BRANCH)
    print("Опубликовано на GitHub.")


if __name__ == "__main__":
    v = build_payload()
    if "--push" in sys.argv:
        push(v)
