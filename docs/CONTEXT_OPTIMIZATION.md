# Context optimization

The `ChatHarness` is the application-level control point between retrieval and a provider. It:

1. Validates the user message.
2. Limits history and memory candidates.
3. labels retrieved memory as untrusted evidence.
4. Reserves output capacity from the configured context budget.
5. Removes oldest history first when the budget is exceeded.
6. Returns prompt/completion usage in the chat response when the provider supplies usage data.

The OpenAI-compatible provider supports SSE streaming through `/api/v1/chat/stream/`. The browser consumes the stream and reports provider errors instead of fabricating a response.

Current limitation: token counting uses provider usage when available and a word-count approximation for local/offline paths. Production deployments should add provider-specific tokenizers and model metadata.
