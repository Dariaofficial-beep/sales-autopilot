# Connect any system or website

Українською: [integrations.uk.md](integrations.uk.md)

Every business uses different tools. Sales Autopilot connects to them in four ways. Pick the first one that fits.

| Way | When | Scenario |
| --- | --- | --- |
| 1. Native Make app | The tool has an app in Make (2,500+: Pipedrive, Notion, Airtable, Google Sheets, Stripe, Typeform, Shopify, Slack, Teams, WhatsApp Business, Zoom...) | add a module to any scenario |
| 2. Integration hub (inbound) | The tool can send a webhook, or you can put Zapier / n8n / a script in between | **18** |
| 3. Email bridge | The platform has no API, but emails you about new clients and messages (Contra, Upwork, Fiverr, Malt, Freelancer, marketplaces) | **19** |
| 4. Outbound events | Another system must know when a contact books a meeting, becomes a customer or asks for erasure | **20** |

The golden rule does not change: no integration sends emails or messages to prospects. Leads that come in go through the same dossier, draft and approval flow.

## 1. Native Make apps

Open any scenario in Make, click **+** after a module and search for the app. Examples:

- New row in Google Sheets or Airtable → call the hub (way 2) or copy scenario 00.
- Deal won (scenario 10) → create a project in Notion, ClickUp or Asana.
- Payment in Stripe → `deal_stage` event to the hub (example below).

## 2. Integration hub (scenario 18)

One webhook, protected by a secret key, that understands six events.

**Setup**

1. `start.py` creates the key and saves it in `config/settings.yaml` as `integrations.inbound_key`. Rebuild and import `18-integration-hub.json`.
2. In Make, click the webhook module and copy its URL.
3. Give the URL and the key only to server-side tools (Zapier, n8n, Make, your backend). **Never put the key in website JavaScript**: anyone could read it. For a website form, send the form to Tally, Typeform, Webflow or your backend first, and let it call the hub.

Wrong key → HTTP 401 and nothing happens. Right key → HTTP 200 `{"ok": true}`.

**Events**

| event | What happens |
| --- | --- |
| `lead` | New email: suppression check, then a contact with status `new`, source `integration`, and a Telegram alert. Known email: a note on the timeline. |
| `note` | A note on the contact's timeline (text prefixed with `source`). |
| `call_notes` | Saved to `Call notes`, status `Call done`: scenario 07 writes the summary and recap draft. Use it with dialers and meeting recorders (Aircall, Fireflies, tl;dv, Zoom). |
| `deal` | A deal linked to the contact, in `deal.stage` or your first stage, plus a Telegram alert. |
| `deal_stage` | Moves the deal `deal.id` to `deal.stage` (for example: invoice paid → won, which starts onboarding). |
| `status` | Sets `sdr_status` to one of `do_not_contact`, `customer`, `meeting_booked`, `gdpr_request`, `not_interested`, `nurture`. Opt-outs also go to the suppression list. |

**Payload**

```json
{
  "key": "your-inbound-key",
  "event": "lead",
  "source": "website form",
  "contact": {
    "email": "anna@company.eu", "first_name": "Anna", "last_name": "Novak",
    "company": "Company", "title": "Head of Sales", "phone": "", "website": "company.eu",
    "linkedin_url": "", "sms_consent": false, "lawful_basis": "consent"
  },
  "text": "Wants a demo next week",
  "deal": {"name": "", "amount": "", "stage": "", "id": ""},
  "status": ""
}
```

Only `key`, `event` and what the event needs are required. Use `lawful_basis: consent` when the person filled in a form themselves.

**Test it**

```bash
curl -X POST "YOUR_WEBHOOK_URL" -H "Content-Type: application/json" \
  -d '{"key":"YOUR_KEY","event":"lead","source":"test","contact":{"email":"test@example.com","first_name":"Test"}}'
```

**Recipes**

- **Website form (Tally, Typeform, Webflow, WordPress):** form webhook → Zapier or n8n → hub with `event: lead`, `lawful_basis: consent`. Or use the form's native Make app and copy scenario 00.
- **Calendly alternatives (Cal.com, SavvyCal, HubSpot Meetings):** `event: status`, `status: meeting_booked`.
- **Stripe, Paddle, invoice tools:** payment succeeded → `event: deal_stage` with your won stage id.
- **Dialer or call recorder:** call ended → `event: call_notes` with the transcript summary in `text`.
- **Your own unsubscribe page or customer portal:** `event: status`, `status: do_not_contact`.
- **Another CRM (Pipedrive, Salesforce, Zoho):** use their Make app to read changes and call the hub, or replace the HubSpot modules (see CONTRIBUTING.md).

## 3. Email bridge (scenario 19): Contra and other platforms without an API

Contra, Upwork, Fiverr, Malt and similar marketplaces do not let other tools read your inbox on the platform, and their terms forbid scraping or bots. But they email you about every new inquiry and message. Scenario 19 reads those emails:

1. Gmail finds new emails from the domains in `integrations.email_bridge_senders`.
2. Claude sorts them: new inquiry, message, or other (newsletters, payouts: ignored).
3. A new inquiry becomes a HubSpot deal (and a contact if the email shows the client's address), with budget, deadline and a summary.
4. Telegram shows the summary, the best matching offer, the next step and **a reply draft to paste into the platform**, with the link.

You still answer inside the platform. That keeps you within its rules and protects your account.

Add any platform: put its sending domain in the list, for example `["contra.com", "upwork.com", "clutch.co", "designrush.com"]`, and rebuild. Make sure the platform's notifications reach the Gmail connected in Make (forward them if needed).

## 4. Outbound events (scenario 20)

Every 15 minutes the scenario looks for contacts whose status changed to one of your events and sends each status once per contact (the field `Last status sent to other systems` prevents duplicates).

```yaml
integrations:
  outbound:
    - name: "Team chat"
      url: "https://hooks.slack.com/services/..."
      format: "slack"       # {"text": "..."} for Slack, Teams workflows, Discord (/slack URL), Google Chat
      events: ["meeting_booked", "customer", "gdpr_request"]
    - name: "Backend"
      url: "https://your-n8n-or-zapier-or-app/webhook"
      format: "json"
      events: ["customer"]
```

The `json` format sends `{"event": "status_changed", "status": "...", "contact_id": "...", "hubspot_url": "...", "contact": {...}}`. Point it at Zapier, n8n, Make, Google Apps Script (to write a Google Sheets row) or your own app.

Leave `outbound` empty to skip scenario 20.

## Security checklist

- Keys of services live only in Make connections. The hub key lives only in your local `config/settings.yaml` (git-ignored) and in the tools that call the hub.
- Rotate the hub key if it leaks: change it, rebuild, re-import scenario 18, update the callers.
- Send personal data only to systems you list in your privacy notice and that have a DPA (see [compliance.md](compliance.md)).
