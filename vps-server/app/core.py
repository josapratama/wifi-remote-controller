"""Facade re-exporting app.core_pkg.* for backward compatibility."""

from app.core_pkg.state import *  # noqa: F401,F403
from app.core_pkg.state import (  # noqa: F401
    _read_json, _write_json, _get_secret, _replace_dict, _replace_list, _hash_sid,
)
from app.core_pkg.auth import *  # noqa: F401,F403
from app.core_pkg.auth import (  # noqa: F401
    _login_failures, _login_locked_until, _rate_limit_keys,
    _public_user, _purge_expired_sessions, _set_session_cookie,
    _origin_is_same_site, _is_ip_allowed,
    _authhub_post, _authhub_error_message, _exchange_code_for_admin, _finish_login,
)
from app.core_pkg.watchdog import *  # noqa: F401,F403
from app.core_pkg.watchdog import _send_agent_command, _run_background_speedtest  # noqa: F401
