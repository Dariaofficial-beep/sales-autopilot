# Sales Autopilot

**An open-source, human-in-the-loop sales system for the full cycle: from finding a prospect to onboarding and renewing a customer.**
Built on Make.com, HubSpot, Apollo, Claude, Gmail, Calendly and Telegram. AI does the research, the drafts and the bookkeeping. A salesperson approves every message. Designed for B2B in the EU (GDPR built in).

[![Tests](https://github.com/Dariaofficial-beep/sales-autopilot/actions/workflows/tests.yml/badge.svg)](https://github.com/Dariaofficial-beep/sales-autopilot/actions/workflows/tests.yml) ![License: MIT](https://img.shields.io/badge/license-MIT-green) ![Make.com](https://img.shields.io/badge/Make.com-24%20scenarios-6d00cc) ![GDPR](https://img.shields.io/badge/GDPR-built%20in-blue) ![Languages](https://img.shields.io/badge/lang-EN%20%7C%20UK-yellow)

**[Українська версія](README.uk.md)** · [Beginner guide](docs/beginner-guide.md) · [Setup](docs/setup.md) · [Integrations](docs/integrations.md) · [GDPR](docs/compliance.md) · [Changelog](CHANGELOG.md)

```mermaid
flowchart LR
    subgraph Prospecting
      A[01 Apollo search] --> N[(New lead)]
      W[00 Webhook: forms,<br/>Sales Navigator, events] --> N
      N --> E[02 Enrich + AI dossier<br/>score, offer, drafts]
    end
    E --> R{{Salesperson reviews<br/>and approves}}
    R -- Approved --> S[03 Send<br/>caps, window, GDPR footer]
    S --> F[04 Follow-ups]
    F --> R
    S --> I[05 Inbox: classify reply,<br/>draft answer]
    I --> R
    I -- interested --> D[(Deal)]
    I -- stop / GDPR --> G[12 Suppress / erase]
    D --> M[06 Meeting booked:<br/>pre-call brief]
    M --> C[07 After call:<br/>summary, next steps, email]
    C --> R
    D --> P[09 Proposal draft]
    D --> X[08 Stalled deals]
    D -- won --> O[10 Onboarding]
    O --> T[11 Check-ins, NPS,<br/>renewal, nurture]
    T --> R
    B[13 Telegram assistant<br/>14 Morning brief] -.-> R
    H[18 Integration hub<br/>19 Contra, Upwork...] --> N
    D -.-> Z[20 Slack, Teams, Sheets]
```

## The one rule

**Nothing leaves your mailbox unless a person set the contact's `SDR status` to `Approved`.** Every scenario that writes text only prepares a draft and pings you. Only scenario `03` sends, and a test fails the build if any other scenario gets a send module.

## Why it is different

- **Approve from your phone in one tap.** Every draft arrives in Telegram with the full text and buttons: ✅ Approve, ❌ Reject, ✍️ Rewrite (the AI writes a sharper version), HubSpot. No CRM tab needed for 90% of the day.
- **It knows your business.** `config/knowledge.yaml` holds your FAQ, objection answers, case studies, competitors and policies. Replies, briefs, proposals and deal coaching use it and never go beyond it.
- **Multi-threading built in.** For strong leads it finds 2-3 more decision makers in the same company (B2B deals are decided by a committee, not one person).
- **A coach for stuck deals.** Instead of a list of stalled deals you get, per deal, the risk, the best next step and a ready nudge email.
- **Revenue after the sale.** Promoters (NPS 9-10) get a referral and review ask; detractors (NPS 0-6) trigger a churn alert and a recovery draft; lost deals come back as win-back drafts after 4 months.
- **It protects your domain.** Bounces are caught and excluded, and sending pauses by itself when bounces pile up.
- **It learns every week.** A Monday report shows the funnel, what works and what doesn't, and three experiments to run next.
- **Speed to lead.** Inbound leads who asked to be contacted trigger an instant 🔥 alert.
- **Connects to anything.** A secured webhook hub for websites, Zapier, n8n, Stripe, dialers; an email bridge for platforms without an API such as Contra and Upwork (AI reads their notifications and drafts your reply); status events out to Slack, Teams, Sheets or any webhook. See [docs/integrations.md](docs/integrations.md).
- **Talk to it.** `note Anna: <call notes>` turns notes into a summary, next steps and a recap email; `pipeline` reviews your deals; `today` plans your day.

## What it does, stage by stage

| Stage | Automated | You do |
| --- | --- | --- |
| **Prospecting** | ICP search in Apollo (0 credits), dedup against HubSpot, suppression-list check, verified email, website read, AI dossier: who they are, likely pain, which of *your* offers fits, score 1-10 | Tune the ICP and offers; add leads from Sales Navigator by hand |
| **First contact** | Email, SMS (consent only) and LinkedIn-note drafts; sending inside daily caps, random pauses, work hours; Art. 14 privacy footer; follow-up drafts on day 3 and 7 | Edit and approve each message; send LinkedIn notes yourself |
| **Conversations** | Every reply classified (interested, not now, no, stop, GDPR, support, out of office); answer drafted with your booking link; sequence stopped; deal created for a first "interested"; "not now" scheduled for nurture in 90 days | Approve the answer |
| **Meetings** | Calendly booking upserts the contact, logs the meeting, writes a pre-call brief (who, why they booked, pain, 5 discovery questions, objections, call goal) | Take the call, paste notes into `Call notes`, set `Call done` |
| **After the call** | BANT summary, next steps, recap email draft | Approve the recap |
| **Deals** | AI coach for deals quiet for 14 days: risk, next step, nudge email draft; proposal draft from the call summary and your offer list (prices only from your list) | Move stages, set `Proposal status = Requested`, edit and send the proposal |
| **Won** | Welcome email draft with your onboarding steps, contact marked as customer, kick-off task, first check-in scheduled | Approve, run the kick-off |
| **Post-sale** | Check-in and NPS drafts every 90 days, NPS score saved from replies, referral ask for promoters, churn alert and recovery draft for detractors, renewal draft 60 days before `Renewal date`, nurture for "not now", win-back for lost deals | Approve |
| **Growth engine** | Buying committee search for strong leads, bounce protection with auto-pause, weekly report with experiments, instant inbound alerts | Run the experiments |
| **Other systems** | Leads, notes, call notes, deals and statuses in from any tool; platform inquiries (Contra, Upwork...) become deals with a reply draft; status changes out to your team tools | Paste platform replies; connect your tools once |
| **GDPR** | Opt-outs and erasures go to a hashed suppression list; HubSpot GDPR delete on `Erase confirmed`; weekly retention review | Verify requests, answer within one month, decide on retention |
| **Assistant** | Telegram bot: one-tap Approve / Reject / Rewrite under every draft; `find`, `draft`, `note`, `today`, `pipeline`; morning brief at 08:30 with the top 3 actions | Talk to it |

## Scenarios

| # | Name | Runs |
| --- | --- | --- |
| 00 | Manual lead intake (webhook) | instantly |
| 01 | Find leads in Apollo | daily |
| 02 | Enrich, AI dossier and drafts | every 15 min |
| 03 | **Send approved emails** (the only sender) | every 15 min, weekdays 9-18 |
| 04 | Draft follow-ups | daily |
| 05 | Inbox: classify replies and draft answers | every 15 min |
| 06 | Meeting booked: CRM + pre-call brief | instantly (Calendly webhook) |
| 07 | After the call: summary, next steps, follow-up | every 15 min |
| 08 | AI deal coach for stalled deals | daily |
| 09 | Proposal draft | every 15 min |
| 10 / 10b | Deal won: onboarding / lost deal: schedule win-back | hourly / daily |
| 11 / 11b | Check-ins, NPS, renewals, nurture / renewal radar | daily |
| 12 / 12b | GDPR erase / weekly retention review | hourly / weekly |
| 13 | Telegram assistant and one-tap approvals | instantly |
| 14 | Morning brief | daily |
| 15 | Buying committee: colleagues of strong leads | daily |
| 16 | Deliverability: catch bounced emails | every 15 min |
| 17 | Weekly report and what to improve | Mondays |
| 18 | Integration hub: any system in (secured webhook) | instantly |
| 19 | Email bridge for platforms without an API (Contra, Upwork, Fiverr, Malt...) | every 15 min |
| 20 | Send events to other systems (Slack, Teams, Sheets, any webhook) | every 15 min |

You can run only the parts you need: `package: starter` builds up to 15 scenarios (`00`-`05`, `12`, `12b`, `13`, `14`, `16`-`20`). Scenarios 19 and 20 are built only when you configure them.

## The review screen is HubSpot

All state lives in contact and deal properties (contact group **SDR Autopilot**, deal group **Sales Autopilot**), so the salesperson works in one place. Key fields:

- `SDR status`: new, draft ready, approved, sent, in conversation, meeting booked, call done, customer, nurture, not interested, do not contact, GDPR request, retention review, erase confirmed and a few more.
- `Draft email subject / body`: what will be sent. Edit freely before approving.
- `AI lead score`, `AI dossier`, `AI pain hypothesis`, `AI suggested offer`, `AI pre-call brief`, `Call notes`, `AI call summary (BANT)`, `Next steps`, `GDPR lawful basis`.
- Deals: `Proposal status`, `Proposal draft`, `Renewal date`.

## Easiest start (no coding)

1. Install [Python](https://www.python.org/downloads/) (Windows: tick "Add python.exe to PATH").
2. Download this project: **Code > Download ZIP**, unzip.
3. Double-click **`start.bat`** (Windows) or **`start.command`** (Mac) and answer the questions, in English or Ukrainian.
4. Follow your personal checklist in **`MY-NEXT-STEPS.md`**.

Step by step with screenshots-level detail: [docs/beginner-guide.md](docs/beginner-guide.md). Choose the **Starter** package (up to 15 scenarios: search, first contact, replies, GDPR, assistant with one-tap approvals, bounce protection, weekly report, connections to other systems) and add the full cycle later.

## Two languages

The whole project is in English and Ukrainian: docs (`*.md` / `*.uk.md`), the setup wizard, Telegram alerts and AI notes (`ui_language: en | uk`), HubSpot field names (`setup_hubspot.py --lang uk`). Emails to prospects are written in whatever language you set in `sender.language`. The AI prompts stay in English on purpose: models follow English instructions most reliably.

## Quick start (manual)

1. `pip install pyyaml`
2. Copy `config/*.example.yaml` to `config/*.yaml` and fill in: sender, legal details, ICP, **your real offers**.
3. `python tools/build_blueprints.py` builds your blueprints into `make/blueprints-local/` (git-ignored). It refuses to build while example legal data or `REPLACE` placeholders remain.
4. `HUBSPOT_TOKEN=... python tools/setup_hubspot.py` creates the contact and deal fields.
5. In Make: create a data store `suppression`, import the blueprints, pick connections, set schedules from `schedules.json`.
6. Warm up the sending mailbox for two weeks before turning on scenario `03`.

Full walkthrough: [docs/setup.md](docs/setup.md). EU rules and deliverability: [docs/compliance.md](docs/compliance.md).

## What you need

| Service | Plan | Used for |
| --- | --- | --- |
| [Make.com](https://www.make.com) | paid plan (15-minute schedules), EU zone recommended | orchestration |
| [HubSpot](https://www.hubspot.com) | any plan with custom properties; EU data centre recommended | CRM and review screen |
| [Anthropic API](https://console.anthropic.com) | pay as you go | dossiers, drafts, classification, briefs |
| [Apollo.io](https://www.apollo.io) | paid plan with API access (master key) | search (0 credits) and enrichment |
| Google Workspace mailbox on a **separate sending domain** | | sending and reading replies |
| Telegram bot | free | alerts and assistant |
| [Calendly](https://calendly.com) (optional) | a plan with webhooks | meeting bookings |
| Twilio (optional) | pay as you go | SMS to consenting contacts |
| LinkedIn Sales Navigator (optional) | any | manual prospecting only |

## Safety rails

- Approval gate on every message, enforced by a test.
- Daily cap per mailbox counted from HubSpot, per-run cap, random 1-4 minute pauses, weekday send window.
- Verified emails only; leads below `min_score` are disqualified.
- GDPR Art. 14 notice in every cold email, opt-out handling, hashed suppression list, erasure, retention review.
- SMS only with recorded consent.
- No LinkedIn automation or scraping.
- The AI may only offer what is in `offers.yaml` and only quote prices and results you wrote there.
- No secrets in the repo: keys live in Make connections; a test fails on key-like strings.

## Customizing

- Message style and rules: `prompts/*.md` (plain Markdown), then rebuild.
- Targeting: `config/icp.yaml` (any [Apollo People Search](https://docs.apollo.io/reference/people-api-search) filter).
- Offers, prices, proof points: `config/offers.yaml`.
- What the AI may say about your company (FAQ, objections, cases, competitors, policies): `config/knowledge.yaml` (copy from `knowledge.example.yaml`).
- Who else to reach in a strong account: `committee_titles` in `config/icp.yaml`.
- Other systems and platforms: `integrations` in `config/settings.yaml`, recipes in [docs/integrations.md](docs/integrations.md).
- Limits, lifecycle timings, onboarding steps, schedule: `config/settings.yaml`.

## Contributing

Issues and PRs welcome: Pipedrive / Attio versions, Outlook sender, n8n workflows, more languages. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
