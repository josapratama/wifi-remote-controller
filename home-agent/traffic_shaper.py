"""Optional per-IP bandwidth shaper using Linux tc (HTB).

IMPORTANT: tc only shapes traffic that *leaves this host's interface*. It is effective
for other LAN devices only if the Raspberry Pi acts as their gateway / router
(e.g. bridge or routed mode). Enable explicitly:
    QOS_ENABLED=true  QOS_IFACE=eth0
Without that, limits are only stored (soft rules) and no tc command is executed.
"""
import asyncio
import ipaddress
import logging
import os

log = logging.getLogger("agent.qos")
ROOT_HANDLE = "1:"
DEFAULT_CLASS = "1:ffff"


def class_id_for_ip(ip: str) -> str:
    """Stable HTB class id (1:<hex>) derived from the last two octets of an IPv4."""
    packed = ipaddress.IPv4Address(ip).packed
    minor = ((packed[2] << 8) | packed[3]) or 1
    if minor == 0xFFFF:  # reserved for the default class
        minor = 0xFFFE
    return f"1:{minor:x}"


def _check_iface(iface: str) -> None:
    if not iface or not iface.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise ValueError("Nama interface tidak valid")


def build_limit_commands(iface: str, ip: str, mbps: float) -> list:
    """Return tc commands (argv lists, no shell) capping egress rate for one IPv4."""
    _check_iface(iface)
    ipaddress.IPv4Address(ip)
    if mbps <= 0:
        raise ValueError("mbps harus > 0")
    cid = class_id_for_ip(ip)
    rate = f"{mbps:g}mbit"
    return [
        ["tc", "class", "replace", "dev", iface, "parent", ROOT_HANDLE, "classid", cid,
         "htb", "rate", rate, "ceil", rate],
        ["tc", "filter", "replace", "dev", iface, "protocol", "ip", "parent", ROOT_HANDLE,
         "prio", "1", "u32", "match", "ip", "dst", f"{ip}/32", "flowid", cid],
    ]


def build_clear_commands(iface: str, ip: str) -> list:
    _check_iface(iface)
    ipaddress.IPv4Address(ip)
    cid = class_id_for_ip(ip)
    return [
        ["tc", "filter", "del", "dev", iface, "protocol", "ip", "parent", ROOT_HANDLE,
         "prio", "1", "u32", "match", "ip", "dst", f"{ip}/32"],
        ["tc", "class", "del", "dev", iface, "classid", cid],
    ]


def build_init_commands(iface: str) -> list:
    _check_iface(iface)
    return [
        ["tc", "qdisc", "replace", "dev", iface, "root", "handle", ROOT_HANDLE, "htb", "default", "ffff"],
        ["tc", "class", "replace", "dev", iface, "parent", ROOT_HANDLE, "classid", DEFAULT_CLASS,
         "htb", "rate", "1000mbit"],
    ]


class TrafficShaper:
    def __init__(self):
        self.enabled = os.getenv("QOS_ENABLED", "false").lower() == "true"
        self.iface = os.getenv("QOS_IFACE", "eth0")
        self._initialized = False

    async def _run(self, cmds: list) -> bool:
        for argv in cmds:
            proc = await asyncio.create_subprocess_exec(
                *argv, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
            _, err = await proc.communicate()
            if proc.returncode != 0:
                log.warning("tc gagal (%s): %s", " ".join(argv), err.decode().strip())
                return False
        return True

    async def apply(self, ip: str, mbps: float) -> dict:
        """Apply (mbps>0) or remove (mbps<=0) a limit for ip."""
        if not self.enabled:
            return {"enforced": False, "reason": "QOS_ENABLED=false (aturan hanya disimpan)"}
        try:
            if not self._initialized:
                if not await self._run(build_init_commands(self.iface)):
                    return {"enforced": False, "reason": "Gagal inisialisasi tc"}
                self._initialized = True
            cmds = build_limit_commands(self.iface, ip, mbps) if mbps > 0 else build_clear_commands(self.iface, ip)
            ok = await self._run(cmds)
            return {"enforced": ok, "reason": "" if ok else "perintah tc gagal"}
        except (ValueError, OSError) as e:
            return {"enforced": False, "reason": str(e)}
