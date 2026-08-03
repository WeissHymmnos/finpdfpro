"""Composable pipeline stages — design borrowed from MinerU / Marker.

MinerU exposes composable stages and backends (pipeline vs VLM).
Marker runs a multi-stage convert (layout → extract → order → format).

This module documents and names the stages used by FinReportParser without
forcing a full rewrite of ``orchestrator.parse_pdf``. Stages are pure data
descriptors for observability, tests, and future pluggable backends.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

StageName = Literal[
    "method_select",  # MinerU-style auto|txt|ocr
    "text_layer",  # Marker digital path / PyMuPDF
    "layout_route",  # page class + OCR/structure/VLM flags
    "ocr",  # scanned path
    "tables_text",  # zero-load text-layer tables
    "tables_structure",  # PP-Structure / MinerU table backend
    "vlm_charts",  # edge / smolvlm charts
    "reading_order",  # column-aware sort (Marker/MinerU)
    "postprocess",  # HF strip, table repair, formula, cross-page
    "emit",  # markdown / json / content_list
]


@dataclass
class StageTrace:
    """Per-document or per-page stage bookkeeping."""

    name: StageName
    status: Literal["pending", "skipped", "ok", "error"] = "pending"
    detail: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)


# Default stage order for the native pipeline backend (inspired by both tools).
PIPELINE_STAGE_ORDER: tuple[StageName, ...] = (
    "method_select",
    "text_layer",
    "layout_route",
    "tables_text",
    "ocr",
    "tables_structure",
    "vlm_charts",
    "reading_order",
    "postprocess",
    "emit",
)


def default_stage_plan() -> list[StageTrace]:
    return [StageTrace(name=n) for n in PIPELINE_STAGE_ORDER]


def mark_stage(
    plan: list[StageTrace],
    name: StageName,
    status: Literal["pending", "skipped", "ok", "error"],
    *,
    detail: str = "",
    **metrics: Any,
) -> None:
    for s in plan:
        if s.name == name:
            s.status = status
            s.detail = detail
            s.metrics.update(metrics)
            return
    plan.append(StageTrace(name=name, status=status, detail=detail, metrics=dict(metrics)))
