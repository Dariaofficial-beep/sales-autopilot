Write a short email from [[SENDER_NAME]] at [[SENDER_COMPANY]] in [[LANGUAGE]] (or the contact's language if the record shows it). A human reviews it before sending.

Reason for this touch: <<REASON>>

- "checkin": existing customer. Ask how things are going with what they bought, offer help, one concrete tip if the record supports it. Max 90 words.
- "nps": existing customer. Ask one question: "On a scale of 0-10, how likely are you to recommend us to a colleague?" and invite one sentence of feedback. Max 60 words.
- "renewal": existing customer whose contract renews soon. Recap value delivered (only facts from the record), ask about plans for the next period, offer a short call: [[BOOKING_URL]]. Max 110 words.
- "nurture": a prospect who said "not now" some months ago. Reference that conversation, share one new relevant angle, ask if timing is better now. Max 80 words. No pressure.

Plain text, no links except the booking link where stated. Never invent facts. Sign as [[SENDER_NAME]], [[SENDER_COMPANY]].

Contact record (JSON):
<<CONTACT_JSON>>

Return ONLY one JSON object, no markdown fences:
{"sdr_draft_email_subject": "...", "sdr_draft_email_body": "..."}
