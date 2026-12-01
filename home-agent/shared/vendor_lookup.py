"""Global OUI MAC prefix database and device vendor resolver."""

OUI_VENDOR_DATABASE = {
    "2C:CF:67": "Raspberry Pi Foundation",
    "B8:27:EB": "Raspberry Pi Foundation",
    "DC:A6:32": "Raspberry Pi Foundation",
    "E4:5F:01": "Raspberry Pi Foundation",
    "9C:BF:CD": "Huawei Technologies",
    "00:1E:10": "Huawei Technologies",
    "20:F4:78": "Huawei Technologies",
    "48:46:FB": "Huawei Technologies",
    "B4:F1:DA": "Apple, Inc. (iPhone/iPad)",
    "F0:18:98": "Apple, Inc. (iPhone/Mac)",
    "F4:34:F0": "Apple, Inc. (Apple Watch/TV)",
    "3C:06:30": "Apple, Inc.",
    "A4:83:E7": "Apple, Inc.",
    "DC:72:9B": "Samsung Electronics",
    "F8:04:2E": "Samsung Electronics",
    "5C:51:88": "Samsung Electronics",
    "34:41:5D": "Samsung Galaxy",
    "F0:D4:15": "Xiaomi Communications",
    "64:CE:83": "Xiaomi / Redmi",
    "78:11:DC": "Xiaomi / POCO",
    "54:E4:BD": "Xiaomi Inc.",
    "6A:1D:48": "OPPO Mobile",
    "D8:13:99": "OPPO Mobile",
    "AA:69:DF": "Vivo Mobile Corp",
    "3C:CD:5D": "Vivo Mobile",
    "7A:6A:BF": "Realme Mobile",
    "E6:FE:BB": "Realme Mobile",
    "EE:F5:FB": "Google LLC (Pixel/Nest)",
    "0A:8F:45": "Google LLC (Chromecast)",
    "1A:32:73": "Google LLC (Google Home)",
    "3E:F0:31": "Sony PlayStation / Xperia",
    "04:CF:4B": "LG Electronics (Smart TV)",
    "42:47:7B": "TP-Link Corporation",
    "9A:B9:D3": "Amazon Technologies (Echo/FireTV)",
    "3A:65:45": "Espressif Inc. (ESP32 IoT)",
    "D6:31:13": "Intel Corporate (Laptop Wi-Fi)",
    "7E:25:09": "ASUSTek Computer (ROG/ZenBook)",
    "BE:B3:9A": "Acer Inc.",
    "92:05:74": "Lenovo Group Limited",
    "24:28:FD": "Microsoft Surface / Xbox",
    "C2:5A:A8": "HP Inc. (Laptop)",
    "62:BB:C9": "Dell Inc.",
    "D6:59:8A": "Nintendo Switch",
}


def guess_vendor(hostname: str, mac: str) -> str:
    """Resolve manufacturer name from MAC OUI prefix or hostname heuristics."""
    clean_mac = (mac or "").upper().replace("-", ":")
    prefix = ":".join(clean_mac.split(":")[:3])
    if prefix in OUI_VENDOR_DATABASE:
        return OUI_VENDOR_DATABASE[prefix]

    h = (hostname or "").lower()
    if any(k in h for k in ["redmi", "xiaomi", "poco"]):
        return "Xiaomi"
    if "samsung" in h:
        return "Samsung"
    if "oppo" in h:
        return "OPPO"
    if "vivo" in h:
        return "Vivo"
    if "realme" in h:
        return "Realme"
    if any(k in h for k in ["iphone", "ipad", "apple", "macbook", "ios"]):
        return "Apple, Inc."
    if any(k in h for k in ["laptop", "msft", "desktop", "pc", "windows"]):
        return "Microsoft / PC"
    if any(k in h for k in ["ubuntu", "linux", "debian", "raspberry"]):
        return "Linux / Host"
    if "infinix" in h:
        return "Infinix"
    if "huawei" in h:
        return "Huawei"
    if any(k in h for k in ["tv", "android-tv", "smarttv", "box", "media", "cast"]):
        return "Smart TV / Media Box"
    if any(k in h for k in ["esp", "tuya", "smart", "cctv", "cam"]):
        return "Smart IoT"

    if len(clean_mac) >= 2 and clean_mac[1].upper() in ["2", "6", "A", "E"]:
        return "Perangkat Mobile (Private MAC)"

    return "Wi-Fi Client"
