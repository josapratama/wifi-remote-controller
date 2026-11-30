import asyncio
import os
import re
import socket
import struct
import subprocess
import threading
import time
from typing import Callable, Dict, Optional, Set, Tuple

try:
    from scapy.all import ARP, DNS, DNSQR, DNSRR, Ether, IP, IPv6, Raw, TCP, UDP, AsyncSniffer, conf, sendp
    SCAPY_AVAILABLE = True
except ImportError:
    SCAPY_AVAILABLE = False


def get_interface_mac(iface: str = "wlan0") -> str:
    """Read hardware MAC address for network interface."""
    try:
        import fcntl
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        info = fcntl.ioctl(s.fileno(), 0x8927, struct.pack("256s", bytes(iface, "utf-8")[:15]))
        s.close()
        return ":".join("%02x" % b for b in info[18:24]).upper()
    except Exception:
        # Fallback to sysfs
        sysfs_path = f"/sys/class/net/{iface}/address"
        if os.path.exists(sysfs_path):
            with open(sysfs_path, "r", encoding="utf-8") as f:
                return f.read().strip().upper()
    return ""


def detect_active_interface(default_iface: str = "wlan0") -> str:
    """Read Linux /proc/net/route to find the interface with default gateway (00000000)."""
    try:
        if os.path.exists("/proc/net/route"):
            with open("/proc/net/route", "r", encoding="utf-8") as f:
                for line in f.readlines()[1:]:
                    fields = line.strip().split()
                    if len(fields) >= 2 and fields[1] == "00000000":
                        return fields[0]
    except Exception:
        pass
    return default_iface


def extract_tls_sni(payload: bytes) -> Optional[str]:
    """
    Extract Server Name Indication (SNI) from TLS Client Hello packet (TLS 1.2 and 1.3).
    Returns the target domain name as string, or None if not a Client Hello.
    """
    try:
        # Minimum TLS handshake record header length is 43 bytes
        if len(payload) < 43 or payload[0] != 0x16 or payload[5] != 0x01:
            return None

        session_id_len = payload[43]
        pos = 44 + session_id_len
        if pos + 2 > len(payload):
            return None

        cipher_suites_len = int.from_bytes(payload[pos:pos+2], "big")
        pos += 2 + cipher_suites_len
        if pos + 1 > len(payload):
            return None

        comp_methods_len = payload[pos]
        pos += 1 + comp_methods_len
        if pos + 2 > len(payload):
            return None

        ext_total_len = int.from_bytes(payload[pos:pos+2], "big")
        pos += 2
        ext_end = min(pos + ext_total_len, len(payload))

        while pos + 4 <= ext_end:
            ext_type = int.from_bytes(payload[pos:pos+2], "big")
            ext_len = int.from_bytes(payload[pos+2:pos+4], "big")
            pos += 4

            if ext_type == 0:  # server_name extension (RFC 6066)
                if pos + 5 <= ext_end:
                    name_len = int.from_bytes(payload[pos+3:pos+5], "big")
                    name_bytes = payload[pos+5:pos+5+name_len]
                    return name_bytes.decode("ascii", errors="ignore").lower()
            pos += ext_len
    except Exception:
        pass
    return None


def extract_http_host(payload: bytes) -> Optional[str]:
    """Extract Host header from cleartext HTTP request."""
    try:
        head = payload[:1024].decode("latin1", errors="ignore")
        if head.startswith(("GET ", "POST ", "HEAD ", "PUT ", "DELETE ", "OPTIONS ", "CONNECT ")):
            for line in head.split("\r\n"):
                if line.lower().startswith("host:"):
                    return line.split(":", 1)[1].strip().split(":")[0].lower()
    except Exception:
        pass
    return None


