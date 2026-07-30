from typing import Protocol, runtime_checkable

from finreportparser.types import ChartClassification, ChartMeta


@runtime_checkable
class BaseVLMProvider(Protocol):
    """Structural protocol for chart VLM backends.

    All registered backends should implement these methods. Prefer returning
    ``None`` / ``[]`` over raising when a capability is unavailable.
    """

    def describe_chart(self, image_bytes: bytes) -> ChartMeta | None: ...

    def diagram_to_mermaid_candidates(self, image_bytes: bytes) -> list[str]: ...

    def unload(self) -> None: ...

    def classify_chart(self, image_bytes: bytes) -> ChartClassification | None:
        """Return visual classification; None if backend cannot classify."""
        ...
