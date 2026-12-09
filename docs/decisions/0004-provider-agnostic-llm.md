# 0004: LLM provider chosen by environment variable

**Status:** Accepted

**Context.** The organisers allow any model, keys may come from different accounts, and cost or rate limits may force a switch during the event.

**Decision.** `LLM_PROVIDER` (`anthropic` or `openai`) and an optional `LLM_MODEL` select the model; the key is read from `<PROVIDER>_API_KEY`. Agents call the model through this configuration (`app/core/config.py`) rather than importing a provider SDK directly.

**Consequences.**
- Switching provider is a configuration change, not a code change.
- `/health` reports the provider, the model and whether a key is set, never the key itself.
- Prompt caching and token accounting must be written against a small common interface.
