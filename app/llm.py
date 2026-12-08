"""Switchable AI provider: Claude (Anthropic API) or ChatGPT (OpenAI API), with streaming."""
from __future__ import annotations

import base64
import json
import logging
import re
from typing import AsyncIterator, Callable, Optional, Sequence

from .config import Settings

log = logging.getLogger("llm")

# Screen answers: Claude can run Python in Anthropic's sandbox (numpy, scipy, sympy...) to work out or check numbers.
CODE_TOOL = {"type": "code_execution_20260521", "name": "code_execution"}
MAX_RESUMES = 5  # a long sandbox run pauses the turn; carry on at most this many times


class LLMError(RuntimeError):
    pass


class LLM:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._clients: dict[tuple[str, str], object] = {}

    # -- clients -------------------------------------------------------
    def provider(self) -> str:
        return self.settings.get("provider") or "claude"

    def has_key(self) -> bool:
        return bool(self.settings.answer_key())

    def model(self, kind: str) -> str:
        """kind: 'answer' or 'fast'"""
        return self.settings.get(f"{self.provider()}_{kind}_model") or ""

    def _client(self):
        provider, key = self.provider(), self.settings.answer_key()
        if not key:
            name = "Anthropic" if provider == "claude" else "OpenAI"
            raise LLMError(f"No {name} API key set. Add it in Settings.")
        cache_key = (provider, key)
        if cache_key not in self._clients:
            if provider == "claude":
                from anthropic import AsyncAnthropic
                self._clients[cache_key] = AsyncAnthropic(api_key=key, max_retries=1, timeout=60)
            else:
                from openai import AsyncOpenAI
                self._clients[cache_key] = AsyncOpenAI(api_key=key, max_retries=1, timeout=60)
        return self._clients[cache_key]

    def _claude_extra(self, effort: str = "") -> dict:
        # Lower effort = less thinking before the first word appears, which matters live.
        # Sent via extra_body so it works across Anthropic SDK versions.
        effort = (effort or self.settings.get("claude_effort") or "").strip()
        return {"extra_body": {"output_config": {"effort": effort}}} if effort else {}

    # -- streaming answer ---------------------------------------------
    async def stream(self, instructions: str, docs: str, user: str, history: Sequence[str] = (),
                     max_tokens: int = 700, images: Sequence[bytes] = (), effort: str = "",
                     code: bool = False, on_status: Optional[Callable[[str], None]] = None) -> AsyncIterator[str]:
        """history: text blocks that start the user message and won't change (cached); user follows.
        images: JPEGs (screen pictures), sent after the cached part so caching still works.
        effort: instead of the effort setting. code: Claude may run Python (OpenAI: ignored).
        on_status: called with the kind of each part of Claude's reply as it begins (OpenAI: never)."""
        client = self._client()
        model = self.model("answer")
        try:
            if self.provider() == "claude":
                system = [
                    {"type": "text", "text": instructions},
                    # The documents rarely change during an interview: cache them so each
                    # answer starts faster and costs less.
                    {"type": "text", "text": docs, "cache_control": {"type": "ephemeral"}},
                ]
                # The finished transcript is cached too; the next answer finds this cache entry
                # at the block boundary (the API looks back up to 20 blocks for it).
                content = [{"type": "text", "text": block} for block in history]
                if content:
                    content[-1]["cache_control"] = {"type": "ephemeral"}
                content += _claude_images(images)
                messages = [{"role": "user", "content": [*content, {"type": "text", "text": user}] if content else user}]
                extra = {"tools": [CODE_TOOL]} if code else {}
                for _ in range(MAX_RESUMES + 1):
                    async with client.messages.stream(
                        model=model, max_tokens=max_tokens * 3, system=system, messages=messages,
                        **extra, **self._claude_extra(effort),
                    ) as s:
                        try:
                            async for ev in s:
                                if ev.type == "content_block_start" and on_status:
                                    on_status(ev.content_block.type)  # thinking, server_tool_use (Python), text...
                                elif ev.type == "content_block_delta" and ev.delta.type == "text_delta":
                                    yield ev.delta.text
                        finally:  # also when the caller stops early (NO_ANSWER): the input was billed
                            _log_usage("answer", model, lambda: s.current_message_snapshot.usage)
                        msg = await s.get_final_message()
                    if code:
                        log.info("python runs: %d", sum(b.type == "server_tool_use" for b in msg.content))
                    if msg.stop_reason != "pause_turn":
                        break
                    # The sandbox ran long and paused the turn: send it back to carry on in the same sandbox.
                    messages = [*messages, {"role": "assistant", "content": msg.content}]
                    extra = {**extra, "container": msg.container.id}
            else:
                # OpenAI caches the longest repeated prefix on its own; a stable history keeps it long.
                user = _openai_content("".join(history) + user, images)
                async for text in self._openai_stream(client, model, instructions + "\n\n" + docs, user, max_tokens):
                    yield text
        except LLMError:
            raise
        except Exception as e:
            raise LLMError(_friendly(e)) from e

    async def _openai_stream(self, client, model: str, system: str, user: str | list, max_tokens: int):
        kwargs = dict(
            model=model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            stream=True,
            # reasoning models count thinking tokens here too, so leave headroom
            max_completion_tokens=max_tokens * 3,
        )
        effort = (self.settings.get("openai_reasoning_effort") or "").strip()
        if effort:
            kwargs["reasoning_effort"] = effort
        try:
            stream = await client.chat.completions.create(**kwargs)
        except Exception as e:
            if effort and "reasoning" in str(e).lower():
                kwargs.pop("reasoning_effort", None)
                stream = await client.chat.completions.create(**kwargs)
            else:
                raise
        async for chunk in stream:
            if chunk.choices:
                delta = chunk.choices[0].delta.content
                if delta:
                    yield delta

    # -- short completion (question detector, screen check) ------------
    async def complete(self, system: str, user: str, max_tokens: int = 150, images: Sequence[bytes] = ()) -> str:
        client = self._client()
        model = self.model("fast")
        try:
            if self.provider() == "claude":
                resp = await client.messages.create(
                    model=model, max_tokens=max_tokens * 4, system=system,
                    messages=[{"role": "user", "content": [*_claude_images(images), {"type": "text", "text": user}]
                               if images else user}],
                    **self._claude_extra(),
                )
                _log_usage("check", model, lambda: resp.usage)
                return "".join(getattr(b, "text", "") for b in resp.content)
            out = []
            async for t in self._openai_stream(client, model, system, _openai_content(user, images), max_tokens):
                out.append(t)
            return "".join(out)
        except LLMError:
            raise
        except Exception as e:
            raise LLMError(_friendly(e)) from e


