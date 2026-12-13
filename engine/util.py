import json, re, unicodedata, csv
from datetime import datetime, timezone
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "content" / "posts"
IMAGES = ROOT / "content" / "images"
DATA = ROOT / "data"
UA = {"User-Agent": "TrendSiteBot/1.0 (static news site generator; python-requests)"}


def load_config():
    return yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))


def now():
    return datetime.now(timezone.utc)


def iso(dt=None):
    return (dt or now()).replace(microsecond=0).isoformat()


def parse_iso(s):
    return datetime.fromisoformat(s)


def slugify(text, maxlen=70):
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return text[:maxlen].strip("-")


def load_json(path, default):
    p = Path(path)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return default


def save_json(path, obj):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def load_posts(include_drafts=False):
    posts = []
    for f in POSTS.glob("*.json"):
        p = load_json(f, None)
        if p and (include_drafts or not p.get("draft")):
            posts.append(p)
    posts.sort(key=lambda p: p.get("published", ""), reverse=True)
    return posts


def load_affiliates():
    path = ROOT / "affiliates.csv"
    items = []
    if not path.exists():
        return items
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if not (row.get("product_name") and row.get("affiliate_link")):
                continue
            row["keywords_list"] = [k.strip().lower() for k in (row.get("keywords") or "").split(";") if k.strip()]
            items.append(row)
    return items


def word_count(html):
    return len(re.sub(r"<[^>]+>", " ", html).split())


ALLOWED = {"p", "h2", "h3", "ul", "ol", "li", "strong", "em", "b", "i", "blockquote", "a", "br", "table", "thead", "tbody", "tr", "th", "td"}


def clean_html(html):
    html = re.sub(r"(?is)<(script|style|iframe|object|embed|form)[^>]*>.*?</\1>", "", html or "")
    def fix(m):
        closing, tag, attrs = m.group(1), m.group(2).lower(), m.group(3) or ""
        if tag not in ALLOWED:
            return ""
        if tag == "a" and not closing:
            href = re.search(r'href\s*=\s*"(https?://[^"]+)"', attrs)
            return f'<a href="{href.group(1)}" rel="nofollow noopener" target="_blank">' if href else "<a>"
        return f"<{closing}{tag}>"
    return re.sub(r"<(/?)([a-zA-Z0-9]+)([^>]*)>", fix, html).strip()
