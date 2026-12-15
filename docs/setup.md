# Setup guide

[Українська версія](setup.uk.md). New to this? Start with [beginner-guide.md](beginner-guide.md).

Plan about three hours for the full cycle (one hour for prospecting only), then two weeks of mailbox warm-up before the first cold email. Read [compliance.md](compliance.md) first: in the EU you need a lawful basis, a privacy notice and the right target countries before anything goes out.

## 1. Sending domain and mailbox (start this first)

1. Buy a second domain close to your brand (for example `getacme.com` if you are `acme.com`). Never send cold email from your main domain.
2. Create a Google Workspace mailbox on it, for example `alex@getacme.com`.
3. In the domain's DNS add SPF, DKIM (Google Admin > Apps > Gmail > Authenticate email) and a DMARC record such as `v=DMARC1; p=none; rua=mailto:you@yourdomain.com`.
4. Redirect the new domain's website to your main site.
5. Warm up for 2 weeks: send real emails to people you know, reply to threads, subscribe to a few newsletters. Keep scenario `03` off until then.
6. Register the domain in [Google Postmaster Tools](https://postmaster.google.com) to watch your spam rate.

## 2. HubSpot

1. Settings > Integrations > Private Apps > Create a private app. Scopes:
   `crm.objects.contacts.read`, `crm.objects.contacts.write`, `crm.schemas.contacts.read`, `crm.schemas.contacts.write`,
   `crm.objects.deals.read`, `crm.objects.deals.write`, `crm.schemas.deals.read`, `crm.schemas.deals.write`.
   If you can choose, put the account in HubSpot's EU data centre.
2. Create the fields:
   ```bash
   pip install pyyaml
   HUBSPOT_TOKEN=pat-... python tools/setup_hubspot.py            # add --lang uk for Ukrainian field names
   ```
   The script only adds properties, never deletes, and is safe to re-run. If a property fails, check the token scopes and your plan's custom property limit.
3. Make reviewing comfortable:
   - Contacts > Customize the record sidebar > add the **SDR Autopilot** group.
   - Create a saved view "To review" with filter `SDR status is Draft ready`, columns: name, company, AI lead score, AI suggested offer.
   - Deals > Customize the record sidebar > add the **Sales Autopilot** group (Proposal status, Proposal draft, Renewal date).
   - Note the internal IDs of your deal pipeline, the first stage and the won and lost stages (Settings > Objects > Deals > Pipelines) for `settings.yaml`.
4. Note your portal ID (top right avatar menu) for `config/settings.yaml`.
5. In Make you will connect HubSpot with OAuth (the HubSpot CRM app); the private app token above is only for the setup script.

## 3. Config

**Easiest:** run the setup wizard and answer the questions: `python start.py` (or double-click `start.bat` on Windows, `start.command` on Mac). It writes the three files, builds your blueprints and writes `MY-NEXT-STEPS.md`. New to all this? Read [beginner-guide.md](beginner-guide.md) first.

By hand:

```bash
cp config/settings.example.yaml config/settings.yaml
cp config/icp.example.yaml config/icp.yaml
cp config/offers.example.yaml config/offers.yaml
```

- `settings.yaml`: package (`starter` or `full`), `ui_language` (`en` or `uk`: language of Telegram alerts and AI notes), sender, booking link, **legal block** (company name, address, privacy notice URL: these go into the GDPR footer of every cold email), HubSpot portal and pipeline IDs, Telegram chat ID, limits, lifecycle timings, onboarding steps.
- `icp.yaml`: Apollo filters. Test them in the Apollo UI first, then copy the same filters.
- `knowledge.yaml` (optional, strongly recommended): copy `knowledge.example.yaml`; your FAQ, objection answers, case studies, competitors and policies. Replies, briefs, proposals and deal coaching use only what is written here.
- `icp.yaml` also holds `committee_titles`: the roles scenario `15` looks for in the companies of your strongest leads.
- `offers.yaml`: your real services. Replace every `REPLACE` value with a real, provable result or delete the line. The build refuses to run while placeholders remain.

Then build:

```bash
python tools/build_blueprints.py
```

## 4. Connections in Make

Create these connections once (Make > Connections > Add):

| App in Make | How |
| --- | --- |
| HubSpot CRM | OAuth sign-in |
| Apollo | API key: Apollo > Settings > Integrations > API, create a **master** key |
| Anthropic Claude | API key from console.anthropic.com |
| Gmail (Google) | sign in with the **sending** mailbox |
| Telegram Bot | bot token from @BotFather; send the bot one message so it can write to you |
| Twilio (optional) | Account SID and auth token |

Also create a **data store** (Make > Data stores > Add): name `suppression`, data structure with two text fields `reason` and `date`. It holds SHA-256 hashes of people who opted out or were erased, never readable emails.

## 5. Import the scenarios

For each file in `make/blueprints-local/`:

1. Make > Scenarios > Create a new scenario > `...` menu > **Import Blueprint** > choose the file.
2. Click each module with a red badge and pick your connection.
   Modules with a data store (in `00`, `01`, `02`, `05`, `12`): pick the `suppression` data store.
3. Scenario `00`: click the webhook module > Add > copy the URL. That is your "add a lead" endpoint.
4. Scenario `05`: in the Gmail module pick the INBOX folder.
5. Scenario `06`: click the webhook module > Add > copy the URL, then create a Calendly webhook subscription for `invitee.created` pointing to it (Calendly > Integrations > Webhooks, or the Calendly API). Calendly webhooks need a paid Calendly plan.
6. Scenario `13`: the Telegram trigger takes over the bot's updates. Use the same bot as for alerts; it only answers the chat ID from `settings.yaml`. It also handles the ✅ / ❌ / ✍️ buttons under every draft, so keep it on.
   Scenario `16`: pick the same Gmail connection as in `05` (it reads delivery failure notices).
7. Run once with **Run once** to let Make learn the data structures (the JSON parse modules need one real run).
8. Set the schedule from `schedules.json` in the same folder and switch the scenario on.

Turn them on in this order, checking results in HubSpot after each:

1. Prospecting: `01` > `02` > (review a few drafts) > `05` > `03` > `04`, plus `12`, `12b` and `16` from day one.
2. Assistant and learning: `13`, `14`, `17`.
3. Meetings and deals: `06`, `07`, `08`, `09`, `15`.
4. Post-sale: `10`, `10b`, `11`, `11b`.

## 6. Daily routine

**Morning.** At 08:30 the Telegram brief lists the three most important actions: replies to answer, today's meetings, drafts waiting, stalled deals, open GDPR requests.

**Reviewing a draft** (any kind: first email, follow-up, reply, recap, welcome, check-in, deal nudge):
1. Telegram sends the full draft with buttons: ✅ Approve, ❌ Reject, ✍️ Rewrite, HubSpot.
2. One tap is enough. To edit the text yourself, open HubSpot, change `Draft email subject` and `Draft email body`, set `SDR status` to **Approved**.
4. Within 15 minutes, in the send window, the email goes out and is logged on the contact. The status moves on by itself: `Sent` for cold emails, `In conversation` or `Customer` for the rest.

**After a call.** Tell the bot `note <name>: <your notes>`, or paste the notes into `Call notes` and set `SDR status` to **Call done**. A summary, next steps and a recap email draft follow.

**Proposal.** On the deal, set `Proposal status` to **Requested**. The draft appears in `Proposal draft`. Edit it, send it yourself, set `Proposal status` to **Sent**.

**Won.** Move the deal to your won stage. A welcome email draft and a kick-off task appear, check-ins and NPS are scheduled automatically.

**Renewals.** Set `Renewal date` on the deal; a renewal draft comes 60 days before.

**GDPR request.** Telegram tells you. Verify who is asking, answer within one month. For deletion set `SDR status` to **Erase confirmed**; scenario `12` erases the contact and keeps only a hash.

**Stalled deals.** Every morning up to 5 deals quiet for 14+ days get a coaching message: risk, next step and a nudge email with buttons.

**After NPS.** A 9-10 score schedules a referral and review ask; 0-6 sends you a churn alert at once and a recovery draft the next morning.

**Mondays.** The weekly report: funnel numbers, what works, what does not, three experiments. Change `offers.yaml`, `icp.yaml` or the prompts accordingly and rebuild.

**Assistant commands** (Telegram, your chat only): `find <name or company>`, `draft <name>: <what to write>`, `note <name>: <call notes>`, `approve <HubSpot ID>`, `today`, `pipeline`, `help`. Free text works too.

**LinkedIn.** Copy `Draft LinkedIn note` and send the invitation yourself.

## Adding leads by hand

Post JSON to the scenario `00` webhook:

```bash
curl -X POST "$MAKE_WEBHOOK_URL" -H "Content-Type: application/json" -d '{
  "first_name": "Jane", "last_name": "Doe", "company": "Example Ltd",
  "website": "example.com", "title": "COO",
  "linkedin_url": "https://www.linkedin.com/in/janedoe",
  "email": "", "phone": "", "sms_consent": "false", "source": "sales_navigator",
  "lawful_basis": "legitimate_interest"
}'
```

Any form tool (Tally, Typeform, Google Forms via Make) can post to the same URL. For a form where people ask to be contacted, send `"lawful_basis": "consent"` and, if they ticked it, `"sms_consent": "true"`. Emails on the suppression list are skipped.

## Tuning

| Symptom | Change |
| --- | --- |
| Drafts too long or too salesy | edit `prompts/01-dossier-and-drafts.md`, rebuild, re-import scenario `02` |
| Too many weak leads | tighten `icp.yaml`, raise `min_score` |
| Apollo credits run out | lower `enrich_per_run` |
| Bounce rate above 2% | stop scenario `03`, check that only verified emails are sent |
| Replies under 2% after 200 emails | rewrite offers and the email rules; test 2 versions |
| Reply classified wrongly | edit `prompts/03-reply-classifier.md`; the status can always be corrected by hand |
| Too many Telegram pings | lower `enrich_per_run`, raise `min_score`; the morning brief summarises the rest |

## Costs (rough)

Per enriched lead: 1 Apollo enrichment credit, one Claude call (a few cents with a Sonnet-class model), about 15 Make operations end to end. Every other draft (reply, brief, recap, check-in) is one Claude call and 5-10 operations. The 15-minute scenarios use a few operations per run even when idle; switch them to 30 or 60 minutes on small Make plans. Check the current prices of each service before you scale.
