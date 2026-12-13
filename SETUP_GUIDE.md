# TheBuzzTrend + NowLatestHQ: Complete Setup Guide
*For Windows beginners. About 30 minutes per site. Total cost: only the domains.*

| | **TheBuzzTrend** (careful) | **NowLatestHQ** (aggressive) |
|---|---|---|
| Zip file | `thebuzztrend.zip` | `nowlatesthq.zip` |
| Colour | Red | Blue |
| Countries | 7: US, IN, CA, AU, UK, SG, MY | 17 (adds NZ, PH, IE, ZA, NG, KE, PK, AE, HK, GH) |
| Posts | 1–2 per hour, random breaks, max 20/day | 2–3 every hour, max 40/day + follow-up pages |
| Storage | about 700 MB/year | about 1.5 GB/year |

**After setup, both run 100% by themselves, every hour, with your laptop off. You never need to approve anything.**

---

## PART A — Get your free keys (10 min, do once)

### A1. Gemini key (the AI writer, required)
1. Go to **aistudio.google.com** and sign in with Google.
2. Click **Get API key → Create API key → "Create API key in new project"**.
3. Copy the key into Notepad and label it **"TheBuzzTrend Gemini"**.
4. Click **Create API key → new project** again and label this second key **"NowLatestHQ Gemini"**.
   *(Free limits count per project, so each site gets its own daily allowance this way.)*

