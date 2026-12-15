# EU compliance and deliverability

[Українська версія](compliance.uk.md)

This is practical guidance for running the template in the EU, not legal advice. Have a lawyer check your setup for each country you write to, and write down your decisions (see the checklist at the end).

## 1. Which law applies

| Rule | What it covers | What it means here |
| --- | --- | --- |
| **GDPR** (Regulation 2016/679) | any personal data, including work emails and names | lawful basis, transparency, rights, retention, security |
| **ePrivacy Directive 2002/58, Art. 13**, as implemented in each country | unsolicited electronic marketing (email, SMS) | some countries allow B2B cold email with an opt-out, others require **prior consent even for business addresses** |
| National unfair-competition and telecom laws | email, SMS, phone | for example Germany (UWG §7) and Poland (electronic communications law in force since Nov 2024) are strict about cold email without consent |
| UK GDPR + PECR | UK recipients | corporate subscribers may get B2B email on legitimate interest with an opt-out; sole traders are treated as individuals |

Country rules change. A maintained table: [Fieldfisher, EU e-marketing requirements](https://res.cloudinary.com/fieldfisher/image/upload/v1706627634/PDFs/EU_e-marketing_requirements_-_January_2024_lqpl6s.pdf). **Exclude from `icp.yaml` the countries where you have no basis for cold email**, or switch those countries to consent-based flows (inbound forms, events, referrals through webhook `00` with `lawful_basis: consent`).

## 2. How the template implements GDPR

| GDPR requirement | Built in |
| --- | --- |
| Lawful basis (Art. 6) | `SDR lawful basis` on every contact: `legitimate_interest` for Apollo leads, whatever the intake form says for webhook leads. Document a legitimate-interest assessment (LIA) before you start. |
| Data minimisation (Art. 5(1)(c)) | Only business data: name, role, company, work email, website. Personal emails are never requested from Apollo (`reveal_personal_emails: false`). Prompts forbid sensitive data. |
| Transparency when data was not collected from the person (Art. 14) | Every cold email carries the footer from `legal.email_footer`: who you are, your address, the source of the data, the basis, how to object and how to get the data deleted, and a link to your privacy notice. Art. 14(3)(b) requires this at the latest at the first communication. |
| Right to object to direct marketing (Art. 21) | Any "stop", "unsubscribe", "not interested, don't write" reply is classified as `unsubscribe`: status `Do not contact`, and a one-way hash of the email goes to the suppression list, so the person is never re-imported. |
| Access, rectification, erasure (Art. 15-17), answer within one month (Art. 12(3)) | Replies that mention personal data are classified as `gdpr_request` and sent to you on Telegram. You verify the request and answer it. To erase, set status `Erase confirmed`: scenario `12` adds the hash to the suppression list and calls HubSpot's GDPR delete, which removes the contact permanently. |
| Storage limitation (Art. 5(1)(e)) | Scenario `12b` runs weekly: leads never contacted after `uncontacted_days` and closed leads silent for `retention_days` go to `Retention review`. You decide: erase or keep with a reason. |
| Human oversight of automated decisions | Nothing is sent without a human setting `Approved`. The AI score only prioritises your review queue; it does not decide legal effects about anyone. |
| Processors (Art. 28) | Sign or accept the DPA of each service: HubSpot, Make, Apollo, Anthropic, Google, Telegram, Twilio. List them in your privacy notice and record of processing. |
| International transfers (Chapter V) | Several services process data outside the EU. Use their EU data residency where offered (HubSpot EU data centre, Make eu1/eu2 zone) and check each DPA's transfer mechanism. |

**Other systems (scenarios 18-20).** Leads sent to the hub need a lawful basis in the payload (`consent` for people who filled in your form). Platform inquiries (scenario 19) use `contract`: the client contacted you about a project (Art. 6(1)(b), steps before a contract at their request). Scenario 19 never writes to anyone, and replies happen inside the platform under its terms. Every system that receives contact data from scenario 20 is a processor or recipient: list it in your privacy notice and sign its DPA.

**Buying committee (scenario 15).** Colleagues found for a strong lead are new data subjects: they get their own `lawful_basis`, go through the same approval, receive the same Art. 14 footer in their first email and can object like anyone else. Keep the number per company small (the default is up to 4 per lead).

**Why a suppression list keeps a hash after erasure.** If you delete everything, the next Apollo search can import the same person again and you would write to someone who objected. Keeping the minimum needed to honour the objection is the standard approach; a SHA-256 hash of the email (and of the Apollo ID) cannot be read back as a name or address. Mention it in your privacy notice.

## 3. SMS

Marketing SMS needs **prior consent** in the EU. Scenario `03` sends SMS only when `SMS consent` is ticked, only with the first cold email, and every SMS draft ends with the opt-out text from `sender.sms_optout`. Record where and when consent was given (for example the form name and date in a note).

## 4. Email deliverability

Google's [sender guidelines](https://support.google.com/mail/answer/81126) require SPF or DKIM, valid DNS, TLS, and a spam rate below 0.3% in Postmaster Tools (aim for under 0.1%). Senders of 5,000+ messages a day also need DMARC, aligned From domains and one-click unsubscribe.

| Setting | Default | Why |
| --- | --- | --- |
| Separate sending domain | required | protects your main domain's reputation |
| Warm-up | 2 weeks, 0 cold emails | new mailboxes have no reputation |
| `emails_per_day` | 20 | start at 10, raise by about 5 a week to 30-40 if bounces stay under 2% and nobody complains |
| `emails_per_run` + random delay | 3 per 15 min, 1-4 min apart | avoids bursts that look automated |
| Send window | weekdays 09:00-18:00 | normal human sending pattern |
| Plain text, no links, no tracking pixels | enforced by the prompts | links and tracking are spam signals, and tracking pixels need consent under ePrivacy |
| Verified emails only | scenario `02` | bounces hurt reputation fastest |

More volume means more mailboxes and domains, not more email per mailbox.

## 5. LinkedIn

LinkedIn's User Agreement prohibits scraping and automated activity through third-party tools. The template never touches LinkedIn: it only writes a connection note for you to send by hand. See [sales-navigator.md](sales-navigator.md).

## 6. Your checklist before the first send

- [ ] Legitimate-interest assessment written (purpose, necessity, balancing test, opt-out)
- [ ] Countries in `icp.yaml` limited to those where B2B cold email is allowed for you
- [ ] Privacy notice published, mentions the data sources, the processors, the suppression list and retention periods
- [ ] `legal` block in `settings.yaml` filled with your real company name, address and privacy notice URL (the build refuses the example values)
- [ ] DPAs accepted for every service; EU data residency chosen where available
- [ ] Record of processing activities (Art. 30) updated
- [ ] Someone owns the Telegram alerts for `gdpr_request` and answers within one month
