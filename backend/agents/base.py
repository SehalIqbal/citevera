"""
ResearchFlow Server — Base Agent
Abstract base class for all pipeline agents.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Coroutine, Optional

from core.config import settings


# Callback type for streaming progress updates
ProgressCallback = Optional[Callable[[str, str, dict], Coroutine[Any, Any, None]]]


class BaseAgent(ABC):
    """Abstract base for all ResearchFlow agents."""

    name: str = "base"

    def __init__(self):
        self.llm = settings.get_llm(temperature=self.default_temperature)

    @property
    def default_temperature(self) -> float:
        return 0.3

    @abstractmethod
    async def run(self, state: dict, on_progress: ProgressCallback = None) -> dict:
        """Execute the agent and return updated state."""
        ...

    async def _notify(
        self,
        callback: ProgressCallback,
        message: str,
        data: dict | None = None,
    ) -> None:
        """Send a progress notification if a callback is set."""
        if callback:
            await callback(self.name, message, data or {})

    async def _ainvoke_llm(self, messages: list) -> str:
        """Async invoke the LLM and extract text content."""
        response = await self.llm.ainvoke(messages)
        return (getattr(response, "content", None) or getattr(response, "text", "") or "").strip()
