"""AUTOPILOT: runs every hour in GitHub Actions.
Finds trends -> researches -> writes -> picks image -> saves post. Then build.py turns posts into the website."""
import os, random, secrets, sys
import requests
from .util import (load_config, load_json, save_json, load_posts, load_affiliates, slugify, now, iso, parse_iso,
                   POSTS, DATA)
from .trends import get_trends
from .research import wiki_lookup, pick_image, keyword_research
from .writer import write_trend_post, write_guide_post, write_update, write_followup, OutOfQuota, MissingKey


def indexnow_ping(cfg, state):
    """Tells Bing / Yandex / Seznam about new pages instantly (Google reads the sitemap)."""
    urls = state.get("pending_ping", [])
    site = cfg["site"]["url"].rstrip("/")
    if not urls or "example.com" in site:
        return
    host = site.split("://", 1)[1]
    try:
        r = requests.post("https://api.indexnow.org/indexnow", timeout=20, json={
            "host": host, "key": state["indexnow_key"], "keyLocation": f"{site}/{state['indexnow_key']}.txt",
            "urlList": urls[:500]})
        print(f"[indexnow] pinged {len(urls)} urls -> {r.status_code}")
        state["pending_ping"] = []
    except Exception as e:
        print(f"[indexnow] {e}")


def matching_products(text, products, limit=4):
    text = text.lower()
    scored = [(sum(k in text for k in p["keywords_list"]), p) for p in products]
    return [p for s, p in sorted(scored, key=lambda x: -x[0]) if s > 0][:limit]


RESERVED = {"about", "contact", "deals", "trending", "category", "tag", "page", "assets", "privacy-policy",
            "disclaimer", "feed", "sitemap", "robots", "ads", "404", "index"}


def save_post(cfg, state, slug, data, image, extra):
    post = {**data, **extra, "slug": slug, "image": image, "published": iso(), "modified": iso(),
            "author": cfg["site"]["author"], "draft": bool(cfg["autopilot"].get("review_mode")), "updates": []}
    save_json(POSTS / f"{slug}.json", post)
    if not post["draft"]:
        state["pending_ping"].append(f"{cfg['site']['url'].rstrip('/')}/{slug}/")
    print(f"[post] NEW: {post['title']}  ({'draft' if post['draft'] else 'live'})")


def make_followups(cfg, state, t, wiki, kw, parent_title, sources, existing):
    """Aggressive mode: extra pages for big trends, each answering one popular search ('X net worth', 'who is X's wife')."""
    n = cfg["autopilot"].get("followups_per_trend", 0)
    if n <= 0 or t["traffic"] < cfg["autopilot"].get("followup_min_traffic", 5000):
        return 0
    made, links = 0, []
    for q in (kw.get("questions", []) + kw.get("keywords", []))[: n * 3]:
        if made >= n:
            break
        slug = slugify(q)
        if slug in existing or slug == t["slug"] or slug in RESERVED or len(slug) < 3:
            continue
        try:
            data = write_followup(cfg, q, t, wiki, parent_title)
        except OutOfQuota:
            raise
        except Exception as e:
            print(f"[followup] {q}: {e}")
            continue
        if not data:
            continue
        image = {"file": f"{t['slug']}.webp", "credit": "", "credit_url": ""}
        parent = load_json(POSTS / f"{t['slug']}.json", {})
        if parent.get("image"):
            image = parent["image"]
        save_post(cfg, state, slug, data, image, {"type": "trend", "topic": q, "geos": t["geos"], "traffic": t["traffic"],
                                                 "sources": sources, "parent": t["slug"]})
        existing[slug] = True
        links.append({"title": data["title"], "slug": slug})
        made += 1
    if links:
        parent = load_json(POSTS / f"{t['slug']}.json", None)
        if parent:
            parent["followups"] = parent.get("followups", []) + links
            save_json(POSTS / f"{t['slug']}.json", parent)
    return made


