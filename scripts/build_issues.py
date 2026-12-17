#!/usr/bin/env python3
"""SPL Pocket için issues.json üretir: Splunk Cloud yama sürümlerinde düzeltilen sorunlar.

Splunk, Enterprise ve ES "Known/Fixed issues" sayfalarındaki listeleri docs.splunk.com'dan dolduruyordu;
Aralık 2026'da docs.splunk.com kapandı ve listeler boş kaldı. Yayında kalan tek statik liste
Splunk Cloud Platform'un yama sayfası. Cloud'un X.Y.Z.n sürümleri Enterprise X.Y ile aynı kod hattından
geldiği için (yalnızca 10.6 ve sonrası; 10.5.2605 gibi Cloud'a özel hatlar alınmaz) uygulama bu listeyi
Enterprise Fixed Issues ekranında "Splunk Cloud yamalarında düzeltilenler" etiketiyle gösterir.

Kaynak: SOURCE. Okunamazsa ya da hiç kayıt çıkmazsa önceki dosya olduğu gibi kalır.
Kullanım: python3 scripts/build_issues.py [çıktı yolu, varsayılan issues.json]
"""
import datetime as dt
import html as htmllib
import json
import re
import sys

from build_versions import fetch

SOURCE = ("https://help.splunk.com/en/splunk-cloud-platform/release-notes/10.8/"
          "splunk-cloud-platform-release-notes/splunk-cloud-platform-maintenance-patch-release-information")


def text(fragment):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()


def parse_build(body):
    """Bir yama bölümünden yayın tarihi ve kategori başına (SPL numarası, açıklama) listesi."""
    date = None
    m = re.search(r"Publication Date:\s*</span>\s*([^<]+)", body)
    if m:
        try:
            date = dt.datetime.strptime(m.group(1).strip(), "%B %d, %Y").date().isoformat()
        except ValueError:
            pass
    groups, label = [], None
    token = re.compile(r"<table.*?</table>|<(p|h\d|div|span)\b[^>]*>(?:(?!<table).)*?</\1>", re.S)
    for t in token.finditer(body):
        chunk = t.group(0)
        if not chunk.startswith("<table"):
            value = text(chunk)
            if value and len(value) < 80 and not value.endswith(":") and "Publication Date" not in value:
                label = value
            continue
        headers = [text(x).lower() for x in re.findall(r"<th[^>]*>(.*?)</th>", chunk, re.S)]
        if not headers or "issue number" not in headers[0]:
            continue
        items = []
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", chunk, re.S):
            cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) >= 2 and re.match(r"[A-Z]+-\d+", cells[0]):
                items.append({"id": cells[0], "text": cells[1]})
        if items:
            groups.append({"title": label or "Fixed issues", "items": items})
    return date, groups


def build():
    page = fetch(SOURCE)
    main = re.search(r"<main.*?</main>", page, re.S)
    if not main:
        raise RuntimeError("no <main> in source page")
    lines = {}
    for build, body in re.findall(r'<section class="section" id="[^"]*__(\d+\.\d+\.\d+\.\d+)">(.*?)</section>',
                                  main.group(0), re.S):
        major, minor, patch, _ = (int(x) for x in build.split("."))
        # Cloud'a özel hatlar (10.5.2605.x) ve 10.6 öncesi Enterprise ile eşleşmez.
        if patch >= 100 or (major, minor) < (10, 6):
            continue
        date, groups = parse_build(body)
        if not groups:
            continue
        lines.setdefault(f"{major}.{minor}", []).append(
            {"build": build, "date": date, "groups": groups})
    for builds in lines.values():
        builds.sort(key=lambda b: [int(x) for x in b["build"].split(".")], reverse=True)
    return lines


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "issues.json"
    try:
        lines = build()
    except Exception as error:  # noqa: BLE001 — kaynak okunamazsa eski dosya kalır
        print(f"issues: {error}; keeping previous file", file=sys.stderr)
        return
    total = sum(len(g["items"]) for builds in lines.values() for b in builds for g in b["groups"])
    if total == 0:
        print("issues: no entries parsed; keeping previous file", file=sys.stderr)
        return
    data = {"source": SOURCE, "cloudFixed": lines}
    try:
        with open(out) as f:
            if json.load(f).get("cloudFixed") == lines:
                print(f"issues: unchanged ({total} entries)")
                return
    except (OSError, ValueError):
        pass
    data["generated"] = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with open(out, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"issues: {total} entries in {', '.join(sorted(lines))}")


if __name__ == "__main__":
    main()
