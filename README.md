# SDR Autopilot

**An open-source, human-in-the-loop AI SDR built on Make.com, Apollo, Claude and HubSpot.**
It finds prospects, enriches them, writes a research dossier and first-touch drafts, and sends only what you approved, inside safe daily limits.

[Українська версія](README.uk.md)

```mermaid
flowchart LR
    A[Apollo search<br/>daily, 0 credits] --> H1[(HubSpot<br/>status: New)]
    M[Manual / Sales Navigator<br/>webhook] --> H1
    H1 --> E[Apollo enrich<br/>+ company website]
    E --> C[Claude<br/>dossier, score, drafts]
    C --> R{{You review & edit<br/>in HubSpot}}
    R -- Approved --> S[Send email<br/>daily cap, random delays]
    R -- Approved + consent --> SMS[Send SMS]
    S --> F[Follow-ups<br/>day 3 and 7, also reviewed]
    S --> Rep[Replies classified<br/>by Claude]
    Rep --> D[(Deal / Nurture /<br/>Do not contact)]
```

## Why this exists

Most "AI SDR" tools either spray thousands of generic emails (and burn your domain) or automate LinkedIn with bots (and get your account restricted). This template does the boring 80% automatically and keeps a human on the 20% that matters: **nothing is sent until you set a contact to `Approved`.**

| Automated | Stays manual, on purpose |
| --- | --- |
| Daily prospect search by your ICP (Apollo) | Approving and editing every first message |
| Deduplication against HubSpot | LinkedIn connection requests and InMails |
| Email lookup, verification check, company data | Deciding which leads get SMS (consent required) |
| AI dossier: who they are, likely pain, which offer fits, score 1-10 | Calls and meetings |
| Drafts: email, SMS, LinkedIn note | |
| Sending inside daily caps, random delays, work hours only | |
| Follow-up drafts, reply classification, deals for interested replies | |
| Telegram alerts when something needs you | |

## What's in the repo

```
config/         settings, ICP and offer catalog (copy *.example.yaml -> *.yaml)
prompts/        the three Claude prompts, plain Markdown, easy to tune
make/blueprints importable Make.com scenarios (built from config + prompts)
hubspot/        the custom contact properties the system uses
tools/          build_blueprints.py, setup_hubspot.py
docs/           setup guide, deliverability & compliance, Sales Navigator workflow
tests/          sanity checks (modules, placeholders, no secrets)
```

| Scenario | Runs | Does |
| --- | --- | --- |
| `00` Manual lead intake | webhook | Add a lead from anywhere (Sales Navigator, events, referrals) |
| `01` Find leads | daily 08:00 | Apollo People Search by ICP, creates new HubSpot contacts |
| `02` Enrich + dossier | every 15 min | Apollo enrichment, website text, Claude dossier and drafts, Telegram alert |
| `03` Send approved | every 15 min, Mon-Fri 9-18 | Sends approved emails (and SMS with consent), logs to HubSpot |
| `04` Follow-ups | daily 09:00 | Drafts follow-up 1 and 2 for review |
| `05` Replies | every 15 min | Classifies replies, updates status, creates deals, stops sequences |

## Quick start

1. `pip install pyyaml`
2. Copy the three files in `config/` from `*.example.yaml` to `*.yaml` and fill them in (sender, ICP, **your real offers**).
3. `python tools/build_blueprints.py` builds your personalized blueprints in `make/blueprints-local/` (git-ignored, so your details never get committed).
4. `HUBSPOT_TOKEN=... python tools/setup_hubspot.py` creates the HubSpot fields.
5. Import each blueprint in Make, pick your connections, set the schedule from `schedules.json` in that folder.
6. Warm up your sending mailbox for two weeks before turning on scenario `03`.

The full walkthrough, with every click, is in [docs/setup.md](docs/setup.md).

## What you need

| Service | Plan | Used for |
| --- | --- | --- |
| [Make.com](https://www.make.com) | any paid plan (scenarios run every 15 min) | orchestration |
| [Apollo.io](https://www.apollo.io) | paid plan with API access, master API key | search (0 credits) and enrichment (credits) |
| [Anthropic API](https://console.anthropic.com) | pay as you go | dossier, drafts, reply classification |
| [HubSpot](https://www.hubspot.com) | any plan that allows custom contact properties | CRM and review screen |
| Google Workspace mailbox on a **separate sending domain** | | sending and reading replies |
| Telegram bot (optional) | free | alerts |
| Twilio (optional) | pay as you go | SMS to consenting contacts |
| LinkedIn Sales Navigator (optional) | Core for manual search; Advanced Plus for the official HubSpot sync | manual prospecting |

## Safety rails built in

- **Approval gate.** Only contacts with `SDR status = Approved` are ever sent anything.
- **Hard daily cap** per mailbox, counted from HubSpot, plus a per-run cap and random 1-4 minute pauses.
- **Send window**: weekdays, working hours only.
- **Verified emails only**: Apollo `email_status = verified`, everything else becomes `No verified email`.
- **Score threshold**: leads below `min_score` are marked `Disqualified` and never alerted.
- **Opt-out everywhere**: footer in every email, STOP in every SMS, "unsubscribe" replies set `Do not contact`.
- **No LinkedIn automation.** No scraping, no auto-invites. See [why](docs/sales-navigator.md).
- **No secrets in the repo.** Keys live only in your Make connections; tests fail if a key-like string is committed.

Read [docs/compliance.md](docs/compliance.md) before your first send. It is not legal advice.

## Customizing

- Tone, length and structure of messages: edit `prompts/*.md`, rebuild.
- Who to target: `config/icp.yaml` (any [Apollo People Search](https://docs.apollo.io/reference/people-api-search) filter).
- What to offer: `config/offers.yaml`. Claude must pick from this list and cannot invent offers.
- Limits and schedule: `config/settings.yaml`.

## Contributing

Issues and PRs are welcome: new CRMs (Pipedrive, Attio), other senders (Outlook, Instantly), n8n versions of the scenarios, more languages. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
