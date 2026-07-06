"""OllamaClient — structured, validated LLM calls.

Two safety layers stack here:
1. Ollama's structured-output mode grammar-constrains generation to the JSON
   Schema of the ONE action type being requested, so malformed JSON is rare.
2. Pydantic validation catches whatever slips through; on failure we re-prompt
   with the validation error appended so the model can correct itself.

The engine still legality-checks every action independently — this client is
never trusted to produce a *legal* move, only a *well-formed* one.
"""

from typing import Any, TypeVar

import ollama
from pydantic import BaseModel, TypeAdapter, ValidationError

T = TypeVar("T", bound=BaseModel)

DEFAULT_MODEL = "qwen3:8b"


class LLMActionError(Exception):
    """Raised when the model cannot produce a valid action within the retry budget."""


class OllamaClient:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        host: str = "http://localhost:11434",
        temperature: float = 0.7,
        retries: int = 2,
    ) -> None:
        self.model = model
        self.temperature = temperature
        self.retries = retries
        self._client = ollama.Client(host=host)

    def is_available(self) -> bool:
        try:
            self._client.list()
            return True
        except Exception:
            return False

    def structured_call(
        self, schema: type[T] | TypeAdapter, messages: list[dict]
    ) -> Any:
        """Ask the model for one instance of `schema`, retrying on validation errors.

        `schema` may be a BaseModel subclass or a TypeAdapter (for unions like
        "peek or pass" — the grammar then allows either shape).
        """
        adapter = schema if isinstance(schema, TypeAdapter) else TypeAdapter(schema)
        msgs = list(messages)
        last_error: Exception | None = None
        for _ in range(1 + self.retries):
            response = self._client.chat(
                model=self.model,
                messages=msgs,
                format=adapter.json_schema(),
                # num_ctx caps the context window below Ollama's 4096 default:
                # our prompts stay well under it, and the smaller KV cache is
                # what lets the 8b model fit fully in 6 GB of VRAM.
                options={"temperature": self.temperature, "num_ctx": 3072},
                think=False,
            )
            raw = response.message.content or ""
            try:
                return adapter.validate_json(raw)
            except ValidationError as exc:
                last_error = exc
                msgs = msgs + [
                    {"role": "assistant", "content": raw},
                    {
                        "role": "user",
                        "content": (
                            "Your previous answer failed validation:\n"
                            f"{exc}\n"
                            "Respond again with ONLY a corrected JSON object."
                        ),
                    },
                ]
        name = getattr(schema, "__name__", str(schema))
        raise LLMActionError(
            f"model produced no valid {name} after {1 + self.retries} attempts"
        ) from last_error
