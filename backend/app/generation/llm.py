"""Provider-agnostic LLM interface + Gemini implementation + on-disk response cache."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLM(Protocol):
    model: str

    def generate(self, system: str, prompt: str) -> LLMResult: ...

    def stream(self, system: str, prompt: str) -> Iterator[str | LLMResult]:
        """Yields text deltas, then one final LLMResult carrying the full text + usage."""
        ...


class GeminiLLM:
    def __init__(
        self, api_key: str, model: str, temperature: float = 0.0, retries: int = 6
    ) -> None:
        from google import genai
        from google.genai import types

        if not api_key:
            raise ValueError("GEMINI_API_KEY is not set (see .env.example)")
        self.client = genai.Client(api_key=api_key)
        self.model = model
        self.retries = retries
        self.config = lambda system: types.GenerateContentConfig(
            system_instruction=system, temperature=temperature
        )

    def _retry(self, fn):
        # Free tier is rate limited (requests/minute); back off on 429 / 503.
        for attempt in range(self.retries):
            try:
                return fn()
            except Exception as e:  # SDK raises genai.errors.APIError subclasses
                code = getattr(e, "code", None)
                if code not in (429, 500, 503) or attempt == self.retries - 1:
                    raise
                time.sleep(min(60, 5 * 2**attempt))

    def generate(self, system: str, prompt: str) -> LLMResult:
        r = self._retry(
            lambda: self.client.models.generate_content(
                model=self.model, contents=prompt, config=self.config(system)
            )
        )
        u = r.usage_metadata
        return LLMResult(
            r.text or "", (u and u.prompt_token_count) or 0, (u and u.candidates_token_count) or 0
        )

    def stream(self, system: str, prompt: str) -> Iterator[str | LLMResult]:
        parts: list[str] = []
        usage = None
        for ev in self.client.models.generate_content_stream(
            model=self.model, contents=prompt, config=self.config(system)
        ):
            if ev.text:
                parts.append(ev.text)
                yield ev.text
            usage = ev.usage_metadata or usage
        yield LLMResult(
            "".join(parts),
            (usage and usage.prompt_token_count) or 0,
            (usage and usage.candidates_token_count) or 0,
        )


class OpenRouterLLM:
    """OpenAI-compatible chat completions via OpenRouter, using plain httpx."""

    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, api_key: str, model: str, temperature: float = 0.0) -> None:
        import httpx

        self.http = httpx.Client(
            headers={"Authorization": f"Bearer {api_key}", "X-Title": "NyayaGPT"}, timeout=60
        )
        self.model = model
        self.temperature = temperature

    def _body(self, system: str, prompt: str, stream: bool) -> dict:
        return {
            "model": self.model,
            "temperature": self.temperature,
            "stream": stream,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }

    def generate(self, system: str, prompt: str) -> LLMResult:
        r = self.http.post(self.URL, json=self._body(system, prompt, False))
        r.raise_for_status()
        d = r.json()
        u = d.get("usage") or {}
        return LLMResult(
            d["choices"][0]["message"]["content"] or "",
            u.get("prompt_tokens", 0),
            u.get("completion_tokens", 0),
        )

    def stream(self, system: str, prompt: str) -> Iterator[str | LLMResult]:
        parts: list[str] = []
        usage: dict = {}
        with self.http.stream("POST", self.URL, json=self._body(system, prompt, True)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if not line.startswith("data: ") or line == "data: [DONE]":
                    continue  # skips SSE comments / keep-alives
                d = json.loads(line[6:])
                usage = d.get("usage") or usage
                if d.get("choices") and (t := d["choices"][0].get("delta", {}).get("content")):
                    parts.append(t)
                    yield t
        yield LLMResult(
            "".join(parts), usage.get("prompt_tokens", 0), usage.get("completion_tokens", 0)
        )


class FallbackLLM:
    """Try `primary`; on any provider error, use `backup`. A stream falls back only if
    the primary fails before its first token (we can't un-send text)."""

    def __init__(self, primary: LLM, backup: LLM) -> None:
        self.primary, self.backup = primary, backup
        self.model = primary.model

    def generate(self, system: str, prompt: str) -> LLMResult:
        try:
            return self.primary.generate(system, prompt)
        except Exception:
            return self.backup.generate(system, prompt)

    def stream(self, system: str, prompt: str) -> Iterator[str | LLMResult]:
        started = False
        try:
            for ev in self.primary.stream(system, prompt):
                started = True
                yield ev
        except Exception:
            if started:
                raise
            yield from self.backup.stream(system, prompt)


class CachedLLM:
    """Wraps any LLM; identical (model, system, prompt) returns the stored result.
    Makes eval reruns free and reproducible."""

    def __init__(self, inner: LLM, cache_dir: Path) -> None:
        self.inner = inner
        self.model = inner.model
        self.dir = cache_dir
        self.dir.mkdir(parents=True, exist_ok=True)

    def _path(self, system: str, prompt: str) -> Path:
        h = hashlib.sha256(f"{self.model}\0{system}\0{prompt}".encode()).hexdigest()
        return self.dir / f"{h}.json"

    def generate(self, system: str, prompt: str) -> LLMResult:
        p = self._path(system, prompt)
        if p.exists():
            return LLMResult(**json.loads(p.read_text("utf-8")))
        r = self.inner.generate(system, prompt)
        p.write_text(json.dumps(asdict(r)), "utf-8")
        return r

    def stream(self, system: str, prompt: str) -> Iterator[str | LLMResult]:
        p = self._path(system, prompt)
        if p.exists():
            r = LLMResult(**json.loads(p.read_text("utf-8")))
            yield r.text
            yield r
            return
        for ev in self.inner.stream(system, prompt):
            if isinstance(ev, LLMResult):
                p.write_text(json.dumps(asdict(ev)), "utf-8")
            yield ev


class FakeLLM:
    """Deterministic stand-in for tests."""

    model = "fake"

    def __init__(self, reply: str = "Answer [1].") -> None:
        self.reply = reply
        self.calls = 0

    def generate(self, system: str, prompt: str) -> LLMResult:
        self.calls += 1
        return LLMResult(self.reply, len(prompt.split()), len(self.reply.split()))

    def stream(self, system: str, prompt: str) -> Iterator[str | LLMResult]:
        r = self.generate(system, prompt)
        for w in r.text.split(" "):
            yield w + " "
        yield r
