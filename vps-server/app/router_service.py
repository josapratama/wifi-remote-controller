"""Facade assembling app.routes.* into router_service_router & public_router."""

from app.notify import notify_admin  # noqa: F401
from app.routes.manager import (  # noqa: F401
    TIME_PATTERN, ALLOWED_GROUPS, normalize_band, find_device,
    AgentManager, manager, router_service_router, public_router,
)
import app.routes.wifi_routes  # noqa: F401
import app.routes.device_routes  # noqa: F401
import app.routes.admin_routes  # noqa: F401
import app.routes.network_routes  # noqa: F401
import app.routes.hardware_routes  # noqa: F401
