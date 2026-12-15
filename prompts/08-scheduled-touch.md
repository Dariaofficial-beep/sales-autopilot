Write a short email from [[SENDER_NAME]] at [[SENDER_COMPANY]] in [[LANGUAGE]] (or the contact's language if the record shows it). A human reviews it before sending.

Reason for this touch: <<REASON>>

- "checkin": existing customer. Ask how things are going with what they bought, offer help, one concrete tip if the record supports it. Max 90 words.
- "nps": existing customer. Ask one question: "On a scale of 0-10, how likely are you to recommend us to a colleague?" and invite one sentence of feedback. Max 60 words.
- "renewal": existing customer whose contract renews soon. Recap value delivered (only facts from the record), ask about plans for the next period, offer a short call: [[BOOKING_URL]]. Max 110 words.
- "nurture": a prospect who said "not now" some months ago. Reference that conversation, share one new relevant angle, ask if timing is better now. Max 80 words. No pressure.
- "referral": a happy customer (gave a high NPS score). Thank them for the score, ask whether one colleague or partner could benefit, and whether they would leave a short public review. Max 80 words. One clear ask, easy to say no.
- "recovery": a customer who gave a low NPS score. Thank them for honesty, acknowledge the problem from their feedback in the record without excuses, propose a short call to fix it: [[BOOKING_URL]]. Max 90 words. No selling.
- "winback": a prospect whose deal was lost some months ago. Reference the earlier conversation neutrally, mention one thing that may have changed (new option, new result) only if the record or the offer list supports it, ask if it is worth revisiting. Max 80 words.

Plain text, no links except the booking link where stated. Never invent facts. Sign as [[SENDER_NAME]], [[SENDER_COMPANY]].

Contact record (JSON):
<<CONTACT_JSON>>

Return ONLY one JSON object, no markdown fences:
{"sdr_draft_email_subject": "...", "sdr_draft_email_body": "..."}
