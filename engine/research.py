"""Background facts (Wikipedia) and a legally safe picture for each post."""
import io, os, re, textwrap
from urllib.parse import quote
import requests
from PIL import Image, ImageDraw, ImageFont
from .util import UA, IMAGES

STOP = {"the", "a", "an", "of", "and", "vs", "in", "on", "to", "for", "news", "today", "live", "2025", "2026", "2027"}


def _words(s):
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and len(w) > 2}


def _matches(topic, title, need=0.6):
    """True only if most words of the topic appear in the title (stops 'Chelsea FC' matching 'Chelsea Manning')."""
    tw = _words(topic)
    return bool(tw) and len(tw & _words(title)) / len(tw) >= need


def _commons_thumb(url, width=960):
    """Wikimedia blocks bots downloading full-size originals; their standard thumbnail sizes are allowed."""
    url = url.split("?")[0]
    m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(?!thumb/)(\w/\w\w)/([^/]+)$", url)
    return f"{m.group(1)}/thumb/{m.group(2)}/{m.group(3)}/{width}px-{m.group(3)}" if m else url


def wiki_lookup(topic):
    try:
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=20, params={
            "action": "query", "list": "search", "srsearch": topic, "format": "json", "srlimit": 3}).json()
        for hit in r.get("query", {}).get("search", []):
            title = hit["title"]
            if not _matches(topic, title):      # avoid unrelated pages
                continue
            s = requests.get("https://en.wikipedia.org/api/rest_v1/page/summary/" + quote(title.replace(" ", "_")),
                             headers=UA, timeout=20).json()
            if s.get("type") == "disambiguation":
                continue
            img = (s.get("originalimage") or s.get("thumbnail") or {}).get("source")
            return {"title": title, "description": s.get("description", ""), "extract": s.get("extract", ""),
                    "url": s.get("content_urls", {}).get("desktop", {}).get("page", ""), "image": img}
    except Exception as e:
        print(f"[wiki] {e}")
    return None


def _save(url, slug):
    try:
        r = requests.get(url, headers=UA, timeout=30)
        r.raise_for_status()
        if len(r.content) > 20_000_000:
            return None
        im = Image.open(io.BytesIO(r.content)).convert("RGB")
        if im.width < 400:
            return None
        im.thumbnail((1000, 700))
        IMAGES.mkdir(parents=True, exist_ok=True)
        im.save(IMAGES / f"{slug}.webp", "WEBP", quality=72)
        return f"{slug}.webp"
    except Exception as e:
        print(f"[image] {url[:80]} -> {e}")
        return None


def _font(size):
    for f in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"]:
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size=size)


def make_cover(title, slug, label="TRENDING"):
    """Fallback: a clean branded cover card (no copyright issues)."""
    W, H = 1000, 560
    hue = sum(map(ord, slug)) % 5
    c1, c2 = [((20, 24, 60), (190, 30, 80)), ((10, 40, 70), (0, 150, 160)), ((40, 10, 60), (230, 90, 30)),
              ((15, 30, 30), (40, 160, 90)), ((30, 20, 70), (90, 90, 230))][hue]
    im = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(im)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))
    d.rounded_rectangle([50, 50, 50 + 22 * len(label) + 30, 100], 10, fill=(255, 255, 255))
    d.text((65, 60), label, font=_font(28), fill=c1)
    y = 150
    for line in textwrap.wrap(title, 26)[:5]:
        d.text((50, y), line, font=_font(58), fill="white")
        y += 72
    IMAGES.mkdir(parents=True, exist_ok=True)
    im.save(IMAGES / f"{slug}.webp", "WEBP", quality=80)
    return f"{slug}.webp"


def pick_image(topic, slug, wiki, generic_ok=False):
    # 1) Wikimedia Commons picture of the actual subject (free licence)
    if wiki and wiki.get("image") and "/wikipedia/commons/" in wiki["image"]:
        f = _save(_commons_thumb(wiki["image"]), slug) or _save(wiki["image"].split("?")[0], slug)
        if f:
            return {"file": f, "credit": "Image: Wikimedia Commons", "credit_url": wiki.get("url", "")}
    # 2) Openverse (Creative Commons) - only if the photo title matches the topic, so we never show the wrong person
    try:
        r = requests.get("https://api.openverse.org/v1/images/", headers=UA, timeout=20,
                         params={"q": topic, "license_type": "commercial", "page_size": 8}).json()
        for res in r.get("results", []):
            if _matches(topic, res.get("title", "")):
                f = None
                for u in (_commons_thumb(res["url"]), res.get("thumbnail")):   # allowed sizes / Openverse proxy
                    if u and not f:
                        f = _save(u, slug)
                if f:
                    lic = f'{res.get("license", "").upper()} {res.get("license_version", "")}'.strip()
                    return {"file": f, "credit": f'Photo: {res.get("creator") or "Openverse"} ({lic})',
                            "credit_url": res.get("foreign_landing_url", "")}
    except Exception as e:
        print(f"[openverse] {e}")
    # 3) Pexels stock photo - only for generic topics like buying guides
    key = os.getenv("PEXELS_API_KEY")
    if generic_ok and key:
        try:
            r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": key}, timeout=20,
                             params={"query": topic, "per_page": 3, "orientation": "landscape"}).json()
            for ph in r.get("photos", []):
                f = _save(ph["src"]["large"], slug)
                if f:
                    return {"file": f, "credit": f'Photo: {ph["photographer"]} / Pexels', "credit_url": ph["url"]}
        except Exception as e:
            print(f"[pexels] {e}")
    # 4) Branded cover card
    return {"file": make_cover(topic.title(), slug, "BUYING GUIDE" if generic_ok else "TRENDING"), "credit": "", "credit_url": ""}


# ---------------- KEYWORD RESEARCH (multiple SEO keywords per post) ----------------
MODIFIERS = ["", "who is", "what is", "why", "how", "when", "news", "latest", "age", "vs", "explained", "today"]


def _suggest(q, gl):
    try:
        r = requests.get("https://suggestqueries.google.com/complete/search", timeout=10,
                         params={"client": "firefox", "q": q, "hl": "en", "gl": gl},
                         headers={"User-Agent": "Mozilla/5.0"})
        return r.json()[1]
    except Exception:
        return []


def keyword_research(topic, geos=("US",), limit=18):
    """Collects the real searches people type around this topic (Google autocomplete),
    so one post can rank for many related searches, not just the main keyword."""
    tw = _words(topic)
    seen, out = set(), []
    for geo in list(geos)[:3]:
        for mod in MODIFIERS:
            q = f"{mod} {topic}".strip() if mod in ("who is", "what is", "why", "how", "when") else f"{topic} {mod}".strip()
            for s in _suggest(q, geo.lower()):
                s = s.strip().lower()
                if s in seen or s == topic.lower() or not (tw & _words(s)):   # must stay on-topic
                    continue
                seen.add(s)
                out.append(s)
    qs = [k for k in out if re.match(r"(who|what|why|how|when|where|is|does|did|can|will)\b", k)]
    others = [k for k in out if k not in qs]
    groups = {}
    for q in qs:                       # mix who / what / why / how questions
        groups.setdefault(q.split()[0], []).append(q)
    questions = []
    while any(groups.values()):
        for g in list(groups):
            if groups[g]:
                questions.append(groups[g].pop(0))
    return {"questions": questions[:8], "keywords": others[:limit - min(len(questions), 8)]}
