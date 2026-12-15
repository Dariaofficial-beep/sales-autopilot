# Contributing

[Українська версія](CONTRIBUTING.uk.md)

Thanks for helping. A few rules keep this template safe to use:

1. **Human approval stays.** PRs that send messages without an explicit approval step will not be merged.
2. **No LinkedIn automation or scraping.** Manual workflows and official integrations only.
3. **No secrets, no real people.** Use example data. `tests/test_build.py` checks for key-like strings.
4. **Blueprints are generated.** Change `tools/build_blueprints.py` or `prompts/`, then run
   `python tools/build_blueprints.py --example` and commit the regenerated files.
5. **Two languages.** Every document has an English and a Ukrainian version (`*.md` and `*.uk.md`); Telegram texts are written in both through `M(cfg, en, uk)`. A test fails if a document exists in one language only.
6. Run `python tests/test_build.py` before opening a PR.

Ideas welcome: Pipedrive / Attio versions, Outlook sender, n8n workflows, more interface languages, A/B testing of subjects.
