# Yale Event Digest

A daily email of **new** events from the Yale SOM and YaleConnect calendars, ranked by
how well they match your interests. Each event comes with a one-sentence summary, why
it scored the way it did, whether food is provided, and an RSVP link.

It runs on GitHub Actions every morning, so your computer doesn't need to be on.

```
Fetch calendars → Keep only new events → Claude ranks them → Email
```

**Cost:** GitHub Actions is free for this. Ranking uses Claude Haiku through the
Anthropic API; expect a few cents a month (you prepay credit, $5 lasts a long time).

---

## Setup (about 20 minutes)

You'll need: a GitHub account, a Gmail account to send from, and an Anthropic API key.

### 1. Make your own copy
1. On this page, click **Use this template → Create a new repository**.
2. Name it whatever you like (e.g. `my-event-digest`).
3. Choose **Private**. Your profile describes you, so keep it private.
4. Click **Create repository**.

### 2. Get an Anthropic API key
1. Go to [console.anthropic.com](https://console.anthropic.com) and sign in (this is separate from a claude.ai subscription).
2. **Settings → API Keys → Create Key**. Copy it right away; it's only shown once.
3. **Settings → Billing**: add a small amount of credit (e.g. $5).

### 3. Get a Gmail app password
This lets the digest send email from your Gmail without your real password.
1. Turn on **2-Step Verification** for your Google account if it isn't already (Google Account → Security).
2. Go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. Name it `Event Digest` and copy the 16-character password.

### 4. Add your secrets to GitHub
In **your copy** of the repository: **Settings → Secrets and variables → Actions → New repository secret**.
Add these four, one at a time:

| Name | Value |
|---|---|
| `ANTHROPIC_API_KEY` | your Anthropic key (starts with `sk-ant-`) |
| `DIGEST_FROM` | the Gmail address that sends the digest |
| `DIGEST_TO` | where you want the digest (e.g. your yale.edu address) |
| `GMAIL_APP_PASSWORD` | the 16-character app password |

Secrets are encrypted and never appear in the code or logs.

### 5. Describe yourself
Open `profile.md` in your copy, click the pencil icon to edit, replace the placeholders with
your own details, and click **Commit changes**. You can change this any time.

### 6. Send a test email
1. Go to the **Actions** tab. If asked, click **I understand my workflows, go ahead and enable them**.
2. Click **Daily event digest → Run workflow**, tick **test_email**, and click **Run workflow**.
3. In a minute or two you should get an email starting with **[TEST]**. If not, check your junk folder
   (and mark it "Not junk"), then click the run in the Actions tab to see what went wrong.

### 7. Done
From now on it runs every day at about 7:30am Eastern (8:30am during daylight saving time).

**Your first real run:** the Yale SOM calendar sends every event currently listed, once, ranked,
so expect one long email. YaleConnect quietly records what's already there (it has 1,000+ events)
and only emails events posted after that. You can change this in `config.toml`.

---

## Customizing

| To... | Edit |
|---|---|
| Change what ranks high or low | `profile.md` |
| Turn a calendar on or off, or change first-run behavior | `config.toml` |
| Change the time it runs | the `cron` line in `.github/workflows/digest.yml` (times are UTC) |
| Run it right now | **Actions → Daily event digest → Run workflow** |

**Not at SOM?** Set `enabled = false` for the Yale SOM calendar in `config.toml`. Any other
CampusGroups calendar with a public `/rss_events` feed can be added the same way.

## How it works

| File | What it does |
|---|---|
| `fetch_events.py` | Downloads each calendar's public RSS feed and turns it into a list of events |
| `seen_store.py` | Remembers which events you've already been sent (`seen_events.json`, saved back to your repo after each run) |
| `rank.py` | Sends new events to Claude with your profile; gets back a score, summary and reason for each |
| `emailer.py` | Formats the email and sends it through Gmail |
| `digest.py` | Runs all of the above in order |

**Running it on your own computer instead:** install Python, run `pip install -r requirements.txt`,
set the four values above as environment variables, and run `python digest.py`
(or `python digest.py --preview` to see the email in your browser without sending it).
