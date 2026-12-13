"""Finds what people are suddenly searching for, using Google's public Trending Now RSS feed."""
import html, re
import xml.etree.ElementTree as ET
import requests
from .util import UA, slugify

NS = {"ht": "https://trends.google.com/trending/rss"}


def parse_traffic(s):
    s = (s or "").replace("+", "").replace(",", "").strip().upper()
    m = re.match(r"([\d.]+)\s*([KM]?)", s)
    if not m:
        return 0
    return int(float(m.group(1)) * {"": 1, "K": 1_000, "M": 1_000_000}[m.group(2)])


def _t(node, tag):
    return html.unescape((node.findtext(tag, "", NS) or "").strip())


def fetch_geo(geo):
    r = requests.get(f"https://trends.google.com/trending/rss?geo={geo}", headers=UA, timeout=30)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    for it in root.iter("item"):
        news = [{
            "title": _t(n, "ht:news_item_title"),
            "snippet": _t(n, "ht:news_item_snippet"),
            "url": _t(n, "ht:news_item_url"),
            "source": _t(n, "ht:news_item_source"),
        } for n in it.findall("ht:news_item", NS)]
        out.append({
            "topic": html.unescape((it.findtext("title") or "").strip()),
            "traffic": parse_traffic(it.findtext("ht:approx_traffic", "", NS)),
            "news": [n for n in news if n["url"]],
            "geo": geo,
        })
    return out


def get_trends(cfg):
    merged = {}
    weights = cfg.get("country_weight", {})
    for geo in cfg["countries"]:
        try:
            items = fetch_geo(geo)
            print(f"[trends] {geo}: {len(items)} topics")
        except Exception as e:
            print(f"[trends] {geo} failed: {e}")
            continue
        for it in items:
            key = slugify(it["topic"])
            if not key:
                continue
            m = merged.setdefault(key, {"topic": it["topic"], "slug": key, "score": 0, "traffic": 0, "geos": [], "news": []})
            m["score"] += it["traffic"] * weights.get(geo, 0.5)
            m["traffic"] += it["traffic"]
            m["geos"].append(geo)
            seen = {n["url"] for n in m["news"]}
            m["news"] += [n for n in it["news"] if n["url"] not in seen]
    for m in merged.values():
        if len(m["geos"]) > 1:          # trending in several countries = bigger story
            m["score"] *= 1 + 0.4 * (len(m["geos"]) - 1)
    return sorted(merged.values(), key=lambda x: -x["score"])
