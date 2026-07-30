from finreportparser.exceptions import (
    BackendUnavailable,
    ConfigError,
    DocumentError,
    ExtractionFailed,
    FinReportParserError,
)


def test_exception_hierarchy():
    assert issubclass(ConfigError, FinReportParserError)
    assert issubclass(DocumentError, FinReportParserError)
    assert issubclass(BackendUnavailable, FinReportParserError)
    assert issubclass(ExtractionFailed, FinReportParserError)


def test_raise_config_error():
    try:
        raise ConfigError("bad")
    except FinReportParserError as e:
        assert "bad" in str(e)
