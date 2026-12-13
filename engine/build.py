"""Turns saved posts into a fast static website with full SEO: sitemaps, news sitemap, RSS, schema, robots, ads.txt."""
import html, json, math, shutil
from collections import defaultdict
from datetime import timedelta
from jinja2 import Environment, FileSystemLoader, select_autoescape
from .util import ROOT, IMAGES, DATA, load_config, load_posts, load_affiliates, load_json, slugify, now, parse_iso, word_count

OUT = ROOT / "_site"
PER_PAGE = 18


def write(rel, text):
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def related(post, posts, n=4):
    tags = set(post.get("tags", []))
    scored = [(len(tags & set(p.get("tags", []))) + (p["category"] == post["category"]) * 0.5, p)
              for p in posts if p["slug"] != post["slug"]]
    return [p for s, p in sorted(scored, key=lambda x: (x[0], x[1]["published"]), reverse=True) if s > 0][:n]


def products_for(post, products, n=3):
    text = " ".join([post["title"], post.get("topic", ""), post["category"], " ".join(post.get("tags", []))]).lower()
    scored = [(sum(k in text for k in p["keywords_list"]) + (p.get("category", "").lower() == post["category"].lower()) * 0.5, p)
              for p in products]
    return [p for s, p in sorted(scored, key=lambda x: -x[0]) if s >= 1][:n]


def all_keywords(post):
    seen, out = set(), []
    for k in [post.get("focus_keyword", ""), *post.get("secondary_keywords", []), *post.get("tags", [])]:
        k = str(k).strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out[:20]


def article_schema(post, site):
    url = f"{site['url']}/{post['slug']}/"
    img = f"{site['url']}/assets/img/{post['image']['file']}"
    return json.dumps([{
        "@context": "https://schema.org", "@type": "NewsArticle" if post.get("type") == "trend" else "Article",
        "headline": post["title"], "description": post["meta_description"], "image": [img],
        "datePublished": post["published"], "dateModified": post["modified"],
        "author": {"@type": "Person", "name": post.get("author", site["author"]), "url": f"{site['url']}/about/"},
        "publisher": {"@type": "Organization", "name": site["name"], "logo": {"@type": "ImageObject", "url": f"{site['url']}/assets/logo.png"}},
        "mainEntityOfPage": url, "keywords": ", ".join(all_keywords(post)), "articleSection": post["category"],
    }, *([{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": f["q"], "acceptedAnswer": {"@type": "Answer", "text": f["a"]}} for f in post["faq"]]}]
        if post.get("faq") else []), {
        "@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": site["url"] + "/"},
            {"@type": "ListItem", "position": 2, "name": post["category"], "item": f"{site['url']}/category/{slugify(post['category'])}/"},
            {"@type": "ListItem", "position": 3, "name": post["title"], "item": url}]}], ensure_ascii=False)


STATIC_PAGES = {
    "about": ("About Us", """<p>{name} tracks what people are searching for across the United States, India, Canada and Australia,
and explains each story in plain language: what happened, who is involved, and why it matters.</p>
<p>Our desk watches search trends around the clock and uses software tools, including AI writing assistance, to help draft
explainers quickly from published reporting. Every article lists the sources it is based on so you can read the original coverage.</p>
<p>Spotted a mistake? Email <a href="mailto:{email}">{email}</a> and we will correct it.</p>"""),
    "contact": ("Contact", """<p>For corrections, partnerships or general questions, email <a href="mailto:{email}">{email}</a>.
We usually reply within 2 working days.</p>"""),
    "privacy-policy": ("Privacy Policy", """<p>This website uses cookies. Third-party vendors, including Google, use cookies to serve ads
based on your prior visits to this and other websites. Google's use of advertising cookies enables it and its partners to serve
ads based on your visits. You can opt out of personalized advertising at <a href="https://adssettings.google.com">Google Ads Settings</a>.</p>
<p>We do not sell personal data. Our server and analytics providers may log basic technical data (IP address, browser, pages viewed)
for security and statistics. Contact <a href="mailto:{email}">{email}</a> with any privacy request.</p>"""),
    "disclaimer": ("Disclaimer & Affiliate Disclosure", """<p>Content on {name} is for general information only. Trending stories can
change quickly; always check the linked original sources for the latest details.</p>
<p><strong>Affiliate disclosure:</strong> some links on this site are affiliate links. If you buy through them we may earn a small
commission at no extra cost to you. This never changes what we write about.</p>"""),
}


