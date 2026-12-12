"""Static diagnostics for Python and Node.js repositories."""

from .diagnostics import Finding, Report, diagnose

__all__ = ["Finding", "Report", "diagnose"]
