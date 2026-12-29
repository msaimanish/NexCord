import os

from google import genai

MODEL_ID = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")


class LLMUnavailable(RuntimeError):
    """Gemini could not answer. The run carries on without it."""


class LLMClient:
    def generate(self, prompt: str) -> str:
        if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
            raise LLMUnavailable("No Gemini API key is set.")
        try:
            response = genai.Client().models.generate_content(model=MODEL_ID, contents=prompt)
        except Exception as exc:
            raise LLMUnavailable(str(exc)) from exc
        if not response.text:
            raise LLMUnavailable("Gemini returned no text.")
        return response.text
