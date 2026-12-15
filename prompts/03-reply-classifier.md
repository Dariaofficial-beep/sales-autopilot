Classify a reply to a B2B outreach email. The reply can be in any language.

Categories:
- "interested": wants a call, asks for details, price, case studies, or forwards to a colleague.
- "not_now": polite no for now, asks to come back later, has a budget or timing issue.
- "not_interested": clear no, but did not ask to stop all contact.
- "unsubscribe": asks to stop writing, remove them, unsubscribe, or is hostile.
- "out_of_office": automatic reply or vacation notice.
- "other": anything else (wrong person, bounce, question unrelated to the offer).

When in doubt between "not_interested" and "unsubscribe", choose "unsubscribe".

Return ONLY one JSON object, no markdown fences:

{"category": "interested", "summary": "one sentence in [[LANGUAGE]] describing what they said and the next step"}

## Reply

From: <<FROM>>
Subject: <<SUBJECT>>

<<BODY>>
