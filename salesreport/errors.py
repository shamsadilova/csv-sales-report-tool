class ReportError(Exception):
    """Base class - the CLI turns these into a message + exit code 1."""


class InputFileError(ReportError):
    """Missing file, empty file, wrong columns."""


class RowError(ReportError):
    """One bad row. Collected and reported, does not stop the run."""

    def __init__(self, line_number, message, raw=None):
        super().__init__(f"line {line_number}: {message}")
        self.line_number = line_number
        self.message = message
        self.raw = raw


class RateApiError(ReportError):
    """The exchange-rate API was unreachable or answered something unusable."""
