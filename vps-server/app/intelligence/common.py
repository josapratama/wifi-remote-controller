"""
Advanced Intelligence Suite: AI Copilot, Topology, FUP, Threat Defense & QoS
Module: advanced_intelligence.py (Enterprise Wi-Fi Controller)
Provides:
- AI Network Copilot Natural Language Reasoning Engine (/api/copilot/chat)
- Interactive Network Topology & RSSI Signal Heatmap Engine (/api/network/topology)
- IndiHome Fair Usage Policy (FUP) Monthly Tracker (/api/fup/*)
- Wi-Fi Threat Defense Center & Intruder Alert Engine (/api/security/*)
- Per-Device App Activity & Web Browsing Telemetry (/api/devices/{mac}/activity, /api/activity/overview)
- Parental Screen Time & Daily Quota Limits (/api/devices/{mac}/limits)
- QoS Bandwidth Speed Limiter (/api/devices/{mac}/speed-limit)
- Remote Wake-on-LAN (WoL) Trigger (/api/devices/{mac}/wake)
- CSV, HTML & Backup Config Exporters
"""

import asyncio
import csv
import io
import json
import re
from datetime import datetime
from typing import Dict, Any, List, Optional
import html

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.core import (
    get_wib_now_str, add_log, client_ip, normalize_mac, require_admin,
    device_metadata, save_metadata
)
from app.router_service import manager

advanced_router = APIRouter(dependencies=[Depends(require_admin)])


def esc(value) -> str:
    """HTML-escape any dynamic value (device names are attacker-controlled DHCP hostnames)."""
    return html.escape(str(value if value is not None else ""), quote=True)


def csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    text = str(value if value is not None else "")
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def parse_number(value, name: str, minimum: float, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{name} harus berupa angka")
    if not minimum <= number <= maximum:
        raise HTTPException(status_code=400, detail=f"{name} harus antara {minimum:g} dan {maximum:g}")
    return number

# ==============================================================================
