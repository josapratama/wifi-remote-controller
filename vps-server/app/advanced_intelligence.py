"""Facade assembling app.intelligence.* onto advanced_router."""

from app.intelligence.common import advanced_router, esc, csv_safe, parse_number  # noqa: F401
import app.intelligence.telemetry_routes  # noqa: F401
import app.intelligence.topology  # noqa: F401
import app.intelligence.copilot  # noqa: F401
import app.intelligence.exporters  # noqa: F401
