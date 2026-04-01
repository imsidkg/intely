"""Base agent class with shared LLM calling and audit infrastructure."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, TypeVar

import structlog
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import settings
from src.intely_agent.security.audit import AuditLogger

logger = structlog.get_logger()
T = TypeVar("T", bound=BaseModel)


class BaseAgent(ABC):
    """Base class for all Intely agents.

    Provides:
    - LLM calling with primary/fallback provider
    - Structured output parsing via Pydantic
    - Audit logging for every LLM call
    - Tenant-scoped operation
    """

    agent_name: str = "base"

    def __init__(self, tenant_id: str, audit: AuditLogger | None = None) -> None:
        self.tenant_id = tenant_id
        self.audit = audit or AuditLogger(tenant_id)
        self._log = logger.bind(agent=self.agent_name, tenant_id=tenant_id)

        # Primary LLM (Claude)
        self._primary_llm = ChatAnthropic(
            model=settings.llm_primary_model,
            api_key=settings.anthropic_api_key.get_secret_value(),
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

        # Fallback LLM (GPT-4o)
        self._fallback_llm = ChatOpenAI(
            model=settings.llm_fallback_model,
            api_key=settings.openai_api_key.get_secret_value(),
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
        )

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        reraise=True,
    )
    async def call_llm(
        self,
        system_prompt: str,
        user_prompt: str,
        output_schema: type[T],
        *,
        session_id: str = "",
    ) -> T:
        """Call the LLM with structured output parsing.

        Tries the primary provider first, falls back to secondary on failure.
        Every call is audit-logged.
        """
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]

        try:
            structured_llm = self._primary_llm.with_structured_output(output_schema)
            result = await structured_llm.ainvoke(messages)

            await self.audit.log_llm_call(
                agent=self.agent_name,
                model=settings.llm_primary_model,
                prompt_summary=user_prompt[:200],
                session_id=session_id,
            )
            return result

        except Exception as primary_err:
            self._log.warning(
                "primary_llm_failed",
                error=str(primary_err),
                falling_back_to=settings.llm_fallback_model,
            )

            try:
                structured_llm = self._fallback_llm.with_structured_output(output_schema)
                result = await structured_llm.ainvoke(messages)

                await self.audit.log_llm_call(
                    agent=self.agent_name,
                    model=settings.llm_fallback_model,
                    prompt_summary=user_prompt[:200],
                    session_id=session_id,
                )
                return result

            except Exception as fallback_err:
                self._log.error(
                    "all_llm_providers_failed",
                    primary_error=str(primary_err),
                    fallback_error=str(fallback_err),
                )
                raise

    @abstractmethod
    async def run(self, state: dict[str, Any]) -> dict[str, Any]:
        """Execute the agent's core logic. Must be implemented by subclasses."""
        ...