### A2. Groq key (backup AI, strongly recommended)
1. Go to **console.groq.com**, sign up free (no card needed).
2. Click **API Keys → Create API Key**, copy it, and label it **"Groq"**.
   When Gemini's free limit runs out for the day, the site switches to Groq automatically.
   *(If you can, make a second Groq account with another email for NowLatestHQ, so the two sites don't share one limit.)*

---

## PART B — Set up TheBuzzTrend (15 min)

### B1. Create a GitHub account
- Go to **github.com → Sign up**. **Choose your username carefully**: until you connect a domain, your site lives at `https://USERNAME.github.io`.

### B2. Create the repository
1. Click **+** (top right) → **New repository**.
2. Repository name: **exactly** `USERNAME.github.io` (your real username, e.g. `deeptrends.github.io`).
3. Select **Public** (needed for free hosting and free unlimited running; your keys stay secret).
4. Click **Create repository**.

### B3. Upload the files
1. On your PC, right-click `thebuzztrend.zip` → **Extract All**.
2. Open the extracted `trendsite` folder. You should see: `.github`, `content`, `data`, `engine`, `static`, `templates`, `affiliates.csv`, `config.yaml`, `requirements.txt`, `SETUP_GUIDE.md`.
3. On GitHub, click the link **"uploading an existing file"**.
4. Select **everything inside** the `trendsite` folder (Ctrl+A) and drag it onto the GitHub page. Wait for the upload to finish.
5. Click **Commit changes**.
6. **Check:** you must see a `.github` folder in the repo's file list. If it's missing:
   **Add file → Create new file** → in the name box type `.github/workflows/autopilot.yml` → open that file on your PC with Notepad, copy all of it, paste → **Commit changes**.

### B4. Edit your settings
1. In the repo, click `config.yaml` → the ✏️ pencil icon.
2. Change these lines:
   ```yaml
   name: "TheBuzzTrend"
   url: "https://USERNAME.github.io"     # switch to https://thebuzztrend.com in Part D, once DNS is live
   contact_email: "your@email.com"
   ```
3. Click **Commit changes**.

### B5. Add your secret keys
Repo → **Settings** → left menu **Secrets and variables → Actions** → **New repository secret**:
| Name (type exactly) | Secret |
|---|---|
| `LLM_API_KEY` | your **TheBuzzTrend Gemini** key |
| `GROQ_API_KEY` | your **Groq** key |

### B6. Allow it to save posts
Repo → **Settings → Actions → General** → scroll to **Workflow permissions** → choose **Read and write permissions** → **Save**.

### B7. Turn on the website
Repo → **Settings → Pages** → under **Source**, choose **GitHub Actions**.

### B8. First run (the only click you ever need)
1. Click the **Actions** tab. If you see a yellow message, click **"I understand my workflows, go ahead and enable them"**.
2. Click **Autopilot** (left) → **Run workflow** (right) → green **Run workflow** button.
3. Wait about 3–8 minutes. **Green ✅ = working.**
4. Open `https://USERNAME.github.io`. Your first posts are live.

**Done. From now on it runs every hour by itself.** You can close everything and turn off your laptop.

---

## PART C — Set up NowLatestHQ (15 min)
GitHub gives **one** `username.github.io` site per account, so NowLatestHQ needs a **second GitHub account**.
1. Sign out of GitHub, then sign up again with a **different email** (a second Gmail works).
2. Repeat **B2 → B8** exactly, but:
   - Use the `nowlatesthq.zip` file (its folder is called `trendsite-aggressive`).
   - In `config.yaml`, set `name: "NowLatestHQ"` (or your chosen name) and that account's `url`.
   - For `LLM_API_KEY`, use your **NowLatestHQ Gemini** key. For `GROQ_API_KEY`, use the second Groq key if you made one, otherwise the same one.

---

## PART D — Connect your domain (when you buy it)
Do this for each site with its own domain.
1. **On GitHub:** edit `config.yaml`:
   ```yaml
   url: "https://yourdomain.com"
   custom_domain: "yourdomain.com"
   ```
   → **Commit changes**.
2. **At your domain seller** (Hostinger / GoDaddy / Namecheap) → **DNS settings**. Delete any existing "A" record for `@` (parking page), then add:
   | Type | Name/Host | Value |
   |---|---|---|
   | A | @ | 185.199.108.153 |
   | A | @ | 185.199.109.153 |
   | A | @ | 185.199.110.153 |
   | A | @ | 185.199.111.153 |
   | CNAME | www | USERNAME.github.io |
3. **On GitHub:** repo → **Settings → Pages → Custom domain** → type `yourdomain.com` → **Save**.
4. Wait 10 minutes to 24 hours. When the option appears, tick **Enforce HTTPS**.
5. Your site is now at `https://yourdomain.com`. All links, sitemaps and SEO tags switch automatically at the next hourly run.

You **don't need hosting** from Hostinger or GoDaddy, only the domain.

---

## PART E — Tell Google and Bing (right after the domain works)
1. **Google Search Console** (search.google.com/search-console) → **Add property → Domain** → type `yourdomain.com` → it gives you a **TXT record** → add it in your domain's DNS (Type TXT, Name @) → **Verify**.
2. Left menu **Sitemaps** → submit `sitemap.xml`, then submit `news-sitemap.xml`.
3. **URL Inspection** (top search bar) → paste your homepage → **Request indexing**.
4. **Bing Webmaster Tools** (bing.com/webmasters) → **Import from Google Search Console** (one click). Bing also gets new posts instantly through IndexNow, which is built in.

*Before you own a domain, you can still verify the github.io address: in Search Console choose **URL prefix**, then the **HTML tag** method, and paste only the `content="..."` code into `config.yaml → verification → google`.*

---

## PART F — Money
- **AdSense:** apply with **TheBuzzTrend first**, after about 3–4 weeks and 30+ posts. It's one AdSense account per person, so protect it. After approval, paste `ca-pub-XXXXXXXX` into `config.yaml → ads → adsense_client`. Ads and `ads.txt` switch on automatically. The About, Privacy, Contact and Disclaimer pages AdSense requires are already there.
- **Affiliate box:** edit `affiliates.csv` on GitHub (✏️). One product per line:
  ```
  product_name,affiliate_link,store,category,keywords,image_url,price_note,button_text
  Boat Airdopes 141,https://amzn.to/xxxx,Amazon India,Tech,earbuds;headphones;audio,,Check latest price,View on Amazon
  ```
  The box appears on any post whose title or tags contain those keywords, and every product appears on the `/deals/` page. **Delete the 3 example lines** once you add real products.

---

## PART G — Your 2-minute weekly check (optional)
- **Actions tab:** green ✅ means fine. A red ❌ now and then is normal (a busy news site, a temporary AI hiccup); the next hour retries automatically.
- **Search Console → Pages:** watch "Indexed" grow. If most pages say "Crawled – currently not indexed" after 4+ weeks, Google doesn't value them yet.

---

## What runs automatically vs. what you do
| Automatic, every hour | You (once) |
|---|---|
| Find trends in all countries | Parts A–C setup |
| Research facts (news + Wikipedia) | Buy domain + DNS (Part D) |
| Collect 18–30 real Google searches per topic | Search Console (Part E) |
| Write post + FAQ + sources | AdSense application (Part F) |
| Find a legal photo or make a cover | Add affiliate links when you have them |
| SEO tags, schema, sitemaps, RSS | |
| Publish + notify Bing | |
| Update old posts that trend again | |
| Switch AI model when a free limit runs out | |

**About free AI limits:** the free AI services cap how many articles you can write per day. When all limits are used up, the site pauses quietly and continues after the limit resets. So the real number of posts per day may be lower than the cap, especially on NowLatestHQ. Adding the Groq backup key gives you the most free posts.

---

## Troubleshooting (Actions tab → click the red ❌ run → read the red lines)
| You see | Fix |
|---|---|
| `No AI key found` | Redo B5 (secret names must be exactly `LLM_API_KEY` / `GROQ_API_KEY`) |
| `All AI models are at their free limit` | Normal. It continues automatically later. Add a Groq key if you haven't. |
| `HTTP 404` / `model not found` for every model | Google renamed models: check aistudio.google.com and update `models:` in `config.yaml` |
| `Permission denied` / `403` on push | Redo B6 (Read and write permissions) |
| Pages deploy error / "Pages not enabled" | Redo B7 (Source = GitHub Actions) |
| Error mentioning an action version (`@v4`, `@v5`) | In `.github/workflows/autopilot.yml`, change that number to the version the error message suggests |
| Site shows without colours/styles | The repo name must be exactly `USERNAME.github.io`, or connect your domain |
| No new posts for a day, but all ✅ | Normal on quiet news days or when free AI limits are used up |
