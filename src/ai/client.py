"""Cliente mínimo para un servidor LLM local compatible con OpenAI."""
import httpx

from .json_utils import extract_json
from .settings import AISettings


class LLMError(Exception):
    """Error controlado al hablar con el servidor LLM."""


class LLMConnectionError(LLMError):
    """El servidor no está disponible o rechazó la petición."""


class LLMClient:
    """Cliente HTTP que pide respuestas JSON y reintenta fallos transitorios."""

    def __init__(self, settings: AISettings):
        self.settings = settings

    def chat_json(self, system: str, user: str) -> dict:
        """Envía un par system/user y devuelve el objeto JSON de la respuesta."""
        url = f"{self.settings.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.settings.api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.settings.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self.settings.temperature,
            "max_tokens": self.settings.max_tokens,
            "seed": self.settings.seed,
            "response_format": {"type": "json_object"},
        }

        last_error: Exception | None = None
        drop_response_format = False
        attempts = self.settings.max_retries + 1

        for _ in range(attempts):
            current_payload = dict(payload)
            if drop_response_format:
                current_payload.pop("response_format", None)

            try:
                response = httpx.post(
                    url,
                    json=current_payload,
                    headers=headers,
                    timeout=self.settings.timeout_seconds,
                )
            except (httpx.TimeoutException, httpx.HTTPError) as exc:
                last_error = LLMConnectionError(str(exc))
                continue

            if response.status_code == 200:
                try:
                    content = response.json()["choices"][0]["message"]["content"]
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    raise LLMError(f"Respuesta inválida del LLM: {exc}") from exc

                try:
                    return extract_json(content)
                except ValueError as exc:
                    raise LLMError(f"JSON inválido del LLM: {exc}") from exc

            body = response.text or ""
            if (
                response.status_code == 400
                and "response_format" in body
                and not drop_response_format
            ):
                drop_response_format = True
                continue

            if response.status_code == 429 or 500 <= response.status_code < 600:
                last_error = LLMConnectionError(
                    f"HTTP {response.status_code}: {body[:200]}"
                )
                continue

            raise LLMConnectionError(f"HTTP {response.status_code}: {body[:200]}")

        raise LLMConnectionError(
            f"No se pudo obtener respuesta del LLM: {last_error}"
        )
