# Deliverability and compliance

This is practical guidance, not legal advice. Rules differ by country; check the law of every country you send to.

## Email deliverability

Google's [email sender guidelines](https://support.google.com/mail/answer/81126) require every sender to have SPF or DKIM, valid DNS, TLS, and a spam rate below 0.3% in Postmaster Tools (Google recommends staying under 0.1%). Senders of 5,000+ messages a day also need DMARC, aligned From domains and one-click unsubscribe.

The template's defaults are far below those volumes:

| Setting | Default | Why |
| --- | --- | --- |
| Separate sending domain | required | protects your main domain's reputation |
| Warm-up | 2 weeks, 0 cold emails | new mailboxes have no reputation |
| `emails_per_day` | 20 | start at 10, raise by about 5 a week to 30-40 if bounces stay under 2% and no spam complaints |
| `emails_per_run` + random delay | 3 per 15 min, 1-4 min apart | avoids bursts that look automated |
| Send window | weekdays 09:00-18:00 | normal human sending pattern |
| Plain text, no links, no tracking pixels | enforced by the prompt | tracking and links are common spam signals |
| Verified emails only | enforced in scenario `02` | bounces hurt reputation fastest |

More volume = more mailboxes and domains, not more email per mailbox.

## Laws on unsolicited messages

- **Ukraine.** Article 10 of the Law "On Electronic Commerce" allows commercial electronic messages only with the recipient's consent, or without it if the recipient can easily opt out of further messages ([text](https://zakon.rada.gov.ua/laws/show/675-19#Text)). Every email here has an opt-out line and every opt-out reply sets `Do not contact`.
- **EU / UK (GDPR, ePrivacy, PECR).** B2B email to a corporate address is often possible on legitimate interest if it is relevant to the person's role and offers an easy opt-out; rules for sole traders and some countries (for example Germany) are stricter. Keep a legitimate-interest assessment and honor data subject requests.
- **SMS.** Unsolicited marketing SMS generally needs prior consent in the EU and UK, and in the US is governed by the TCPA. That is why scenario `03` sends SMS only when `SMS consent` is ticked, and only with the first email.
- **US (CAN-SPAM).** Truthful headers and subject, a physical postal address, a working opt-out honored within 10 business days. Add your address to `email_footer` if you email US recipients.

## Data you store

- The system stores business contact data and AI-written notes in your HubSpot. Delete a contact on request; HubSpot's GDPR delete removes it everywhere.
- Prompts tell Claude to use only facts from Apollo and the company website. Review dossiers before relying on them.
- Never put sensitive personal data (health, politics, religion) into prompts or properties.

## LinkedIn

LinkedIn's User Agreement prohibits scraping and automated activity through third-party bots. This template does not touch LinkedIn: no scraping, no automated invites or messages. See [sales-navigator.md](sales-navigator.md).
