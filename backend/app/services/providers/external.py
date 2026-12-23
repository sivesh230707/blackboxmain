from __future__ import annotations

import base64
import json
from typing import Any

from .base import LLMProvider, ProviderError, VisionProvider, parse_json_object

_SYSTEM_JSON = (
    "You reply with a single valid JSON object and nothing else. "
    "Never wrap the JSON in markdown fences. Never invent facts that are not in the provided material."
)


def _user_prompt_with_schema(prompt: str) -> str:
    return prompt + "\n\nReturn only the JSON object described above."


class ExternalLLM(LLMProvider):
    def __init__(self, provider: str, api_key: str, model: str):
        self.name = provider
        self.api_key = api_key
        self.model = model

    def generate_json(
        self, task: str, system_prompt: str, user_prompt: str, context: dict[str, Any]
    ) -> dict[str, Any]:
        try:
            if self.name == "gemini":
                text = self._gemini(system_prompt, user_prompt)
            elif self.name == "openai":
                text = self._openai(system_prompt, user_prompt)
            elif self.name == "anthropic":
                text = self._anthropic(system_prompt, user_prompt)
            else:
                raise ProviderError(f"Unknown provider: {self.name}")
        except ProviderError:
            raise
        except Exception as exc:  # SDK / network / auth errors
            raise ProviderError(f"{self.name} request failed: {type(exc).__name__}: {exc}") from exc
        return parse_json_object(text)

    def _gemini(self, system_prompt: str, user_prompt: str) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        resp = client.models.generate_content(
            model=self.model,
            contents=user_prompt,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt + "\n" + _SYSTEM_JSON,
                response_mime_type="application/json",
                temperature=0.1,
                max_output_tokens=4096,
            ),
        )
        return getattr(resp, "text", "") or ""

    def _openai(self, system_prompt: str, user_prompt: str) -> str:
        from openai import OpenAI

        client = OpenAI(api_key=self.api_key)
        resp = client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt + "\n" + _SYSTEM_JSON},
                {"role": "user", "content": user_prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        return resp.choices[0].message.content or ""

    def _anthropic(self, system_prompt: str, user_prompt: str) -> str:
        import anthropic

        client = anthropic.Anthropic(api_key=self.api_key)
        resp = client.messages.create(
            model=self.model,
            max_tokens=4096,
            system=system_prompt + "\n" + _SYSTEM_JSON,
            messages=[{"role": "user", "content": user_prompt}],
            temperature=0.1,
        )
        chunks = []
        for block in resp.content:
            text = getattr(block, "text", None)
            if text:
                chunks.append(text)
        return "\n".join(chunks)


_VISION_PROMPT = """You are reading a classroom whiteboard or projection photo.
Extract everything educationally useful and return JSON with this exact shape:
{
  "blocks": [
    {"kind": "formula", "title": "short name", "latex": "clean LaTeX without $ delimiters",
     "description": "what the formula means, one or two sentences", "source_text": "verbatim text if readable"},
    {"kind": "diagram", "title": "short name", "description": "precise description of the diagram, arrows, labels and what they represent",
     "source_text": null},
    {"kind": "text", "title": "short heading", "description": "meaning of the board text",
     "source_text": "verbatim text from the board"}
  ]
}
Rules:
- Output formulas as valid LaTeX. Use \\frac, \\times, \\sum, subscripts like t_{TLB}. No $ signs, no Markdown.
- Describe every diagram in enough detail that a student could redraw or understand it.
- Do not transcribe irrelevant classroom clutter. If the image is unreadable, return {"blocks": []}.
- Keep the content faithful to the image; never add outside facts to formulas.
"""


class ExternalVision(VisionProvider):
    def __init__(self, provider: str, api_key: str, model: str):
        self.name = provider
        self.api_key = api_key
        self.model = model

    def extract_board(
        self, image_bytes: bytes, mime_type: str, hint: str = ""
    ) -> dict[str, Any]:
        mime = mime_type or "image/jpeg"
        prompt = _VISION_PROMPT
        if hint:
            prompt += f"\nCapture file name (may help identify the topic, ignore if irrelevant): {hint}"
        try:
            if self.name == "gemini":
                text = self._gemini(image_bytes, mime, prompt)
            elif self.name == "openai":
                text = self._openai(image_bytes, mime, prompt)
            elif self.name == "anthropic":
                text = self._anthropic(image_bytes, mime, prompt)
            else:
                raise ProviderError(f"Unknown provider: {self.name}")
        except ProviderError:
            raise
        except Exception as exc:
            raise ProviderError(f"{self.name} vision request failed: {type(exc).__name__}: {exc}") from exc
        return parse_json_object(text)

    def _gemini(self, image_bytes: bytes, mime: str, prompt: str) -> str:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=self.api_key)
        resp = client.models.generate_content(
            model=self.model,
            contents=[
                types.Part.from_bytes(data=image_bytes, mime_type=mime),
                prompt,
            ],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.1,
                max_output_tokens=4096,
            ),
        )
        return getattr(resp, "text", "") or ""

    def _openai(self, image_bytes: bytes, mime: str, prompt: str) -> str:
        from openai import OpenAI

        b64 = base64.b64encode(image_bytes).decode("ascii")
        client = OpenAI(api_key=self.api_key)
        resp = client.chat.completions.create(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                }
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
        )
        return resp.choices[0].message.content or ""

    def _anthropic(self, image_bytes: bytes, mime: str, prompt: str) -> str:
        import anthropic

        b64 = base64.b64encode(image_bytes).decode("ascii")
        client = anthropic.Anthropic(api_key=self.api_key)
        resp = client.messages.create(
            model=self.model,
            max_tokens=4096,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {"type": "base64", "media_type": mime, "data": b64},
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
            temperature=0.1,
        )
        return "\n".join(getattr(b, "text", "") for b in resp.content if getattr(b, "text", None))


def schema_hint(model_cls) -> str:
    return json.dumps(model_cls.model_json_schema(), indent=2)
