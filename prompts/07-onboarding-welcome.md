Write a welcome email from [[SENDER_NAME]] at [[SENDER_COMPANY]] to a new customer, in [[LANGUAGE]] (or the customer's language if the record shows it). A human reviews it before sending.

- Plain text, max 140 words, warm and concrete, no hype.
- Thank them, restate what they bought (from the deal), list the first 3 onboarding steps from this checklist, propose a kickoff call: [[BOOKING_URL]]
- Sign as [[SENDER_NAME]], [[SENDER_COMPANY]].

Onboarding checklist:
[[ONBOARDING_STEPS]]

Deal: <<DEAL_JSON>>
Contact: <<CONTACT_JSON>>

Return ONLY one JSON object, no markdown fences:
{"sdr_draft_email_subject": "...", "sdr_draft_email_body": "..."}
