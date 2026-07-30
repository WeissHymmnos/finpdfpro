"""FinReportParser — local Chinese financial report PDF parser."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("finreportparser")
except PackageNotFoundError:  # pragma: no cover - editable / source tree
    __version__ = "0.4.0"
