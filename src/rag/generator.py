"""LLM generation with pluggable OpenAI / local Ollama providers."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any

from config.logging_config import logger
from .citations import validate_answer_citations
from .prompts import DEFAULT_INSTRUCTIONS, build_answer_prompt, build_context_block


class LLMGenerator:
    """Generates answers from retrieved context using OpenAI or Ollama."""

    def __init__(
        self,
        provider: str = "openai",
        openai_api_key: str = None,
        openai_model: str = None,
        ollama_base_url: str = None,
        ollama_model: str = None,
        ollama_timeout: float = 300.0,
        ollama_num_predict: int = 512,
        ollama_think: str | bool | None = None,
        temperature: float = 0.2,
    ) -> None:
        self.provider = str(provider or "openai")
        self.openai_api_key = openai_api_key
        self.openai_model = openai_model or "gpt-4o-mini"
        self.ollama_base_url = ollama_base_url or "http://localhost:11434"
        self.ollama_model = ollama_model or "llama3.1:8b"
        self.ollama_timeout = float(ollama_timeout) if ollama_timeout else None
        self.ollama_num_predict = int(ollama_num_predict) if ollama_num_predict else 0
        self.ollama_think = self._parse_think(ollama_think)
        self.temperature = float(temperature)
        self.client = None
        if self.provider == "openai":
            if not self.openai_api_key:
                raise ValueError("OPENAI_API_KEY must be configured for the OpenAI provider")
            from openai import OpenAI

            self.client = OpenAI(api_key=self.openai_api_key)
        elif self.provider in ("ollama", "local"):
            from ollama import Client

            client_kwargs = {"host": self.ollama_base_url}
            if self.ollama_timeout is not None:
                client_kwargs["timeout"] = self.ollama_timeout
            self.client = Client(**client_kwargs)
        else:
            raise ValueError("Unsupported LLM provider: " + str(self.provider))

    @staticmethod
    def _parse_think(value: str | bool | None) -> bool | None:
        if value is None:
            return None
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if not text or text in {"auto", "default", "none"}:
            return None
        if text in {"true", "1", "yes", "y", "on"}:
            return True
        if text in {"false", "0", "no", "n", "off"}:
            return False
        raise ValueError("OLLAMA_THINK must be true, false, or empty")

    def _generate_ollama_http(self, prompt: str, system_instruction: str) -> str:
        """Use Ollama's raw API so `think` works with old python clients."""
        options = {"temperature": float(getattr(self, "temperature", 0.2))}
        num_predict = int(getattr(self, "ollama_num_predict", 0) or 0)
        if num_predict > 0:
            options["num_predict"] = num_predict
        think = getattr(self, "ollama_think", None)
        payload = {
            "model": self.ollama_model,
            "messages": [
                {"role": "system", "content": system_instruction},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "options": options,
        }
        if think is not None:
            payload["think"] = think

        base_url = (self.ollama_base_url or "http://localhost:11434").rstrip("/")
        timeout = getattr(self, "ollama_timeout", None)

        def _post(body: dict) -> dict:
            request = urllib.request.Request(
                base_url + "/api/chat",
                data=json.dumps(body).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))

        try:
            body = _post(payload)
        except urllib.error.HTTPError as exc:
            try:
                error_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                error_body = ""
            if think is None or "think" not in error_body.lower():
                raise
            logger.warning(
                "Ollama rejected the 'think' option (%s); retrying without it.",
                error_body[:500],
            )
            payload.pop("think", None)
            body = _post(payload)

        if body.get("error"):
            raise RuntimeError(str(body["error"]))
        message = body.get("message") or {}
        if isinstance(message, str):
            return message
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise TypeError("Ollama response did not contain message content")
        return content

    def generate_text(self, prompt: str, system_instruction: str = DEFAULT_INSTRUCTIONS) -> str:
        if self.provider == "openai":
            response = self.client.chat.completions.create(
                model=self.openai_model,
                temperature=float(getattr(self, "temperature", 0.2)),
                messages=[
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": prompt},
                ],
            )
            return response.choices[0].message.content or ""
        else:
            options = {"temperature": float(getattr(self, "temperature", 0.2))}
            num_predict = int(getattr(self, "ollama_num_predict", 0) or 0)
            if num_predict > 0:
                options["num_predict"] = num_predict
            chat_kwargs = {
                "model": self.ollama_model,
                "messages": [
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": prompt},
                ],
                "options": options,
            }
            think = getattr(self, "ollama_think", None)
            if think is not None:
                return self._generate_ollama_http(prompt, system_instruction)
            try:
                response = self.client.chat(**chat_kwargs)
            except TypeError:
                if think is None:
                    raise
                logger.warning(
                    "Installed Ollama client does not support the 'think' option; "
                    "retrying without it."
                )
                chat_kwargs.pop("think", None)
                response = self.client.chat(**chat_kwargs)
            except Exception as exc:
                if think is None or "think" not in str(exc).lower():
                    raise
                logger.warning(
                    "Ollama rejected the 'think' option (%s); retrying without it.",
                    exc,
                )
                chat_kwargs.pop("think", None)
                response = self.client.chat(**chat_kwargs)
            message = (
                response.get("message")
                if isinstance(response, dict)
                else getattr(response, "message", None)
            )
            content = (
                message.get("content")
                if isinstance(message, dict)
                else getattr(message, "content", None)
            )
            if not isinstance(content, str):
                raise TypeError("Ollama response did not contain message content")
            return content

    def generate(self, question: str, chunks: list) -> dict:
        context = build_context_block(question, chunks)
        from src.rag.citations import PMID_ARTICLE_RE

        allowed_pmids = []
        for chunk in chunks or []:
            match = PMID_ARTICLE_RE.match(str(chunk.get("article_id") or ""))
            pmid = chunk.get("pmid") or (match.group(1) if match else None)
            if pmid is not None and str(pmid).strip().isdigit():
                allowed_pmids.append(str(pmid).strip())
        prompt = build_answer_prompt(question, context, allowed_pmids)
        answer = self.generate_text(prompt)
        sources = []
        for chunk in chunks or []:
            sources.append(
                {
                    "chunk_id": str(chunk.get("chunk_id") or ""),
                    "article_id": str(chunk.get("article_id") or ""),
                    "text": str(chunk.get("text") or ""),
                }
            )
        citation_validation = validate_answer_citations(answer, chunks or [])
        return {
            "answer": answer,
            "sources": sources,
            "question": question,
            "citation_validation": citation_validation,
        }

    def generate_subanswers(self, subquestions: list, contexts: list) -> list:
        results = []
        for subquestion, context_chunks in zip(subquestions or [], contexts or []):
            result = self.generate(str(subquestion), context_chunks)
            results.append(
                {
                    "subquestion": str(subquestion),
                    "answer": result.get("answer") or "",
                    "sources": result.get("sources") or [],
                }
            )
        return results
