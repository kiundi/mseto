"""LLM adapter (task A4). Owner: app/LLM workstream.

Everything in Mseto talks to an LLM through one tiny interface:

    client.complete(system: str, user: str) -> str

so the brief parser and the spec-sheet explainer stay vendor-neutral and are easy to mock in
tests. make_client() returns a Claude-backed adapter when a key is set, otherwise None, and
every caller then falls back to deterministic code (rules parser, Markdown spec sheet).

Keys: ANTHROPIC_API_KEY (or LLM_API_KEY, which is passed through as the Anthropic key).
"""
import os

DEFAULT_MODEL = "claude-opus-5-5"


class LLMError(RuntimeError):
    """The model declined, or returned no text."""


class ClaudeClient:
    """Claude via the official Anthropic Python SDK.

    Uses low effort (these are short, well-specified tasks) and server-side refusal fallbacks,
    so a policy decline is retried on a fallback model inside the same call.
    """

    def __init__(self, api_key=None, model=None, max_tokens=4000):
        import anthropic   # optional dependency: only needed when a key is set

        self._client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self.model = model or os.environ.get("MSETO_LLM_MODEL", DEFAULT_MODEL)
        self.max_tokens = max_tokens

    def complete(self, system: str, user: str) -> str:
        response = self._client.beta.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if response.stop_reason == "refusal":
            raise LLMError("The model declined this request.")
        text = "".join(b.text for b in response.content if b.type == "text").strip()
        if not text:
            raise LLMError("The model returned no text.")
        return text


def make_client():
    """A ClaudeClient if a key is configured (and the SDK is installed), else None."""
    key = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("LLM_API_KEY")
    if not key:
        return None
    try:
        return ClaudeClient(api_key=key)
    except ImportError:
        return None
