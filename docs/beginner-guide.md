# Beginner guide

Everything in plain words, no programming. If you have never used Make, HubSpot or a command line, start here.

[Українська версія](beginner-guide.uk.md)

## What this system is, in short

It finds potential customers, researches them and writes draft emails. **You only read, edit and press "approve".** Nothing is sent without your approval.

Here is how it works:

| What | Where | Why |
| --- | --- | --- |
| **HubSpot** | free CRM | where you see all contacts and drafts, and approve emails |
| **Make.com** | automation service | the engine: runs every step on a schedule |
| **Apollo** | company contact database | where leads and their work emails come from |
| **Claude** | AI | writes dossiers and drafts |
| **Gmail** | your mailbox on a separate domain | sends the emails |
| **Telegram** | bot | alerts, morning brief, assistant |

## What you need and what it costs

| Service | Price (rough, check the website) |
| --- | --- |
| HubSpot | the free plan works |
| Make.com | paid plan from ~$10/month (to run every 15 minutes) |
| Apollo | paid plan with API access |
| Claude (console.anthropic.com) | pay as you go: a few cents per lead |
| Google Workspace + a separate domain | ~$6-8/month + ~$10/year for the domain |
| Telegram | free |
| Python (runs the setup wizard) | free |

## Step 0. Install Python (once, 5 minutes)

1. Go to [python.org/downloads](https://www.python.org/downloads/) and click the big yellow Download button.
2. **Windows:** run the file and **tick "Add python.exe to PATH"** at the bottom of the first window, then Install Now.
3. **Mac:** open the file and click Continue until it is done.

## Step 1. Download the project

1. On the project's GitHub page click the green **Code** button, then **Download ZIP**.
2. Unzip it into a folder you can find, for example Documents.

## Step 2. Run the setup wizard

- **Windows:** double-click `start.bat`.
- **Mac:** double-click `start.command`. If the Mac warns about an unidentified developer: right-click the file > Open > Open.

The wizard asks for your language first, then these questions in order:

1. **Package:** Starter (search, first email, replies, assistant with approve buttons, bounce protection, weekly report) or Full cycle. Start with Starter; you can add the rest any time.
2. **About you:** name, company, language of the emails.
3. **Legal details:** company name, address, privacy notice link. Required in the EU: they go into the signature of every first email.
4. **HubSpot ID and Telegram ID:** see below where to find them.
5. **Who you are looking for:** job titles, countries, company size.
6. **What you sell:** 1-3 services. Only true facts: the AI will quote them.

At the end the wizard builds your scenarios and writes **MY-NEXT-STEPS.md**: your personal checklist. Open it in any text editor.

Made a mistake? Run the wizard again; your previous answers are filled in.

### Where to find the numbers

- **HubSpot account ID:** in HubSpot click your avatar top right; the account number is shown there.
- **Telegram chat ID:** in Telegram open **@userinfobot** and press Start. It replies with your Id.
- **HubSpot token** (the wizard asks at the end, to create the fields): HubSpot > Settings (gear) > Integrations > Private Apps > Create a private app. On the Scopes tab turn on `crm.schemas.contacts.read`, `crm.schemas.contacts.write`, `crm.schemas.deals.read`, `crm.schemas.deals.write`. Create it and copy the token. It is not saved anywhere.

## Step 3. Sending mailbox (start today)

A new mailbox needs 2 weeks of warm-up, or your emails land in spam.

1. Buy a domain similar to your main one, for example `getbrand.com` for `brand.com`.
2. Set up Google Workspace on it and create a mailbox.
3. Set up SPF, DKIM and DMARC: Google Workspace shows the steps in its admin console, and [setup.md](setup.md) has them too.
4. For two weeks just use the mailbox normally with people you know.

## Step 4. Make.com

The most clicks, but you do it once.

1. **Connections:** Make > Connections > Add: HubSpot CRM, Apollo, Anthropic Claude, Gmail (the sending mailbox), Telegram Bot. Make tells you what to enter for each.
2. **Suppression store:** Make > Data stores > Add. Name `suppression`. Data structure: Add > two fields `reason` and `date`, type Text.
3. **Scenarios:** for each file in the `make/blueprints-local` folder:
   - Scenarios > Create a new scenario > the three dots at the bottom > **Import Blueprint** > pick the file;
   - click each module with a red badge and choose your connection;
   - press **Run once** once;
   - switch on the schedule (times are in `schedules.json`).

Turn them on in the order from MY-NEXT-STEPS.md. **Only turn on scenario 03 (sending) after the 2-week warm-up.**

## Your daily routine (10-20 minutes)

1. At 08:30 the morning brief arrives in Telegram: the three main things for today.
2. Every draft arrives in Telegram with the full text and four buttons:
   - **✅ Approve**: it goes out in the next send window;
   - **❌ Reject**: nothing is sent;
   - **✍️ Rewrite**: the AI writes a sharper version and sends it back with the same buttons;
   - **HubSpot**: opens the contact if you want to edit the text yourself, then set the status to **Approved** there.
3. Within 15 minutes, during working hours, approved emails go out and are logged in HubSpot.

You can also just write to the bot:
- `find Anna Smith`: what we know about her;
- `draft Anna: thank her for the call and send the terms`: an email draft;
- `today`: what to do today;
- `note Anna: wants a pilot in March, budget approved, decision by CFO`: saves your call notes and prepares a summary, next steps and a recap email;
- `pipeline`: your open deals and which ones to push this week.

**Make the AI smarter about your business:** copy `config/knowledge.example.yaml` to `config/knowledge.yaml`, write your FAQ, answers to typical objections and real cases, and run the wizard again.

## FAQ

**Can it send anything without me?** No. Only scenario 03 sends, and only to contacts with status Approved. An automated test checks this.

**Will I get banned?** It sends few emails (10 a day by default), with pauses, in working hours, to verified addresses only. It never touches LinkedIn.

**What about GDPR?** Every first email has a notice in the signature: who you are, where the data came from, how to opt out. Opt-outs are handled automatically, erasure on your command. Read [compliance.md](compliance.md) before you start: some countries (for example Germany and Poland) require consent even for B2B cold email.

**Something fails in Make.** Open the scenario > History: Make shows which module failed and why. Usually a connection is not selected or Run once was skipped.

**I want a different writing style.** Edit the files in `prompts/` in any text editor, run the wizard again and re-import the changed scenario.

**Stuck?** Open an issue on the project's GitHub page (Issues > New issue). Describe the step where you stopped, but never paste keys, tokens or personal data.

**I get clients on Contra, Upwork or my website. Can the system see them?**
Yes. The wizard asks which platforms you use: scenario 19 reads their notification emails, creates a deal and sends you a reply draft to paste into the platform. Website forms, Zapier, n8n, Stripe and other tools connect through scenario 18. Recipes: [integrations.md](integrations.md).
