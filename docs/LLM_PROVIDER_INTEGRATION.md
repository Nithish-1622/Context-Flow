# LLM provider integration

Provider adapters implement a common `generate(messages)` contract and return normalized content, model, provider, and usage metadata.

Supported adapters:

- Groq through its OpenAI-compatible endpoint.
- OpenAI-compatible API.
- Anthropic Claude.
- Google Gemini.
- Local OpenAI-compatible runtimes such as Ollama.

Provider credentials are environment-only. The browser sends a provider name, never an API key. Missing credentials and provider failures return explicit errors. Groq/OpenAI-compatible streaming is available through the SSE endpoint; adapters without a stream implementation return a clear error.