class TransparentInterceptor:
    """
    High-performance network traffic inspector & transparent router.
    Captures authentic DNS, TLS SNI (HTTPS), and HTTP traffic from all connected devices
    without requiring manual DNS configuration on user phones.
    """

    def __init__(
        self,
        iface: str = "wlan0",
        router_ip: str = "192.168.100.1",
        event_callback: Optional[Callable[[str, str, str, float], None]] = None
    ):
        self.iface = detect_active_interface(iface)
        self.router_ip = router_ip
        self.router_mac: str = ""
        self.own_mac: str = get_interface_mac(self.iface)
        self.own_ip: str = "192.168.100.184"
        self.event_callback = event_callback

        # Target devices being monitored: {mac: {"ip": ip, "last_seen": ts}}
        self.target_devices: Dict[str, dict] = {}
        self.ip_to_mac: Dict[str, str] = {}
        self.lock = threading.Lock()

        # Real-time traffic rate measurement (1-second sliding window)
        self.bandwidth_buckets: Dict[str, Dict[str, int]] = {}  # {mac: {"rx": bytes, "tx": bytes, "last_t": ts}}
        self.bandwidth_rates: Dict[str, Dict[str, float]] = {}  # {mac: {"rx_kbps": f, "tx_kbps": f}}

        # Domain event rate limiter: avoid re-logging same domain from same IP every 2 seconds
        self.recent_domain_hits: Dict[str, float] = {}

        # Reverse DNS lookup cache: {ip: domain}
        self.reverse_dns_cache: Dict[str, str] = {}

        self.running = False
        self.arp_thread: Optional[threading.Thread] = None
        self.gc_thread: Optional[threading.Thread] = None
        self.sniffer: Optional[AsyncSniffer] = None

    def setup_kernel_forwarding(self):
        """Configure Linux kernel IP forwarding and iptables NAT/redirect rules."""
        try:
            # Enable IPv4 forwarding
            subprocess.run(["sudo", "sysctl", "-w", "net.ipv4.ip_forward=1"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            # Ensure iptables PREROUTING redirects DNS port 53 (UDP and TCP) to local proxy
            for proto in ["udp", "tcp"]:
                subprocess.run(
                    ["sudo", "iptables", "-t", "nat", "-C", "PREROUTING", "-i", self.iface, "-p", proto, "--dport", "53", "-j", "REDIRECT", "--to-ports", "53"],
                    check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                subprocess.run(
                    ["sudo", "iptables", "-t", "nat", "-A", "PREROUTING", "-i", self.iface, "-p", proto, "--dport", "53", "-j", "REDIRECT", "--to-ports", "53"],
                    check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )

            # Reject DoT (port 853) with TCP reset so Android/iOS devices fall back to standard DNS (port 53)
            subprocess.run(
                ["sudo", "iptables", "-I", "FORWARD", "1", "-i", self.iface, "-p", "tcp", "--dport", "853", "-j", "REJECT", "--reject-with", "tcp-reset"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )

            # Ensure iptables POSTROUTING masquerades forwarded traffic
            subprocess.run(
                ["sudo", "iptables", "-t", "nat", "-A", "POSTROUTING", "-o", self.iface, "-j", "MASQUERADE"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )

            # Drop forwarded heavy RTSP/CCTV camera video streams to protect Wi-Fi airtime
            subprocess.run(["sudo", "iptables", "-I", "FORWARD", "2", "-p", "tcp", "-m", "multiport", "--dports", "554,8554,37777", "-j", "DROP"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run(["sudo", "iptables", "-I", "FORWARD", "3", "-p", "udp", "-m", "multiport", "--dports", "554,8554,37777", "-j", "DROP"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            # Ensure FORWARD accepts forwarded packets
            subprocess.run(
                ["sudo", "iptables", "-I", "FORWARD", "4", "-m", "state", "--state", "RELATED,ESTABLISHED", "-j", "ACCEPT"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            subprocess.run(
                ["sudo", "iptables", "-I", "FORWARD", "5", "-i", self.iface, "-o", self.iface, "-j", "ACCEPT"],
                check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            print("✅ [TransparentInterceptor] Kernel forwarding & iptables NAT aktif.", flush=True)
        except Exception as e:
            print(f"⚠️ [TransparentInterceptor] Warning saat konfigurasi iptables: {e}", flush=True)

    def resolve_router_mac(self) -> str:
        """Find the router's real MAC address from system ARP table."""
        try:
            with open("/proc/net/arp", "r", encoding="utf-8") as f:
                for line in f.readlines()[1:]:
                    parts = line.split()
                    if len(parts) >= 4 and parts[0] == self.router_ip:
                        mac = parts[3].upper()
                        if mac != "00:00:00:00:00:00":
                            self.router_mac = mac
                            return mac
        except Exception:
            pass

        # Try pinging router if not in ARP table
        try:
            subprocess.run(["ping", "-c", "1", "-W", "1", self.router_ip], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            with open("/proc/net/arp", "r", encoding="utf-8") as f:
                for line in f.readlines()[1:]:
                    parts = line.split()
                    if len(parts) >= 4 and parts[0] == self.router_ip:
                        mac = parts[3].upper()
                        if mac != "00:00:00:00:00:00":
                            self.router_mac = mac
                            return mac
        except Exception:
            pass

        return self.router_mac

    def register_device(self, mac: str, ip: str, hostname: str = ""):
        """Register a connected device for active application & traffic tracking."""
        mac = (mac or "").upper().strip()
        ip = (ip or "").strip()
        if not mac or not ip or ip in ("--", "-", "0.0.0.0"):
            return
        if mac == self.own_mac or ip == self.own_ip or ip == self.router_ip:
            return

        # Never redirect IP cameras, CCTV, NVR, Smart bulbs, or IoT sensors
        h = (hostname or "").lower()
        if any(bad in h for bad in ["cam", "cctv", "nvr", "dvr", "camera", "tapo", "ezviz", "ipcam", "tuya"]):
            return
        if ip == "192.168.100.23" or mac == "24:28:FD:16:5B:76":
            return

        with self.lock:
            self.target_devices[mac] = {"ip": ip, "last_seen": time.time()}
            self.ip_to_mac[ip] = mac

    def unregister_device(self, mac: str):
        """Unregister device and restore its ARP state."""
        mac = mac.upper().strip()
        with self.lock:
            dev = self.target_devices.pop(mac, None)
            if dev and dev.get("ip"):
                self.ip_to_mac.pop(dev["ip"], None)
                if SCAPY_AVAILABLE and self.router_mac:
                    self._send_arp_restore(mac, dev["ip"])

    def _send_arp_restore(self, target_mac: str, target_ip: str):
        """Send genuine ARP frames to restore normal router-device direct communication."""
        try:
            if not self.router_mac:
                return
            r_target = Ether(dst=target_mac)/ARP(op=2, pdst=target_ip, hwdst=target_mac, psrc=self.router_ip, hwsrc=self.router_mac)
            r_router = Ether(dst=self.router_mac)/ARP(op=2, pdst=self.router_ip, hwdst=self.router_mac, psrc=target_ip, hwsrc=target_mac)
            sendp([r_target, r_router], iface=self.iface, count=3, verbose=False)
        except Exception:
            pass

    def _gc_loop(self):
        """Periodic background garbage collection to prevent memory leaks on Pi."""
        while self.running:
            try:
                time.sleep(600)  # Every 10 minutes
                now = time.time()
                # 1. Prune domain hits older than 30 minutes
                stale_hits = [k for k, t in list(self.recent_domain_hits.items()) if now - t > 1800]
                for k in stale_hits:
                    self.recent_domain_hits.pop(k, None)

                # 2. Prune devices not seen in 24 hours
                with self.lock:
                    stale_devs = [m for m, info in list(self.target_devices.items()) if now - info.get("last_seen", 0) > 86400]
                    for m in stale_devs:
                        ip = self.target_devices.pop(m, {}).get("ip")
                        if ip:
                            self.ip_to_mac.pop(ip, None)
                        self.bandwidth_buckets.pop(m, None)
                        self.bandwidth_rates.pop(m, None)

                # 3. Limit reverse DNS cache to 5,000 entries
                if len(self.reverse_dns_cache) > 5000:
                    for k in list(self.reverse_dns_cache.keys())[:1000]:
                        self.reverse_dns_cache.pop(k, None)
            except Exception:
                pass

    def _arp_redirect_loop(self):
        """Background thread sending periodic ARP redirections for registered devices."""
        conf.verb = 0
        while self.running:
            try:
                if not self.router_mac:
                    self.resolve_router_mac()

                if self.router_mac and self.own_mac:
                    with self.lock:
                        targets = list(self.target_devices.items())

                    for mac, info in targets:
                        ip = info.get("ip")
                        if not ip:
                            continue
                        try:
                            # Tell device: router IP is at Pi MAC
                            arp_to_dev = Ether(dst=mac)/ARP(op=2, pdst=ip, hwdst=mac, psrc=self.router_ip, hwsrc=self.own_mac)
                            # Tell router: device IP is at Pi MAC
                            arp_to_router = Ether(dst=self.router_mac)/ARP(op=2, pdst=self.router_ip, hwdst=self.router_mac, psrc=ip, hwsrc=self.own_mac)
                            sendp([arp_to_dev, arp_to_router], iface=self.iface, verbose=False)
                        except Exception:
                            pass
            except Exception:
                pass
            time.sleep(2.5)

    def _packet_callback(self, pkt):
        """Inspect packets on wlan0 for authentic app domains and bandwidth measurement."""
        try:
            now = time.time()
            is_ipv4 = pkt.haslayer(IP)
            is_ipv6 = pkt.haslayer(IPv6) if SCAPY_AVAILABLE else False
            if not is_ipv4 and not is_ipv6:
                return

            ip_src = pkt[IP].src if is_ipv4 else str(pkt[IPv6].src)
            ip_dst = pkt[IP].dst if is_ipv4 else str(pkt[IPv6].dst)
            pkt_len = len(pkt)

            # Determine client MAC and traffic direction
            client_mac = ""
            is_upload = False

            if ip_src in self.ip_to_mac:
                client_mac = self.ip_to_mac[ip_src]
                is_upload = True
            elif ip_dst in self.ip_to_mac:
                client_mac = self.ip_to_mac[ip_dst]
                is_upload = False
            elif pkt.haslayer(Ether):
                src_mac = pkt[Ether].src.upper()
                dst_mac = pkt[Ether].dst.upper()
                if src_mac in self.target_devices:
                    client_mac = src_mac
                    is_upload = True
                elif dst_mac in self.target_devices:
                    client_mac = dst_mac
                    is_upload = False

            # Track real-time bandwidth (bytes per second)
            if client_mac:
                b_info = self.bandwidth_buckets.setdefault(client_mac, {"rx": 0, "tx": 0, "last_t": now})
                if is_upload:
                    b_info["tx"] += pkt_len
                else:
                    b_info["rx"] += pkt_len

                dt = now - b_info["last_t"]
                if dt >= 1.0:
                    rx_kbps = round((b_info["rx"] * 8.0) / (dt * 1024.0), 1)
                    tx_kbps = round((b_info["tx"] * 8.0) / (dt * 1024.0), 1)
                    self.bandwidth_rates[client_mac] = {"rx_kbps": rx_kbps, "tx_kbps": tx_kbps}
                    b_info["rx"] = 0
                    b_info["tx"] = 0
                    b_info["last_t"] = now

            if not client_mac or not self.event_callback:
                return

            detected_domain = ""
            data_mb = round(pkt_len / (1024.0 * 1024.0), 4)

            # 1. DNS Query Inspection (UDP/TCP 53) + Learn DNS response IP mapping
            if pkt.haslayer(DNS):
                if pkt.haslayer(DNSQR) and pkt[DNSQR].qname:
                    qname = pkt[DNSQR].qname.decode(errors="ignore").rstrip(".")
                    if qname and "." in qname and not qname.endswith((".local", ".arpa", ".lan")):
                        detected_domain = qname.lower()
                # Reverse DNS Cache: Map resolved IP addresses to the domain name
                if pkt.haslayer(DNSRR) and hasattr(pkt[DNS], "an") and pkt[DNS].an:
                    try:
                        curr_rr = pkt[DNS].an
                        while curr_rr:
                            if hasattr(curr_rr, "type") and curr_rr.type == 1 and hasattr(curr_rr, "rdata") and hasattr(curr_rr, "rrname"):
                                resolved_ip = str(curr_rr.rdata)
                                resolved_name = curr_rr.rrname.decode(errors="ignore").rstrip(".").lower()
                                if resolved_name and "." in resolved_name and not resolved_name.endswith((".local", ".arpa", ".lan")):
                                    self.reverse_dns_cache[resolved_ip] = resolved_name
                            curr_rr = curr_rr.payload if hasattr(curr_rr, "payload") and isinstance(curr_rr.payload, DNSRR) else None
                    except Exception:
                        pass

            # 2. TLS Client Hello SNI Inspection (TCP 443, 853, 8443)
            elif pkt.haslayer(TCP) and (pkt[TCP].dport in (443, 853, 8443) or pkt[TCP].sport in (443, 853, 8443)):
                payload = bytes(pkt[Raw].load) if pkt.haslayer(Raw) else bytes(pkt[TCP].payload)
                if payload:
                    sni = extract_tls_sni(payload)
                    if sni:
                        detected_domain = sni

            # 3. HTTP Cleartext Host Header (TCP 80)
            elif pkt.haslayer(TCP) and pkt[TCP].dport == 80:
                payload = bytes(pkt[Raw].load) if pkt.haslayer(Raw) else bytes(pkt[TCP].payload)
                if payload:
                    host = extract_http_host(payload)
                    if host:
                        detected_domain = host

            # 4. QUIC / Direct Cloud Connection / Known Destination IP
            elif pkt.haslayer(UDP) or pkt.haslayer(TCP):
                remote_ip = ip_dst if is_upload else ip_src
                if remote_ip not in ("192.168.100.1", "192.168.100.184", "255.255.255.255"):
                    cached_dom = self.reverse_dns_cache.get(remote_ip)
                    if cached_dom:
                        detected_domain = cached_dom

            # 5. mDNS (UDP 5353) Smart Home & Media inspection
            if not detected_domain and pkt.haslayer(UDP) and (pkt[UDP].dport == 5353 or pkt[UDP].sport == 5353):
                payload_str = (bytes(pkt[Raw].load) if pkt.haslayer(Raw) else bytes(pkt[UDP].payload)).decode("latin1", errors="ignore").lower()
                if "spotify" in payload_str:
                    detected_domain = "spotify.connect.local"
                elif any(k in payload_str for k in ["googlecast", "chromecast"]):
                    detected_domain = "chromecast.device.local"
                elif "airplay" in payload_str:
                    detected_domain = "airplay.apple.local"

            # Dispatch detected application domain
            if detected_domain:
                dedup_key = f"{client_mac}:{detected_domain}"
                last_hit = self.recent_domain_hits.get(dedup_key, 0)
                # Rate-limit duplicate logs for the same domain to once every 3 seconds
                if now - last_hit > 3.0:
                    self.recent_domain_hits[dedup_key] = now
                    client_ip = ip_src if is_upload else ip_dst
                    self.event_callback(client_mac, client_ip, detected_domain, max(data_mb, 0.05))

        except Exception:
            pass

    def get_device_realtime_bandwidth(self, mac: str) -> Tuple[float, float]:
        """Returns genuine measured (rx_kbps, tx_kbps) for a given device MAC."""
        rates = self.bandwidth_rates.get(mac.upper())
        if rates:
            return (rates.get("rx_kbps", 0.0), rates.get("tx_kbps", 0.0))
        return (0.0, 0.0)

    def start(self):
        """Start the background ARP redirection thread and async packet sniffer."""
        if self.running:
            return
        if not SCAPY_AVAILABLE:
            print("⚠️ [TransparentInterceptor] Scapy tidak terinstall. Mode pasif aktif.", flush=True)
            return

        self.running = True
        self.setup_kernel_forwarding()
        self.resolve_router_mac()

        # Start periodic ARP redirection thread
        self.arp_thread = threading.Thread(target=self._arp_redirect_loop, daemon=True, name="ArpRedirector")
        self.arp_thread.start()

        # Start periodic memory garbage collection thread
        self.gc_thread = threading.Thread(target=self._gc_loop, daemon=True, name="MemoryGC")
        self.gc_thread.start()

        # Start Async packet sniffer on wlan0
        try:
            self.sniffer = AsyncSniffer(
                iface=self.iface,
                filter="udp port 53 or tcp port 443 or tcp port 80 or udp port 443 or udp port 5353 or tcp port 853 or tcp port 8443",
                prn=self._packet_callback,
                store=False
            )
            self.sniffer.start()
            print("🚀 [TransparentInterceptor] Mesin inspeksi paket & ARP redirector aktif!", flush=True)
        except Exception as e:
            print(f"⚠️ [TransparentInterceptor] Gagal memulai AsyncSniffer: {e}", flush=True)

    def stop(self):
        """Gracefully stop sniffer and restore all devices back to direct router communication."""
        self.running = False
        if self.sniffer:
            try:
                self.sniffer.stop()
            except Exception:
                pass

        # Send restore packets for all registered devices
        print("🔄 [TransparentInterceptor] Merestorasi tabel ARP jaringan...", flush=True)
        with self.lock:
            for mac, info in self.target_devices.items():
                ip = info.get("ip")
                if ip:
                    self._send_arp_restore(mac, ip)
        print("✅ [TransparentInterceptor] Restorasi selesai.", flush=True)
