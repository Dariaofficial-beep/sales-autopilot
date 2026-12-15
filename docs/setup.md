# Setup guide

Plan about two hours for setup, then two weeks of mailbox warm-up before the first cold email.

## 1. Sending domain and mailbox (start this first)

1. Buy a second domain close to your brand (for example `getacme.com` if you are `acme.com`). Never send cold email from your main domain.
2. Create a Google Workspace mailbox on it, for example `alex@getacme.com`.
3. In the domain's DNS add SPF, DKIM (Google Admin > Apps > Gmail > Authenticate email) and a DMARC record such as `v=DMARC1; p=none; rua=mailto:you@yourdomain.com`.
4. Redirect the new domain's website to your main site.
5. Warm up for 2 weeks: send real emails to people you know, reply to threads, subscribe to a few newsletters. Keep scenario `03` off until then.
6. Register the domain in [Google Postmaster Tools](https://postmaster.google.com) to watch your spam rate.

## 2. HubSpot

1. Settings > Integrations > Private Apps > Create a private app. Scopes:
   `crm.objects.contacts.read`, `crm.objects.contacts.write`, `crm.schemas.contacts.read`, `crm.schemas.contacts.write`.
2. Create the fields:
   ```bash
   pip install pyyaml
   HUBSPOT_TOKEN=pat-... python tools/setup_hubspot.py
   ```
   The script only adds properties, never deletes, and is safe to re-run. If a property fails, check the token scopes and your plan's custom property limit.
3. Make reviewing comfortable:
   - Contacts > Customize the record sidebar > add the **SDR Autopilot** group.
   - Create a saved view "To review" with filter `SDR status is Draft ready`, columns: name, company, AI lead score, AI suggested offer.
4. Note your portal ID (top right avatar menu) for `config/settings.yaml`.
5. In Make you will connect HubSpot with OAuth (the HubSpot CRM app); the private app token above is only for the setup script.

## 3. Config

```bash
cp config/settings.example.yaml config/settings.yaml
cp config/icp.example.yaml config/icp.yaml
cp config/offers.example.yaml config/offers.yaml
```

- `settings.yaml`: sender name and company, language of drafts, HubSpot portal ID, Telegram chat ID, limits.
- `icp.yaml`: Apollo filters. Test them in the Apollo UI first, then copy the same filters.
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

## 5. Import the scenarios

For each file in `make/blueprints-local/` (in order `00` to `05`):

1. Make > Scenarios > Create a new scenario > `...` menu > **Import Blueprint** > choose the file.
2. Click each module with a red badge and pick your connection.
3. Scenario `00`: click the webhook module > Add > copy the URL. That is your "add a lead" endpoint.
4. Scenario `05`: in the Gmail module pick the INBOX folder.
5. Run once with **Run once** to let Make learn the data structures (the JSON parse modules need one real run).
6. Set the schedule from `schedules.json` in the same folder and switch the scenario on.

Turn them on in this order, checking results in HubSpot after each: `01` > `02` > (review a few drafts) > `05` > `03` > `04`.

## 6. Daily routine

1. Telegram pings you: "Draft ready to review".
2. Open the HubSpot link, read the dossier, edit subject, body and SMS if needed.
3. Set `SDR status` to **Approved**, or **Rejected**.
4. Within 15 minutes, during the send window, the email goes out and is logged on the contact.
5. Follow-up drafts appear on day 3 and day 7 the same way. Replies stop the sequence automatically.
6. LinkedIn: copy `Draft LinkedIn note` and send the invitation yourself.

## Adding leads by hand

Post JSON to the scenario `00` webhook:

```bash
curl -X POST "$MAKE_WEBHOOK_URL" -H "Content-Type: application/json" -d '{
  "first_name": "Jane", "last_name": "Doe", "company": "Example Ltd",
  "website": "example.com", "title": "COO",
  "linkedin_url": "https://www.linkedin.com/in/janedoe",
  "email": "", "phone": "", "sms_consent": "false", "source": "sales_navigator"
}'
```

Any form tool (Tally, Typeform, Google Forms via Make) can post to the same URL.

## Tuning

| Symptom | Change |
| --- | --- |
| Drafts too long or too salesy | edit `prompts/01-dossier-and-drafts.md`, rebuild, re-import scenario `02` |
| Too many weak leads | tighten `icp.yaml`, raise `min_score` |
| Apollo credits run out | lower `enrich_per_run` |
| Bounce rate above 2% | stop scenario `03`, check that only verified emails are sent |
| Replies under 2% after 200 emails | rewrite offers and the email rules; test 2 versions |

## Costs (rough)

Per enriched lead: 1 Apollo enrichment credit, one Claude call (a few cents with a Sonnet-class model), about 15 Make operations end to end. Check the current prices of each service before you scale.