def _b64(images: Sequence[bytes]) -> list[str]:
    return [base64.b64encode(img).decode() for img in images]


def _claude_images(images: Sequence[bytes]) -> list[dict]:
    return [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": p}} for p in _b64(images)]


def _openai_content(text: str, images: Sequence[bytes]) -> str | list:
    if not images:
        return text
    return [{"type": "text", "text": text},
            *({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{p}"}} for p in _b64(images))]


def _log_usage(kind: str, model: str, usage: Callable[[], object]) -> None:
    """One console line per Claude call; cache_read > 0 from the second answer on means caching works."""
    try:
        u = usage()
    except Exception:  # the request failed before any usage came back
        return
    log.info("%s %s: input=%s cache_read=%s cache_write=%s output=%s", kind, model, u.input_tokens,
             u.cache_read_input_tokens or 0, u.cache_creation_input_tokens or 0, u.output_tokens)


def parse_json_object(text: str) -> dict:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except ValueError:
        return {}


def _friendly(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    status = getattr(e, "status_code", None)
    if status in (401, 403) or "authentication" in low or "invalid x-api-key" in low or "incorrect api key" in low:
        return "The AI provider rejected the API key. Check it in Settings."
    if status == 404 or "model_not_found" in low or ("model" in low and "not found" in low):
        return f"Model not found. Check the model name in Settings. ({msg[:160]})"
    if status == 429 or "rate limit" in low:
        return "Rate limited by the AI provider. Wait a moment and try again."
    if "credit" in low or "quota" in low or "billing" in low:
        return "The AI provider account is out of credit."
    return msg[:300] or e.__class__.__name__
