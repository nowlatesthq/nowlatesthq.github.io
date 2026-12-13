"""Writes articles with any OpenAI-compatible AI API (free Gemini key by default)."""
import json, os, random, re, time
import requests
from .util import clean_html, word_count

STYLES = [
    "crisp newsroom explainer, short punchy paragraphs",
    "warm conversational tone, like a knowledgeable friend catching the reader up",
    "storyteller style: open with a vivid scene drawn from the facts, then explain",
    "analytical tone: what happened, why it matters, what to watch next",
]

RULES = """Rules you must follow:
- Use ONLY facts found in the research notes. Never invent quotes, numbers, dates, names, deaths or events.
- If something is unclear or unconfirmed, say so plainly ("details are still emerging").
- Do not copy sentences from the notes; write everything in fresh words.
- Never mention being an AI, never say "in this article", no filler like "in today's fast-paced world".
- Vary sentence length. Sound like an experienced human editor. American English.
- Allowed HTML only: <p> <h2> <h3> <ul> <ol> <li> <strong> <em> <blockquote>. No <h1>, no images, no links."""


class OutOfQuota(RuntimeError):
    """Every AI model/provider is used up (or broken) for now. The run stops politely and tries again next hour."""


class MissingKey(OutOfQuota):
    """No AI key configured at all - shown as a red X in GitHub so you notice."""


_EXHAUSTED = set()     # models that hit their limit during this run
_LAST_CALL = [0.0]


def _providers(llm):
    if llm.get("providers"):
        return llm["providers"]
    return [{"name": "default", "base_url": llm["base_url"], "key_env": "LLM_API_KEY", "models": llm["models"]}]


def chat(cfg, messages):
    llm = cfg["llm"]
    last, any_key = "no AI provider configured", False
    for prov in _providers(llm):
        key = os.getenv(prov.get("key_env", "LLM_API_KEY"), "").strip()
        if not key:
            continue
        any_key = True
        url = prov["base_url"].rstrip("/") + "/chat/completions"
        for model in prov["models"]:
            tag = f"{prov['name']}/{model}"
            if tag in _EXHAUSTED:
                continue
            for attempt in range(2):
                try:
                    gap = llm.get("min_seconds_between_calls", 13) - (time.time() - _LAST_CALL[0])
                    if gap > 0:                       # stay under free per-minute limits
                        time.sleep(gap)
                    body = {"model": model, "messages": messages, "response_format": {"type": "json_object"}}
                    if prov.get("temperature") is not None:   # newer Gemini models reject temperature
                        body["temperature"] = prov["temperature"]
                    _LAST_CALL[0] = time.time()
                    r = requests.post(url, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=180)
                    if r.status_code == 400 and "response_format" in r.text:   # model rejects JSON mode
                        body.pop("response_format")
                        r = requests.post(url, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=180)
                    if r.status_code == 429:
                        last = f"{tag}: limit reached"
                        if attempt == 0 and "day" not in r.text.lower():
                            time.sleep(25)            # per-minute limit: wait once
                            continue
                        _EXHAUSTED.add(tag)           # daily limit: skip this model for the rest of the run
                        break
                    if r.status_code >= 500:
                        last = f"{tag}: HTTP {r.status_code}"
                        time.sleep(10)
                        continue
                    if r.status_code >= 400:          # bad model name / bad key -> skip it
                        last = f"{tag}: HTTP {r.status_code} {r.text[:200]}"
                        _EXHAUSTED.add(tag)
                        break
                    return _json(r.json()["choices"][0]["message"]["content"])
                except (requests.RequestException, ValueError, KeyError, IndexError) as e:
                    last = f"{tag}: {e}"
                    time.sleep(3)
            print(f"[llm] {last} -> trying next model")
    if not any_key:
        raise MissingKey("No AI key found. Add the LLM_API_KEY secret in GitHub (Settings > Secrets > Actions).")
    if all(f"{p['name']}/{m}" in _EXHAUSTED for p in _providers(llm) if os.getenv(p.get("key_env", "LLM_API_KEY"))
           for m in p["models"]):
        raise OutOfQuota(f"All AI models are at their free limit for now ({last}). Will retry next run.")
    raise RuntimeError(last)


def _json(text):
    text = re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M)
    return json.loads(text[text.find("{"): text.rfind("}") + 1])


def _notes(trend, wiki):
    lines = []
    for n in trend.get("news", [])[:6]:
        lines.append(f"- [{n['source']}] {n['title']}. {n['snippet']}")
    if wiki:
        lines.append(f"\nBackground (Wikipedia: {wiki['title']} - {wiki['description']}):\n{wiki['extract']}")
    return "\n".join(lines) or "(no notes)"


def _shape(cfg, data, min_words=None):
    cats = cfg["categories"]
    data["body_html"] = clean_html(data.get("body_html", ""))
    data["title"] = re.sub(r"\s+", " ", data.get("title", "")).strip()[:90]
    data["meta_description"] = data.get("meta_description", "")[:160]
    if data.get("category") not in cats:
        data["category"] = "Viral"
    data["tags"] = [str(t).lower().strip() for t in data.get("tags", [])][:8]
    data["faq"] = [f for f in data.get("faq", []) if f.get("q") and f.get("a")][:8]
    data["secondary_keywords"] = [str(k).lower() for k in data.get("secondary_keywords", [])][:15]
    data["key_points"] = [str(k) for k in data.get("key_points", [])][:5]
    bad = re.search(r"as an ai|language model|i cannot|in this article", data["body_html"], re.I)
    if bad or word_count(data["body_html"]) < (min_words or cfg["writing"]["min_words"]) * 0.75 or not data["title"]:
        raise ValueError(f"quality check failed ({word_count(data['body_html'])} words)")
    return data


