import os
from dataclasses import dataclass
from openai import OpenAI


class ProviderError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProviderResponse:
    content: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int


class GroqProvider:
    """Groq adapter using its OpenAI-compatible API."""

    name = "groq"
    default_model = "openai/gpt-oss-120b"

    def __init__(self, api_key: str | None = None, model: str | None = None):
        key = api_key or os.getenv("GROQ_API_KEY")
        if not key:
            raise ProviderError("GROQ_API_KEY is not configured. Add it to backend/.env.")
        self.model = model or os.getenv("GROQ_MODEL", self.default_model)
        self.client = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1")

    def generate(self, messages: list[dict]) -> ProviderResponse:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.2,
                max_tokens=2048,
            )
        except Exception as exc:
            raise ProviderError(f"Groq request failed: {exc}") from exc
        choice = response.choices[0] if response.choices else None
        if not choice or not choice.message.content:
            raise ProviderError("Groq returned an empty response.")
        usage = response.usage
        return ProviderResponse(
            content=choice.message.content,
            provider=self.name,
            model=self.model,
            prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
            completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
        )

    def stream(self, messages: list[dict]):
        try:
            response = self.client.chat.completions.create(
                model=self.model, messages=messages, temperature=0.2, max_tokens=2048, stream=True
            )
            for chunk in response:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
        except Exception as exc:
            raise ProviderError(f"{self.name} streaming request failed: {exc}") from exc


class OpenAICompatibleProvider(GroqProvider):
    """Adapter for OpenAI-compatible endpoints, including local runtimes."""

    name = "openai"
    default_model = "gpt-4o-mini"

    def __init__(self, api_key: str | None = None, model: str | None = None, base_url: str | None = None):
        key = api_key or os.getenv("OPENAI_API_KEY")
        if not key:
            raise ProviderError("OPENAI_API_KEY is not configured. Add it to backend/.env.")
        self.model = model or os.getenv("OPENAI_MODEL", self.default_model)
        self.client = OpenAI(api_key=key, base_url=base_url or os.getenv("OPENAI_BASE_URL"))


class LocalProvider(OpenAICompatibleProvider):
    name = "local"
    default_model = "llama3.2"

    def __init__(self, model: str | None = None):
        base_url = os.getenv("LOCAL_LLM_BASE_URL", "http://localhost:11434/v1")
        self.model = model or os.getenv("LOCAL_LLM_MODEL", self.default_model)
        self.client = OpenAI(api_key=os.getenv("LOCAL_LLM_API_KEY", "local"), base_url=base_url)


class AnthropicProvider:
    name = "anthropic"
    default_model = "claude-3-5-sonnet-latest"

    def __init__(self, model: str | None = None):
        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise ProviderError("Install the anthropic package to use Claude.") from exc
        key = os.getenv("ANTHROPIC_API_KEY")
        if not key:
            raise ProviderError("ANTHROPIC_API_KEY is not configured. Add it to backend/.env.")
        self.model = model or os.getenv("ANTHROPIC_MODEL", self.default_model)
        self.client = Anthropic(api_key=key)

    def generate(self, messages: list[dict]) -> ProviderResponse:
        system = next((item["content"] for item in messages if item["role"] == "system"), "")
        conversation = [item for item in messages if item["role"] != "system"]
        try:
            result = self.client.messages.create(model=self.model, system=system, messages=conversation, max_tokens=2048, temperature=0.2)
        except Exception as exc:
            raise ProviderError(f"Anthropic request failed: {exc}") from exc
        content = "".join(getattr(block, "text", "") for block in result.content)
        if not content:
            raise ProviderError("Anthropic returned an empty response.")
        usage = result.usage
        return ProviderResponse(content, self.name, self.model, usage.input_tokens or 0, usage.output_tokens or 0)

    def stream(self, messages: list[dict]):
        system = next((item["content"] for item in messages if item["role"] == "system"), "")
        conversation = [item for item in messages if item["role"] != "system"]
        try:
            with self.client.messages.stream(
                model=self.model, system=system, messages=conversation, max_tokens=2048, temperature=0.2
            ) as stream:
                yield from stream.text_stream
        except Exception as exc:
            raise ProviderError(f"Anthropic streaming request failed: {exc}") from exc


class GeminiProvider:
    name = "gemini"
    default_model = "gemini-2.0-flash"

    def __init__(self, model: str | None = None):
        try:
            import google.generativeai as genai
        except ImportError as exc:
            raise ProviderError("Install google-generativeai to use Gemini.") from exc
        key = os.getenv("GOOGLE_API_KEY")
        if not key:
            raise ProviderError("GOOGLE_API_KEY is not configured. Add it to backend/.env.")
        self.model = model or os.getenv("GEMINI_MODEL", self.default_model)
        genai.configure(api_key=key)
        self.client = genai.GenerativeModel(self.model)

    def generate(self, messages: list[dict]) -> ProviderResponse:
        prompt = "\n\n".join(f"{item['role'].upper()}: {item['content']}" for item in messages)
        try:
            result = self.client.generate_content(prompt)
        except Exception as exc:
            raise ProviderError(f"Gemini request failed: {exc}") from exc
        content = getattr(result, "text", "")
        if not content:
            raise ProviderError("Gemini returned an empty response.")
        return ProviderResponse(content, self.name, self.model, len(prompt.split()), len(content.split()))

    def stream(self, messages: list[dict]):
        prompt = "\n\n".join(f"{item['role'].upper()}: {item['content']}" for item in messages)
        try:
            for chunk in self.client.generate_content(prompt, stream=True):
                if getattr(chunk, "text", ""):
                    yield chunk.text
        except Exception as exc:
            raise ProviderError(f"Gemini streaming request failed: {exc}") from exc


def get_provider(name: str, model: str | None = None):
    normalized = name.lower()
    if normalized == "groq":
        return GroqProvider(model=model)
    if normalized == "openai":
        return OpenAICompatibleProvider(model=model)
    if normalized == "local":
        return LocalProvider(model=model)
    if normalized in {"gemini", "google"}:
        return GeminiProvider(model=model)
    if normalized in {"anthropic", "claude"}:
        return AnthropicProvider(model=model)
    raise ProviderError(f"Unsupported provider '{name}'. Supported providers: groq, openai, gemini, anthropic, local.")
