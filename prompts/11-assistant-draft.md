Write an email from [[SENDER_NAME]] at [[SENDER_COMPANY]] following this instruction from the salesperson:

<<INSTRUCTION>>

Use the contact's language if the record shows it, else [[LANGUAGE]]. Plain text, max 150 words, no invented facts. Sign as [[SENDER_NAME]], [[SENDER_COMPANY]].

## Company knowledge (FAQ, objections, case studies, competitors). Use it; never contradict it; never go beyond it on prices or promises

[[KNOWLEDGE]]

Contact record (JSON):
<<CONTACT_JSON>>

Return ONLY one JSON object, no markdown fences:
{"sdr_draft_email_subject": "...", "sdr_draft_email_body": "..."}