SCHEMA = """Return JSON with exactly these keys:
{"title": "SEO headline under 65 characters with the main keyword near the start",
 "meta_description": "140-155 character search snippet that makes people click",
 "focus_keyword": "main search phrase",
 "category": "one of: %s",
 "tags": ["4-7 lowercase tags"],
 "key_points": ["3-5 one-line takeaways"],
 "body_html": "the article HTML",
 "secondary_keywords": ["the related searches you actually covered in the text"],
 "faq": [{"q": "question people google", "a": "2-3 sentence answer"}]}"""


def _kw_block(kw, faq="4-6"):
    if not kw or not (kw.get("keywords") or kw.get("questions")):
        return ""
    return f"""
SEO keyword plan (real Google searches about this topic):
- Related searches: {', '.join(kw.get('keywords', []))}
- Questions people ask: {' | '.join(kw.get('questions', []))}
How to use them:
- Put the main keyword in the title, the first sentence and at least one <h2>.
- Work as many related searches as possible into headings and paragraphs, naturally, ONLY where the research notes support them.
- Make the FAQ {faq} of the "questions people ask" that the notes can answer (use the question wording almost exactly). Skip any you cannot answer from the notes.
- Never stuff keywords, never list keywords, never invent facts just to cover a keyword."""


def write_trend_post(cfg, trend, wiki, kw=None):
    words = random.randint(cfg["writing"]["min_words"], cfg["writing"]["max_words"])
    prompt = f"""Write a news-feature article about the trending topic "{trend['topic']}".
It is trending right now on Google in: {', '.join(trend['geos'])} (about {trend['traffic']:,}+ searches).

Research notes:
{_notes(trend, wiki)}

Style: {random.choice(STYLES)}. Length: about {words} words.
Structure of body_html:
1. A strong hook paragraph (no heading) that tells the reader immediately what happened.
2. <h2> what happened - the full story so far.
3. <h2> who/what this is - background, what they are known for, key history.
4. <h2> why everyone is searching for it right now.
5. <h2> what happens next / what to watch.
Headings must read naturally and include keyword variations people search.
{_kw_block(kw, cfg['writing'].get('faq_count', '4-6'))}

{SCHEMA % ', '.join(cfg['categories'])}"""
    sysmsg = f"You are a senior features editor at {cfg['site']['name']}, a trending-news site.\n{RULES}"
    return _shape(cfg, chat(cfg, [{"role": "system", "content": sysmsg}, {"role": "user", "content": prompt}]))


def write_guide_post(cfg, topic, products, wiki, kw=None):
    words = random.randint(cfg["writing"]["min_words"] + 150, cfg["writing"]["max_words"] + 300)
    plist = "\n".join(f"- {p['product_name']} ({p['store']}) {p.get('price_note','')}" for p in products) or "(none)"
    prompt = f"""Write a helpful buying guide titled around "{topic}".
Products the site recommends (mention them by name where they fit, but do NOT invent prices, specs or test results):
{plist}

Background notes:
{wiki['extract'] if wiki else '(none)'}

Length: about {words} words. Structure: hook paragraph; <h2> what to look for (practical buying criteria);
<h2> our picks (one <h3> per product with who it suits); <h2> mistakes to avoid; <h2> final verdict.
Tell readers to check the current price and specs on the store page.
{_kw_block(kw, cfg['writing'].get('faq_count', '4-6'))}

{SCHEMA % ', '.join(cfg['categories'])}"""
    sysmsg = f"You are the reviews editor at {cfg['site']['name']}.\n{RULES}"
    data = _shape(cfg, chat(cfg, [{"role": "system", "content": sysmsg}, {"role": "user", "content": prompt}]))
    data["category"] = "Deals"
    return data


def write_update(cfg, post, trend):
    prompt = f"""The topic "{post['title']}" is trending again. Here are the newest notes:
{_notes(trend, None)}

Write a short "latest update" (120-220 words) covering only what is NEW compared to this existing summary:
{'; '.join(post.get('key_points', []))}

Return JSON: {{"update_html": "<p>...</p> paragraphs only", "new_key_point": "one line"}}"""
    sysmsg = f"You are the news editor at {cfg['site']['name']}.\n{RULES}"
    data = chat(cfg, [{"role": "system", "content": sysmsg}, {"role": "user", "content": prompt}])
    data["update_html"] = clean_html(data.get("update_html", ""))
    if word_count(data["update_html"]) < 60:
        raise ValueError("update too short")
    return data


def write_followup(cfg, question, trend, wiki, parent_title):
    """A short focused page answering ONE search question (e.g. 'X net worth'). Returns None if the facts can't answer it."""
    prompt = f"""People are searching: "{question}"
This relates to the trending story: "{parent_title}".

Research notes:
{_notes(trend, wiki)}

If the notes do NOT contain a clear factual answer to the search, return exactly {{"skip": true}}.
Otherwise write a focused answer page of about 350-500 words: the direct answer in the first two sentences,
then <h2> sections with context and background. Use the search phrase in the title and first sentence.

{SCHEMA % ', '.join(cfg['categories'])}"""
    sysmsg = f"You are a search-focused editor at {cfg['site']['name']}.\n{RULES}"
    data = chat(cfg, [{"role": "system", "content": sysmsg}, {"role": "user", "content": prompt}])
    if data.get("skip"):
        return None
    return _shape(cfg, data, min_words=300)
