#!/usr/bin/env python3
"""SPL Pocket için apps.json üretir: Splunkbase'deki her uygulamanın en yeni sürümü.

Uygulama, sunucularda kurulu uygulamaların klasör adlarını (services/apps/local "name") bu listedeki
"appid" ile cihazda karşılaştırır; kurulu uygulama listesi hiçbir yere gönderilmez.

Kaynak: https://splunkbase.splunk.com/api/v1/app/?include=release (sayfa başına 100 uygulama).
Okunamazsa önceki dosya olduğu gibi kalır.
Kullanım: python3 scripts/build_apps.py [çıktı yolu, varsayılan apps.json]
"""
import datetime as dt
import html as htmllib
import json
import re
import sys

from build_versions import fetch, iso_date

API = "https://splunkbase.splunk.com/api/v1/app/?order=latest&limit=100&include=release&offset={offset}"
MAX_PAGES = 60


def notes_url(release_notes, uid):
    """Sürüm notlarında doküman bağlantısı varsa o; yoksa None (uygulama Splunkbase sayfasını açar)."""
    links = [htmllib.unescape(u) for u in re.findall(r'href="(https://[^"]+)"', release_notes or "")]
    links += re.findall(r"https://[^\s<>\"')]+", re.sub(r"<[^>]+>", " ", release_notes or ""))

    def score(url):
        lower = url.lower()
        if "release" in lower and ("docs.splunk.com" in lower or "help.splunk.com" in lower):
            return 0
        if "release" in lower:
            return 1
        if "docs.splunk.com" in lower or "help.splunk.com" in lower:
            return 2
        return None

    ranked = sorted((s, i, u) for i, u in enumerate(links) if (s := score(u)) is not None)
    return ranked[0][2] if ranked else None


NOTES_MAX = 300


def notes_text(release_notes):
    """Sürüm notunun düz metni (en fazla NOTES_MAX karakter); Splunk'ın kendi eklentilerinde genellikle boş."""
    s = release_notes or ""
    s = re.sub(r"(?i)<br\s*/?>|</(p|li|div|h\d)>", "\n", s)
    s = re.sub(r"(?i)<li[^>]*>", "• ", s)
    s = htmllib.unescape(re.sub(r"<[^>]+>", "", s))
    s = re.sub(r"[ \t]+\n", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    # Yalnızca bağlantıdan (ya da "See release notes" gibi kısa bir cümleden) oluşan notlar gösterilmez;
    # bağlantı zaten notesURL olarak verilir.
    if len(re.sub(r"https?://\S+", "", s).strip(" \n.:-•")) < 25:
        return ""
    if len(s) > NOTES_MAX:
        s = s[:NOTES_MAX].rsplit(" ", 1)[0].rstrip() + "…"
    return s


def collect():
    by_appid = {}
    offset, total = 0, None
    for _ in range(MAX_PAGES):
        page = json.loads(fetch(API.format(offset=offset), "application/json"))
        results = page.get("results") or []
        total = page.get("total", total)
        for app in results:
            appid = str(app.get("appid") or "").strip()
            release = app.get("release") or {}
            version = str(release.get("title") or "").strip()
            if not appid or app.get("is_archived") or not re.fullmatch(r"\d+(\.\d+)+", version):
                continue
            item = {
                "appid": appid,
                "uid": app.get("uid"),
                "title": str(app.get("title") or appid).strip(),
                "version": version,
                "released": iso_date(release.get("published_time") or release.get("created_time")),
                "notesURL": notes_url(release.get("notes"), app.get("uid")),
                "notes": notes_text(release.get("notes")),
                "_installs": app.get("install_count") or 0,
            }
            # Aynı klasör adını birden çok uygulama kullanıyorsa en çok kurulan kazanır.
            current = by_appid.get(appid)
            if current is None or item["_installs"] > current["_installs"]:
                by_appid[appid] = item
        offset += len(results)
        if not results or (total is not None and offset >= total):
            break
    if (total is not None and offset < total) or (total is None and results):
        raise RuntimeError(f"Incomplete catalog: {offset} of {total} results")
    if len(by_appid) < 100:
        raise RuntimeError(f"Splunkbase: only {len(by_appid)} apps (total {total})")
    apps = sorted(by_appid.values(), key=lambda e: e["appid"].lower())
    for e in apps:
        del e["_installs"]
        for key in ("notesURL", "notes", "released"):
            if not e.get(key):
                e.pop(key, None)
    return apps


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "apps.json"
    try:
        with open(path, encoding="utf-8") as f:
            previous = json.load(f)
    except (OSError, ValueError):
        previous = {}
    try:
        apps = collect()
        if len(apps) < len(previous.get("apps", [])) * 0.8:
            raise RuntimeError("Unexpected catalog size drop (>20%)")
    except Exception as e:  # noqa: BLE001
        print(f"::warning::apps.json kept: {e}")
        return
    # Aynı sürüm için önceki tarih korunur (kaynak tarih vermediyse).
    old = {(a["appid"], a["version"]): a for a in previous.get("apps", [])}
    for a in apps:
        if not a.get("released") and (a["appid"], a["version"]) in old:
            a["released"] = old[(a["appid"], a["version"])].get("released")
    if previous.get("apps") == apps and previous.get("generatedAt"):
        generated = previous["generatedAt"]
    else:
        generated = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"schema": 1, "generatedAt": generated, "apps": apps}, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
    print(f"apps.json: {len(apps)} apps")


if __name__ == "__main__":
    main()