def main():
    cfg = load_config()
    site = dict(cfg["site"])
    site["url"] = site["url"].rstrip("/")
    site["adsense"] = cfg.get("ads", {}).get("adsense_client", "")
    site["google_verify"] = cfg.get("verification", {}).get("google", "")
    site["bing_verify"] = cfg.get("verification", {}).get("bing", "")
    posts = load_posts()
    products = load_affiliates()
    trends = load_json(DATA / "trends_latest.json", {"items": [], "updated": ""})
    state = load_json(DATA / "state.json", {})
    by_slug = {p["slug"]: p for p in posts}
    for p in posts:
        p["url"] = f"/{p['slug']}/"
        p["date_human"] = parse_iso(p["published"]).strftime("%b %d, %Y")
        p["read_min"] = max(2, math.ceil(word_count(p["body_html"]) / 230))
    trending_now = [dict(t, post=by_slug.get(t["slug"])) for t in trends["items"]]
    sidebar_trending = [t for t in trending_now if t["post"]][:8] or [{"topic": p["title"], "post": p} for p in posts[:8]]
    categories = defaultdict(list)
    tags = defaultdict(list)
    for p in posts:
        categories[p["category"]].append(p)
        for t in p.get("tags", []):
            tags[slugify(t)].append(p)
    tag_pages = {t for t, items in tags.items() if len(items) >= 2}   # only tags with 2+ posts (no thin pages)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets" / "img").mkdir(parents=True)
    shutil.copytree(ROOT / "static", OUT / "assets", dirs_exist_ok=True)
    if IMAGES.exists():
        shutil.copytree(IMAGES, OUT / "assets" / "img", dirs_exist_ok=True)

    env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html"]))
    env.filters["slug"] = slugify
    common = dict(site=site, categories=sorted(categories), sidebar_trending=sidebar_trending, year=now().year)

    # Home + pagination
    pages = max(1, math.ceil(len(posts) / PER_PAGE))
    for i in range(pages):
        chunk = posts[i * PER_PAGE:(i + 1) * PER_PAGE]
        rel = "index.html" if i == 0 else f"page/{i + 1}/index.html"
        write(rel, env.get_template("index.html").render(
            **common, posts=chunk, page=i + 1, pages=pages, trending_now=trending_now[:15] if i == 0 else [],
            canonical=f"{site['url']}/" + ("" if i == 0 else f"page/{i + 1}/"),
            title=f"{site['name']} - {site['tagline']}" if i == 0 else f"Latest stories - page {i + 1} | {site['name']}",
            description=site["tagline"]))

    # Articles
    for p in posts:
        write(f"{p['slug']}/index.html", env.get_template("article.html").render(
            **common, post=p, related=related(p, posts), products=products_for(p, products),
            canonical=f"{site['url']}/{p['slug']}/", title=f"{p['title']} | {site['name']}",
            description=p["meta_description"], og_image=f"{site['url']}/assets/img/{p['image']['file']}",
            schema=article_schema(p, site), og_type="article", keywords=", ".join(all_keywords(p)),
            tag_pages=tag_pages))

    # Categories
    for cat, items in categories.items():
        write(f"category/{slugify(cat)}/index.html", env.get_template("index.html").render(
            **common, posts=items[:60], page=1, pages=1, trending_now=[], heading=f"{cat} news & trends",
            canonical=f"{site['url']}/category/{slugify(cat)}/", title=f"{cat} trending news | {site['name']}",
            description=f"The latest trending {cat.lower()} stories, explained."))

    # Tag pages: extra entry doors from Google ("nvidia news", "ipl news" ...)
    for t in tag_pages:
        name = next(x for x in tags[t][0]["tags"] if slugify(x) == t)
        write(f"tag/{t}/index.html", env.get_template("index.html").render(
            **common, posts=tags[t][:60], page=1, pages=1, trending_now=[], heading=f"{name.title()}: latest news & updates",
            canonical=f"{site['url']}/tag/{t}/", title=f"{name.title()} latest news, updates & explainers | {site['name']}",
            description=f"Everything trending about {name}: latest news, background and updates in one place."))

    # Trending board
    write("trending/index.html", env.get_template("trending.html").render(
        **common, trending_now=trending_now, updated=trends.get("updated", ""), canonical=f"{site['url']}/trending/",
        title=f"Trending now on Google | {site['name']}", description="What people are searching for right now, updated every hour."))

    # Deals (affiliate box page)
    groups = defaultdict(list)
    for pr in products:
        groups[pr.get("category") or "Picks"].append(pr)
    write("deals/index.html", env.get_template("deals.html").render(
        **common, groups=dict(groups), canonical=f"{site['url']}/deals/", title=f"Top deals & picks | {site['name']}",
        description="Hand-picked products and deals from trusted stores."))

    # Static pages
    for slug, (t, body) in STATIC_PAGES.items():
        write(f"{slug}/index.html", env.get_template("page.html").render(
            **common, heading=t, body=body.format(name=html.escape(site["name"]), email=html.escape(site["contact_email"])),
            canonical=f"{site['url']}/{slug}/", title=f"{t} | {site['name']}", description=f"{t} - {site['name']}"))
    write("404.html", env.get_template("page.html").render(**common, heading="Page not found",
          body='<p>That page moved or never existed. <a href="/">Go to the latest stories</a>.</p>',
          canonical=site["url"] + "/", title="Not found", description="", noindex=True))

    # SEO files
    urls = [(site["url"] + "/", now().isoformat()), (site["url"] + "/trending/", now().isoformat())]
    urls += [(f"{site['url']}/{p['slug']}/", p["modified"]) for p in posts]
    urls += [(f"{site['url']}/category/{slugify(c)}/", now().isoformat()) for c in categories]
    urls += [(f"{site['url']}/tag/{t}/", tags[t][0]["modified"]) for t in tag_pages]
    urls += [(f"{site['url']}/{s}/", None) for s in ["deals", *STATIC_PAGES]]
    sm = "".join(f"<url><loc>{html.escape(u)}</loc>{f'<lastmod>{m}</lastmod>' if m else ''}</url>" for u, m in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{sm}</urlset>')

    cutoff = now() - timedelta(hours=48)
    news = "".join(
        f"<url><loc>{site['url']}/{p['slug']}/</loc><news:news><news:publication><news:name>{html.escape(site['name'])}</news:name>"
        f"<news:language>{site['language']}</news:language></news:publication><news:publication_date>{p['published']}</news:publication_date>"
        f"<news:title>{html.escape(p['title'])}</news:title></news:news></url>"
        for p in posts if p.get("type") == "trend" and parse_iso(p["published"]) > cutoff)
    write("news-sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
          f'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">{news}</urlset>')

    items = "".join(
        f"<item><title>{html.escape(p['title'])}</title><link>{site['url']}/{p['slug']}/</link><guid>{site['url']}/{p['slug']}/</guid>"
        f"<pubDate>{parse_iso(p['published']).strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate><description>{html.escape(p['meta_description'])}</description></item>"
        for p in posts[:40])
    write("feed.xml", f'<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>{html.escape(site["name"])}</title>'
          f'<link>{site["url"]}/</link><description>{html.escape(site["tagline"])}</description>{items}</channel></rss>')

    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {site['url']}/sitemap.xml\nSitemap: {site['url']}/news-sitemap.xml\n")
    if site["adsense"]:
        write("ads.txt", f"google.com, {site['adsense'].replace('ca-', '')}, DIRECT, f08c47fec0942fa0\n")
    if state.get("indexnow_key"):
        write(f"{state['indexnow_key']}.txt", state["indexnow_key"])
    if site.get("custom_domain"):
        write("CNAME", site["custom_domain"].strip())
    write(".nojekyll", "")
    print(f"[build] {len(posts)} posts -> _site/")


if __name__ == "__main__":
    main()
