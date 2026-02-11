from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class RolePlugin(ABC):
    """Contract for role-specific behavior injected into engine orchestration."""

    role_id: str
    allowed_intents: list[str]
    tone_profile: dict[str, Any]
    domain_rules: dict[str, Any]

    @abstractmethod
    def response_postprocess(self, response: Any) -> Any:
        """Modify or replace orchestrator response before adapters return it."""
        raise NotImplementedError

