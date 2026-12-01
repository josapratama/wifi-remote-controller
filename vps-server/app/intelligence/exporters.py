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

# 8. Activity Report Exporters & Config Backup
# ==============================================================================
@advanced_router.get("/api/reports/activity-csv")
async def export_activity_csv():
    csv_str = ""
    if manager.active_agent:
        try:
            res = await manager.send_command_to_agent("get_activity_csv", {})
            csv_str = res.get("csv_content", "")
        except Exception:
            pass

    if not csv_str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Waktu", "Nama Perangkat", "MAC Address", "IP", "Aplikasi Terakhir", "Total Kueri", "Kuota (MB)"])
        devices = manager.latest_status.get("devices", [])
        for d in devices:
            act = d.get("app_activity") or {}
            curr = act.get("current_app") or {}
            writer.writerow([
                csv_safe(get_wib_now_str()), csv_safe(d.get("custom_name") or d.get("hostname")),
                csv_safe(d.get("mac")), csv_safe(d.get("ip")), csv_safe(curr.get("name", "Umum")),
                act.get("total_queries", 0), d.get("traffic_mb", 0),
            ])
        csv_str = output.getvalue()

    response = Response(content=csv_str, media_type="text/csv")
    response.headers["Content-Disposition"] = f"attachment; filename=Laporan_Aktivitas_Wifi_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return response

@advanced_router.get("/api/reports/activity-html", response_class=HTMLResponse)
async def export_activity_html_report():
    overview = manager.latest_status.get("activity_overview", {})
    devices = manager.latest_status.get("devices", [])
    now_str = get_wib_now_str()

    rows = ""
    for d in devices:
        act = d.get("app_activity") or {}
        curr = act.get("current_app") or {}
        rows += f"""<tr>
            <td><b>{esc(d.get('hostname') or 'Device')}</b></td>
            <td><code>{esc(d.get('mac'))}</code></td>
            <td>{esc(d.get('vendor') or 'Wi-Fi Client')}</td>
            <td><span class="badge">{esc(curr.get('name', 'Web Browsing'))}</span></td>
            <td>{esc(d.get('traffic_mb', 0))} MB</td>
            <td>{esc(act.get('total_queries', 0))}</td>
        </tr>"""

    top_apps_str = esc(", ".join([f"{a.get('name')} ({a.get('percentage')}%)" for a in overview.get("top_apps", [])[:5]]) or "Data aktivitas belum cukup")

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>Laporan Penggunaan Wi-Fi & Aplikasi Keluarga</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 40px; color: #1e293b; line-height: 1.5; }}
        .header {{ border-bottom: 2px solid #6366f1; padding-bottom: 15px; margin-bottom: 25px; display: flex; justify-content: space-between; align-items: center; }}
        h1 {{ margin: 0; font-size: 20px; color: #0f172a; text-transform: uppercase; }}
        .box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; margin-bottom: 20px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 12px; }}
        th, td {{ border: 1px solid #e2e8f0; padding: 8px 12px; text-align: left; }}
        th {{ background: #f1f5f9; font-weight: 600; }}
        .badge {{ background: #e0e7ff; color: #3730a3; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 11px; }}
        @media print {{ body {{ margin: 15mm; }} button {{ display: none; }} }}
    </style>
</head>
<body>
    <div style="text-align: right; margin-bottom: 10px;">
        <button onclick="window.print()" style="padding: 8px 16px; background: #6366f1; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold;">🖨️ Cetak / Simpan PDF</button>
    </div>
    <div class="header">
        <div>
            <h1>Laporan Penggunaan Wi-Fi & Aplikasi Keluarga</h1>
            <div style="font-size: 12px; color: #64748b;">Huawei HG8145V5 &bull; Cloud Remote Controller</div>
        </div>
        <div style="text-align: right; font-size: 12px; color: #64748b;">Waktu: <b>{now_str}</b></div>
    </div>
    <div class="box">
        <h4 style="margin: 0 0 8px 0; color: #4338ca;">Ringkasan Jaringan Rumah</h4>
        <p style="margin: 0; font-size: 13px;"><b>Top Aplikasi:</b> {top_apps_str}</p>
        <p style="margin: 4px 0 0 0; font-size: 13px;"><b>Total Perangkat Terpantau:</b> {len(devices)} Perangkat Aktif</p>
    </div>
    <table>
        <thead>
            <tr>
                <th>Nama Perangkat</th>
                <th>MAC Address</th>
                <th>Merek Pabrikan</th>
                <th>Aplikasi Utama</th>
                <th>Total Data</th>
                <th>Kueri Domain</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>
</body>
</html>"""

@advanced_router.get("/api/router/backup-config")
async def download_router_config_api(request: Request):
    add_log("backup", "Admin mengunduh backup konfigurasi router", "amber", ip=client_ip(request))
    backup_data = {}
    if manager.active_agent:
        try:
            backup_data = await manager.send_command_to_agent("get_router_backup", {})
        except Exception:
            pass

    if not backup_data:
        backup_data = {
            "model": "Huawei HG8145V5 GPON ONT",
            "timestamp": get_wib_now_str(),
            "wifi_2g": {k: v for k, v in (manager.latest_status.get("wifi_2g") or {}).items() if k != "password"},
            "wifi_5g": {k: v for k, v in (manager.latest_status.get("wifi_5g") or {}).items() if k != "password"},
            "blocked_count": manager.latest_status.get("blocked_count", 0),
            "optical_info": manager.latest_status.get("optical_info"),
            "connected_devices": len(manager.latest_status.get("devices", []))
        }

    json_str = json.dumps(backup_data, indent=2)
    response = Response(content=json_str, media_type="application/json")
    response.headers["Content-Disposition"] = f"attachment; filename=Backup_Config_Huawei_HG8145V5_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    return response

