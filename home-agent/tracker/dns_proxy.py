"""RFC 1035 DNS wire parser, sinkhole builder, and UDP proxy protocol."""
import asyncio
import struct
from typing import List, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    from tracker.engine import AppActivityTracker

def extract_qname(data: bytes, offset: int = 12) -> Tuple[str, int]:
    """Parse a domain name from standard DNS wire format starting at offset."""
    labels: List[str] = []
    i = offset
    length = len(data)
    hops = 0

    while i < length and hops < 20:
        hops += 1
        l = data[i]
        if l == 0:
            i += 1
            break
        if (l & 0xC0) == 0xC0:
            # DNS compression pointer
            if i + 1 < length:
                ptr = ((l & 0x3F) << 8) | data[i + 1]
                sub, _ = extract_qname(data, ptr)
                if sub:
                    labels.append(sub)
                i += 2
            else:
                i += 1
            break
        i += 1
        if i + l <= length:
            labels.append(data[i:i + l].decode("utf-8", errors="ignore"))
            i += l
        else:
            break

    return ".".join(labels).lower(), i


def build_dns_sinkhole_response(query_data: bytes) -> bytes:
    """Return an authoritative NXDOMAIN response for blocked domains."""
    if len(query_data) < 12:
        return query_data
    tx_id = query_data[:2]
    # QR=1, AA=1, RA=1, RCODE=3 (NXDOMAIN)
    flags = b"\x85\x83"
    qd_count = query_data[4:6]
    counts = qd_count + b"\x00\x00\x00\x00\x00\x00"
    return tx_id + flags + counts + query_data[12:]


def build_dns_a_response(query_data: bytes, target_ip: str) -> bytes:
    """Return an authoritative A record answer for local DNS overrides."""
    try:
        tx_id = query_data[:2]
        flags = b"\x81\x80"  # Standard response, No error
        _, qend = extract_qname(query_data, 12)
        question_section = query_data[12:qend + 4]

        counts = b"\x00\x01\x00\x01\x00\x00\x00\x00"  # 1 question, 1 answer
        ans_ptr = b"\xc0\x0c"  # pointer to question name
        ans_type_class = b"\x00\x01\x00\x01"  # TYPE A, CLASS IN
        ans_ttl = b"\x00\x00\x00\x3c"  # TTL 60 seconds
        ip_parts = [int(p) for p in target_ip.split(".")]
        ans_rdata = bytes(ip_parts)
        ans_rdlen = b"\x00\x04"

        answer = ans_ptr + ans_type_class + ans_ttl + ans_rdlen + ans_rdata
        return tx_id + flags + counts + question_section + answer
    except Exception:
        return query_data


# ==============================================================================
# Async DNS Proxy Protocol (UDP)
# ==============================================================================

class RealDnsProxyProtocol(asyncio.DatagramProtocol):
    """UDP Datagram Protocol listening for live DNS queries from LAN devices."""

    def __init__(self, tracker: 'AppActivityTracker'):
        self.tracker = tracker
        self.transport = None

    def connection_made(self, transport):
        self.transport = transport

    def datagram_received(self, data: bytes, addr: Tuple[str, int]):
        if len(data) < 12:
            return
        asyncio.create_task(self.handle_query(data, addr))

    async def handle_query(self, data: bytes, addr: Tuple[str, int]):
        client_ip = addr[0]
        try:
            qname, _ = extract_qname(data, 12)
            if not qname:
                return

            mac = self.tracker.resolve_mac_for_ip(client_ip)

            # 1. Local DNS Record Override Check
            local_ip = self.tracker.resolve_local_dns(qname)
            if local_ip:
                resp = build_dns_a_response(data, local_ip)
                if self.transport:
                    self.transport.sendto(resp, addr)
                if mac:
                    self.tracker.record_event(mac, client_ip, qname, data_mb=0.01)
                return

            # 2. Parental Control Selective App Blocker Check
            if mac:
                app_info = self.tracker.classify_domain(qname)
                rule = self.tracker.get_device_rules(mac)
                if app_info["id"] in rule.get("blocked_apps", []):
                    sinkhole = build_dns_sinkhole_response(data)
                    if self.transport:
                        self.transport.sendto(sinkhole, addr)
                    self.tracker.record_event(mac, client_ip, qname, raw_app=app_info, data_mb=0.01)
                    return

            # 3. Forward to Upstream Public DNS (1.1.1.1 / 8.8.8.8)
            resp = await self.tracker.forward_dns_query(data)
            if resp and self.transport:
                self.transport.sendto(resp, addr)

            # 4. Record 100% Genuine Activity Event
            if mac:
                self.tracker.record_event(mac, client_ip, qname, data_mb=0.05)
        except Exception as e:
            pass

