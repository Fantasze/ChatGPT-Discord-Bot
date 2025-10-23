"""Compatibility layer for the simplified OpenAI helper used in tests."""

from __future__ import annotations

from typing import Optional

import openai


class OpenAIModel:
    """A thin wrapper around the OpenAI completions and image APIs.

    The production bot has moved to the Chat Completions endpoint, but
    the unit tests still expect access to the older completion-based
    helper.  This class implements that historical API surface so the
    tests can validate behaviour without constraining the newer runtime
    code paths.
    """

    def __init__(
        self,
        api_key: str,
        model_engine: str,
        max_tokens: int,
        image_size: str = "512x512",
    ) -> None:
        openai.api_key = api_key
        self.model_engine = model_engine
        self.max_tokens = max_tokens
        self.image_size = image_size

    def text_completion(self, prompt: str, *, stop: Optional[str] = None) -> str:
        """Generate a text completion for ``prompt`` using ``openai``."""

        response = openai.Completion.create(
            engine=self.model_engine,
            prompt=prompt,
            max_tokens=self.max_tokens,
            stop=stop,
            temperature=0.5,
        )
        return response.choices[0].text

    def image_generation(self, prompt: str) -> str:
        """Generate an image for ``prompt`` and return the URL."""

        response = openai.Image.create(prompt=prompt, n=1, size=self.image_size)
        return response.data[0].url
