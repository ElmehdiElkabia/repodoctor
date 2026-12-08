"""Static diagnostics for Python repositories."""

from .diagnostics import Finding, Report, diagnose

__all__ = ["Finding", "Report", "diagnose"]
