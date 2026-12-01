import asyncio
import csv
import html
import io
import json
import re
from datetime import datetime
from typing import Dict, Any, List, Optional

from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.core import (
    get_wib_now_str, add_log, client_ip, normalize_mac, require_admin,
    device_metadata, save_metadata,
)
from app.router_service import manager
from app.intelligence.common import advanced_router, esc, csv_safe, parse_number

# 6. Interactive Network Topology & RSSI Heatmap Engine
# ==============================================================================
@advanced_router.get("/api/network/topology")
async def get_network_topology():
    devices = manager.latest_status.get("devices", [])
    optic = manager.latest_status.get("optical_info", {})
    w2g = manager.latest_status.get("wifi_2g", {})
    w5g = manager.latest_status.get("wifi_5g", {})
    health = manager.latest_status.get("network_health", {})

    nodes = [
        {
            "id": "cloud",
            "label": "Internet / Cloud",
            "type": "cloud",
            "icon": "fa-solid fa-globe",
            "status": "online" if health.get("internet_online", True) else "offline",
            "color": "#3b82f6"
        },
        {
            "id": "gpon",
            "label": "Kabel Fiber GPON",
            "type": "fiber",
            "icon": "fa-solid fa-wave-square",
            "rx_power": optic.get("rx_power") or "- dBm",
            "health": optic.get("health_status", "Menunggu Data"),
            "color": "#10b981"
        },
        {
            "id": "router",
            "label": "Huawei HG8145V5",
            "ip": "192.168.100.1",
            "type": "gateway",
            "icon": "fa-solid fa-server",
            "color": "#6366f1"
        },
        {
            "id": "agent",
            "label": "Raspberry Pi Home Agent",
            "ip": "192.168.100.184",
            "type": "agent",
            "icon": "fa-brands fa-raspberry-pi",
            "color": "#ec4899",
            "status": "Terhubung" if manager.active_agent else "Offline"
        },
        {
            "id": "radio_2g",
            "label": f"Wi-Fi 2.4 GHz ({w2g.get('ssid', 'Huawei-2.4G')})",
            "type": "radio",
            "icon": "fa-solid fa-wifi",
            "channel": w2g.get("channel", 6),
            "color": "#f59e0b"
        },
        {
            "id": "radio_5g",
            "label": f"Wi-Fi 5 GHz ({w5g.get('ssid', 'Huawei-5G')})",
            "type": "radio",
            "icon": "fa-solid fa-bolt",
            "channel": w5g.get("channel", 44),
            "color": "#8b5cf6"
        },
        {
            "id": "radio_eth",
            "label": "Gigabit Ethernet (LAN)",
            "type": "radio",
            "icon": "fa-solid fa-network-wired",
            "color": "#06b6d4"
        }
    ]

    edges = [
        {"from": "cloud", "to": "gpon"},
        {"from": "gpon", "to": "router"},
        {"from": "router", "to": "agent"},
        {"from": "router", "to": "radio_2g"},
        {"from": "router", "to": "radio_5g"},
        {"from": "router", "to": "radio_eth"}
    ]

    for d in devices:
        mac = d.get("mac", "").upper()
        meta = device_metadata.get(mac, {})
        h = meta.get("name") or d.get("custom_name") or d.get("hostname", "Device")
        band = d.get("band", "Wi-Fi")
        is_self = d.get("is_self", False)
        rssi = d.get("rssi", -55)
        bars = d.get("signal_bars", 3)
        quality = d.get("signal_quality", "Kuat")
        curr_app = (d.get("app_activity") or {}).get("current_app") or {}

        if is_self or "Kabel" in band or "ETH" in band:
            parent = "radio_eth"
        elif "5G" in band:
            parent = "radio_5g"
        else:
            parent = "radio_2g"

        node_id = f"dev_{mac.replace(':', '_')}"
        nodes.append({
            "id": node_id,
            "label": h,
            "mac": mac,
            "ip": d.get("ip", "-"),
            "vendor": d.get("vendor", "Client"),
            "type": "device",
            "rssi": rssi,
            "signal_bars": bars,
            "signal_quality": quality,
            "current_app": curr_app.get("name", "Browsing"),
            "traffic_mb": d.get("traffic_mb", 0),
            "speed_kbps": d.get("speed_kbps", 0),
            "is_blocked": d.get("is_blocked", False)
        })
        edges.append({"from": parent, "to": node_id})

    return {"nodes": nodes, "edges": edges, "total_devices": len(devices)}


# ==============================================================================
