"""Optional LLM provider interface. Uses only the standard library (urllib) so no extra dependency is needed.
The LLM never touches the database: it can only (1) propose a JSON tool plan which is validated against the
approved tool registry and (2) phrase a final answer from tool results that the application passes to it."""
import json
import urllib.error
import urllib.request


class LLMError(Exception):
    pass


class Provider:
    name = "base"

    def complete(self, system: str, user: str, max_tokens: int = 900) -> str:
        raise NotImplementedError

    def _post(self, url, headers, body, timeout=20):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"content-type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise LLMError(str(exc))


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, key, model, base_url=""):
        self.key, self.model = key, model or "claude-sonnet-4-5"
        self.url = (base_url or "https://api.anthropic.com") + "/v1/messages"

    def complete(self, system, user, max_tokens=900):
        d = self._post(self.url, {"x-api-key": self.key, "anthropic-version": "2023-06-01"},
                       {"model": self.model, "max_tokens": max_tokens, "system": system,
                        "messages": [{"role": "user", "content": user}]})
        try:
            return "".join(b.get("text", "") for b in d["content"])
        except (KeyError, TypeError):
            raise LLMError("Unexpected provider response")


class OpenAIProvider(Provider):
    name = "openai"

    def __init__(self, key, model, base_url=""):
        self.key, self.model = key, model or "gpt-4o-mini"
        self.url = (base_url or "https://api.openai.com/v1") + "/chat/completions"

    def complete(self, system, user, max_tokens=900):
        d = self._post(self.url, {"authorization": f"Bearer {self.key}"},
                       {"model": self.model, "max_tokens": max_tokens,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]})
        try:
            return d["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError):
            raise LLMError("Unexpected provider response")


def get_provider(config):
    name, key = config.get("LLM_PROVIDER"), config.get("LLM_API_KEY")
    if not name or not key:
        return None
    if name == "anthropic":
        return AnthropicProvider(key, config.get("LLM_MODEL"), config.get("LLM_BASE_URL"))
    if name in ("openai", "openai-compatible"):
        return OpenAIProvider(key, config.get("LLM_MODEL"), config.get("LLM_BASE_URL"))
    return None
