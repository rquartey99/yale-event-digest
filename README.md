# Yale Event Digest

A daily email of **new** events from the Yale SOM and YaleConnect calendars, ranked by
how well they match your interests. Each event comes with a one-sentence summary, why
it scored the way it did, whether food is provided, and an RSVP link. Top picks get a
reminder a few days before they happen, so you don't forget to RSVP.
Recurring events (a club's weekly meeting posted for the whole semester) show up once,
with a note of how many dates there are, instead of filling your inbox.

It runs on GitHub Actions every morning, so your computer doesn't need to be on.
A free scheduler (cron-job.org) makes sure it arrives on time.

```
Fetch calendars → Keep only new events → Claude ranks them → Email
```

**Cost:** GitHub Actions is free for this. Ranking uses Claude Haiku through the
Anthropic API; expect a few cents a month (you prepay credit, $5 lasts a long time).

---

## Setup (about 30 minutes)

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

### 7. Make it arrive on time (recommended, 10 minutes)
The digest is already scheduled on GitHub, but GitHub treats scheduled runs as low priority
and can start them **hours** late, sometimes not until the middle of the night. A free outside
scheduler fixes this by starting the run at exactly the time you choose.

**a. Create a GitHub token that can only start runs**
1. Go to [github.com/settings/personal-access-tokens/new](https://github.com/settings/personal-access-tokens/new).
2. **Token name:** `cron trigger`. **Expiration:** 1 year.
3. **Repository access:** *Only select repositories* → your copy of this repo.
4. **Permissions → Repository permissions → Actions:** *Read and write*. Leave everything else alone.
5. Click **Generate token** and copy it (starts with `github_pat_`).

This token can only start and view workflow runs on your one repo. It can't read your code,
profile or secrets.

**b. Schedule it on cron-job.org**
1. Make a free account at [cron-job.org](https://cron-job.org) and click **Create cronjob**.
2. **Title:** anything (e.g. `Yale Event Digest 7:30am`).
3. **URL** (put in your GitHub username and repo name):
   ```
   https://api.github.com/repos/YOUR-USERNAME/YOUR-REPO/actions/workflows/digest.yml/dispatches
   ```
4. **Schedule:** every day at 7:30 (or whenever you like), time zone **America/New_York**.
   This handles daylight saving automatically.
5. On the **Advanced** tab:
   - **Request method:** `POST`
   - **Headers:** click **Add header** three times and fill in:

     | Key | Value |
     |---|---|
     | `Authorization` | `Bearer ` followed by your token (one space after `Bearer`) |
     | `Accept` | `application/vnd.github+json` |
     | `Content-Type` | `application/json` |

   - **Request body:** `{"ref":"main","inputs":{"test_email":"false"}}`
6. Save, then click **Test run**. A response of **204** means it worked; you'll see a new run
   in your repo's **Actions** tab. (401/403 = token or header problem; 404 = wrong URL.)
7. Under **Notifications**, turn on emails for failed runs so you'll know if the token expires.

You only ever get one digest a day. GitHub's own schedule stays on as a backup (9:15am Eastern),
but if the digest already went out that day it does nothing. If GitHub starts it very late
(outside 6am–1pm Eastern) it also skips, rather than emailing you at 1am.

### 8. Done
From now on you'll get your digest every morning. (Skipped step 7? GitHub's schedule aims for
9:15am Eastern, but it's often hours late, and very late runs skip until the next day.)

**Your first real run:** the Yale SOM calendar sends every event currently listed, once, ranked,
so expect one long email. YaleConnect quietly records what's already there (it has 1,000+ events)
and only emails events posted after that. You can change this in `config.toml`.

---

## Customizing

| To... | Edit |
|---|---|
| Change what ranks high or low | `profile.md` |
| Turn a calendar on or off, or change first-run behavior | `config.toml` |
| Change the time it runs | your job's schedule on cron-job.org (the backup is the `cron` line in `.github/workflows/digest.yml`, in UTC) |
| Run it right now | **Actions → Daily event digest → Run workflow** |

**Not at SOM?** Set `enabled = false` for the Yale SOM calendar in `config.toml`. Any other
CampusGroups calendar with a public `/rss_events` feed can be added the same way.

## How it works

| File | What it does |
|---|---|
| `fetch_events.py` | Downloads each calendar's public RSS feed and turns it into a list of events |
| `seen_store.py` | Remembers which events you've already been sent, and their scores for reminders (`seen_events.json`, saved back to your repo after each run) |
| `rank.py` | Sends new events to Claude with your profile; gets back a score, summary and reason for each |
| `emailer.py` | Formats the email and sends it through Gmail |
| `digest.py` | Runs all of the above in order |

**Running it on your own computer instead:** install Python, run `pip install -r requirements.txt`,
set the four values above as environment variables, and run `python digest.py`
(or `python digest.py --preview` to see the email in your browser without sending it).
