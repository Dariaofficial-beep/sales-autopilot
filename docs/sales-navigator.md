# Using LinkedIn Sales Navigator safely

[Українська версія](sales-navigator.uk.md)

LinkedIn has no open API for searching people, and third-party bots and scrapers are the most common reason accounts get restricted. So Sales Navigator stays a manual, high-precision source, and the template prepares everything around it.

## Workflow

1. Build saved searches and Lead Lists in Sales Navigator (role, seniority, company size, "changed jobs in last 90 days", "posted in last 30 days").
2. Get the lead into HubSpot with one of these:
   - **Official CRM Sync** (Sales Navigator Advanced Plus + HubSpot Sales Hub Professional or Enterprise): saved leads sync to HubSpot. Set `SDR status = New` on them with a HubSpot list or workflow, and scenario `02` picks them up. [HubSpot guide](https://knowledge.hubspot.com/integrations/connect-hubspot-and-linkedin-crm-sync).
   - **Apollo Chrome extension**: save the profile to Apollo, then push it to HubSpot, or copy the details.
   - **Webhook**: send name, company, website and LinkedIn URL to scenario `00` (see [setup.md](setup.md#adding-leads-by-hand)).
3. Scenario `02` enriches the lead and writes `Draft LinkedIn note` next to the email draft.
4. You send the connection request yourself, with the note. Keep it to about 15-20 a day, well under LinkedIn's weekly invitation limit.

## What this template will never do

- Log in to LinkedIn on your behalf
- Scrape profiles or search results
- Send invitations, messages or InMails automatically
