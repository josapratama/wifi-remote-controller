"""Starlink telemetry payload parsers and standby/socket state builders."""
from typing import Any, Dict
from shared.network_utils import wib_time_str


def build_standby_telemetry(dish_ip: str, router_ip: str) -> Dict[str, Any]:
    """Return honest standby state when Starlink Dishy hardware is not connected."""
    return {
        "online": False,
        "hardware_detected": False,
        "device_model": "SpaceX Starlink LEO Terminal (Standby)",
        "state": "STANDBY",
        "state_label": "Siap Dihubungkan (Menunggu Starlink Aktif)",
        "state_color": "sky",
        "downlink_mbps": 0.0,
        "uplink_mbps": 0.0,
        "pop_ping_ms": 0.0,
        "ping_drop_rate": 0.0,
        "snr_db": 0.0,
        "snr_quality": "Menunggu Sinyal Satelit",
        "fraction_obstructed": 0.0,
        "obstruction_percent": 0.0,
        "obstruction_label": "Belum Terkoneksi",
        "azimuth_deg": 0.0,
        "elevation_deg": 0.0,
        "dish_temp_c": 0.0,
        "is_stowed": False,
        "snow_melt_active": False,
        "alerts": ["Perangkat Starlink belum terdeteksi di jaringan lokal"],
        "dish_ip": dish_ip,
        "router_ip": router_ip,
        "uptime_hours": 0.0,
        "last_updated": wib_time_str(),
    }


def build_tcp_only_telemetry(dish_ip: str, router_ip: str, is_stowed: bool = False) -> Dict[str, Any]:
    """Return active state when Dishy TCP port 9200 responds without JSON HTTP telemetry."""
    return {
        "online": True,
        "hardware_detected": True,
        "telemetry_source": "tcp_only",
        "device_model": "SpaceX Starlink LEO Dishy",
        "state": "STOWED" if is_stowed else "CONNECTED",
        "state_label": "Tersimpan (Stowed)" if is_stowed else "Terhubung ke Terminal Starlink",
        "state_color": "amber" if is_stowed else "emerald",
        "downlink_mbps": 0.0,
        "uplink_mbps": 0.0,
        "pop_ping_ms": 0.0,
        "ping_drop_rate": 0.0,
        "snr_db": 0.0,
        "snr_quality": "Terhubung (gRPC Binary Only)",
        "fraction_obstructed": 0.0,
        "obstruction_percent": 0.0,
        "obstruction_label": "Data gRPC biner",
        "azimuth_deg": 0.0,
        "elevation_deg": 0.0,
        "dish_temp_c": 0.0,
        "is_stowed": is_stowed,
        "snow_melt_active": False,
        "alerts": [],
        "dish_ip": dish_ip,
        "router_ip": router_ip,
        "uptime_hours": 0.0,
        "last_updated": wib_time_str(),
    }


def parse_starlink_telemetry(raw: dict, dish_ip: str, router_ip: str) -> Dict[str, Any]:
    """Parse raw Starlink JSON status payload into standardized dictionary."""
    dish = raw.get("dishGetStatus", {})
    obstruction = raw.get("dishGetObstructionMap", {})
    down_bps = dish.get("downlinkThroughputBps", 0.0)
    up_bps = dish.get("uplinkThroughputBps", 0.0)
    pop_ping = dish.get("popPingLatencyMs", 0.0)
    drop_rate = dish.get("popPingDropRate", 0.0)
    snr = dish.get("snr", 0.0)

    obstr_frac = obstruction.get("fractionObstructed", 0.0)
    obstr_pct = round(obstr_frac * 100, 1)
    stowed = bool(dish.get("stowed", False))

    return {
        "online": True,
        "hardware_detected": True,
        "telemetry_source": "json",
        "device_model": "SpaceX Starlink Standard LEO Terminal",
        "state": "STOWED" if stowed else "CONNECTED",
        "state_label": "Tersimpan (Stowed)" if stowed else "Terhubung ke Satelit LEO",
        "state_color": "amber" if stowed else "emerald",
        "downlink_mbps": round(down_bps / 1_000_000, 1),
        "uplink_mbps": round(up_bps / 1_000_000, 1),
        "pop_ping_ms": round(pop_ping, 1),
        "ping_drop_rate": round(drop_rate * 100, 1),
        "snr_db": round(snr, 1),
        "snr_quality": "Optimal" if snr >= 8 else ("Cukup Baik" if snr > 0 else "-"),
        "fraction_obstructed": obstr_frac,
        "obstruction_percent": obstr_pct,
        "obstruction_label": f"Hambatan Langit: {obstr_pct}%" if obstr_pct > 0 else "Langit Bersih (0%)",
        "azimuth_deg": round(dish.get("boresightAzimuthDeg", 0.0), 1),
        "elevation_deg": round(dish.get("boresightElevationDeg", 0.0), 1),
        "dish_temp_c": round(dish.get("deviceState", {}).get("temperature", 0.0), 1),
        "is_stowed": stowed,
        "snow_melt_active": False,
        "alerts": [k for k, v in dish.get("alerts", {}).items() if v],
        "dish_ip": dish_ip,
        "router_ip": router_ip,
        "uptime_hours": round(dish.get("deviceState", {}).get("uptimeS", 0) / 3600, 1),
        "last_updated": wib_time_str(),
    }