def main():
    force = "--force" in sys.argv
    cfg = load_config()
    ap = cfg["autopilot"]
    state = load_json(DATA / "state.json", {})
    state.setdefault("pending_ping", [])
    state.setdefault("daily", {})
    state.setdefault("indexnow_key", secrets.token_hex(16))
    indexnow_ping(cfg, state)

    trends = get_trends(cfg)
    if trends:   # live "Trending now" board, refreshed every run
        save_json(DATA / "trends_latest.json", {"updated": iso(), "items": [
            {"topic": t["topic"], "slug": t["slug"], "traffic": t["traffic"], "geos": t["geos"]} for t in trends[:30]]})

    skip = ap["skip_chance"] * (2 if ap["quiet_hours_utc"][0] <= now().hour <= ap["quiet_hours_utc"][1] else 1)
    today = now().strftime("%Y-%m-%d")
    state["daily"] = {today: state["daily"].get(today, 0)}
    budget = min(random.randint(*ap["posts_per_run"]), ap["max_posts_per_day"] - state["daily"][today])
    if (not force and random.random() < skip) or budget <= 0:
        print(f"[autopilot] resting this run (human-like gap). posts today: {state['daily'][today]}")
        save_json(DATA / "state.json", state)
        return

    existing = {p["slug"]: p for p in load_posts(include_drafts=True)}
    products = load_affiliates()
    done = 0

    # Occasionally: an evergreen buying guide that earns affiliate money
    if random.random() < ap.get("evergreen_chance", 0) and cfg.get("evergreen_topics"):
        todo = [t for t in cfg["evergreen_topics"] if slugify(t) not in existing]
        if todo:
            topic = random.choice(todo)
            slug = slugify(topic)
            try:
                wiki = wiki_lookup(topic)
                data = write_guide_post(cfg, topic, matching_products(topic, products), wiki, keyword_research(topic, cfg['countries'], ap.get('keywords_per_post', 18)))
                image = pick_image(topic, slug, wiki, generic_ok=True)
                save_post(cfg, state, slug, data, image, {"type": "guide", "topic": topic, "sources": []})
                done += 1
            except OutOfQuota as e:
                print(f"[autopilot] {e}")
                budget = 0
            except Exception as e:
                print(f"[guide] {topic} failed: {e}")

    block = [b.lower() for b in cfg.get("blocklist", [])]
    for t in trends:
        if done >= budget:
            break
        if (t["traffic"] < ap["min_traffic"] or any(b in t["topic"].lower() for b in block) or len(t["slug"]) < 3
                or t["slug"] in RESERVED):
            continue
        old = existing.get(t["slug"])
        if old is True:          # a follow-up page created a moment ago in this run
            continue
        try:
            if old:   # topic trending again -> refresh the old post (keeps its Google ranking, looks maintained)
                hours = (now() - parse_iso(old["modified"])).total_seconds() / 3600
                if hours < ap["refresh_after_hours"] or not t["news"]:
                    continue
                up = write_update(cfg, old, t)
                old.setdefault("updates", []).insert(0, {"date": iso(), "html": up["update_html"]})
                if up.get("new_key_point"):
                    old["key_points"] = [up["new_key_point"]] + old.get("key_points", [])[:4]
                seen = {s["url"] for s in old.get("sources", [])}
                old["sources"] = [{"title": n["title"], "url": n["url"], "source": n["source"]}
                                  for n in t["news"][:3] if n["url"] not in seen] + old.get("sources", [])
                old["modified"] = iso()
                save_json(POSTS / f"{old['slug']}.json", old)
                state["pending_ping"].append(f"{cfg['site']['url'].rstrip('/')}/{old['slug']}/")
                print(f"[post] UPDATED: {old['title']}")
            else:
                if not t["news"]:
                    continue
                wiki = wiki_lookup(t["topic"])
                kw = keyword_research(t["topic"], t["geos"], ap.get("keywords_per_post", 18))
                data = write_trend_post(cfg, t, wiki, kw)
                image = pick_image(t["topic"], t["slug"], wiki)
                sources = [{"title": n["title"], "url": n["url"], "source": n["source"]} for n in t["news"][:5]]
                if wiki:
                    sources.append({"title": wiki["title"], "url": wiki["url"], "source": "Wikipedia"})
                save_post(cfg, state, t["slug"], data, image,
                          {"type": "trend", "topic": t["topic"], "geos": t["geos"], "traffic": t["traffic"],
                           "sources": sources})
                room = ap["max_posts_per_day"] - state["daily"][today] - done - 1
                extra = make_followups(cfg, state, t, wiki, kw, data["title"], sources, existing) if room > 0 else 0
                state["daily"][today] += extra
            done += 1
        except OutOfQuota as e:
            print(f"[autopilot] {e}")
            break
        except Exception as e:
            print(f"[post] {t['topic']} skipped: {e}")

    state["daily"][today] += done
    save_json(DATA / "state.json", state)
    print(f"[autopilot] finished: {done} post(s) this run, {state['daily'][today]} today")
    if done == 0 and not any(os.getenv(p.get("key_env", "LLM_API_KEY")) for p in cfg["llm"].get("providers", [{}])):
        raise MissingKey("No AI key found. Add the LLM_API_KEY secret in GitHub: Settings > Secrets and variables > Actions.")


if __name__ == "__main__":
    main()
