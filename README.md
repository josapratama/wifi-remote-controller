# Huawei HG8145V5 Cloud Wi-Fi & Device Controller ☁️📡

Sistem kontrol dan manajemen jarak jauh terintegrasi tingkat lanjut untuk router **Huawei HG8145V5 GPON ONT (Telkom / IndiHome)** berbasis **Cloud VPS** dan **Home Agent (Raspberry Pi)**.

- **Tanpa IP Publik / Port Forwarding:** Menggunakan arsitektur *outbound WebSocket reverse bridge* yang menembus seluruh batasan CGNAT dan firewall ISP.
- **Data 100% Riil & Transparan:** Zero synthetic/fake traffic. Jika router mati atau kabel LAN terputus, sistem secara jujur melaporkan status terputus tanpa mock data.
- **Proteksi Cerdas & Multi-Saluran:** Dilengkapi pemindai Rogue AP (Evil Twin), bot Telegram dengan tombol interaktif, pengumuman suara Raspberry Pi (TTS Bahasa Indonesia), Web Push PWA, dan step-up 2FA.

---

## 🏛️ Arsitektur Sistem

```mermaid
flowchart LR
    A["📱 HP / Laptop Admin (Di Luar Rumah)"] -->|"HTTPS / WSS / Port 8080"| B["☁️ VPS Cloud (FastAPI Backend)"]
    B <-->|"Outbound WebSocket Bridge (/ws/agent)"| C["🍓 Raspberry Pi 5 Home Agent (Di Rumah)"]
    C <-->|"Kabel LAN Gigabit (192.168.100.1)"| D["🌐 Router Huawei HG8145V5 GPON"]
```

1. **VPS Cloud Server (`vps-server`):**
   - Menjalankan dashboard web SPA real-time dan API FastAPI (Port 8080).
   - Menjaga koneksi WebSocket dua arah ke agen di rumah (`/ws/agent`) dan ke browser admin (`/ws/client`).
   - Autentikasi Single Sign-On (SSO Josapratama / AuthHub OAuth2) dengan proteksi Step-Up 2FA untuk aksi berisiko.
   - Penjadwalan otomatis: Jam tidur anak (Bedtime), Eco-Mode malam hari, kadaluarsa voucher tamu, dan ringkasan mingguan ke Telegram & Discord.
   - Watchdog Agent: Memonitor koneksi Raspberry Pi dan mengirim alert darurat jika agen offline > 5 menit.

2. **Home Agent (`home-agent`):**
   - Daemon Python ringan yang berjalan di Raspberry Pi terhubung kabel LAN ke modem (192.168.100.1).
   - Melakukan koneksi keluar (*outbound WebSocket*) ke VPS, sehingga aman dari blokir firewall ISP.
   - Eksekusi kontrol hardware router: blokir/unblock MAC, saklar Wi-Fi 2.4G & 5G, ganti SSID/password, band steering 5G, dan soft reboot.
   - Driver audit jaringan: Pemindai Evil Twin (`iwlist`), penganalisis kanal Wi-Fi, uji kecepatan internet (`speedtest-cli`), DNS Sinkhole Port 53, Linux `tc` QoS shaper, dan TTS suara speaker (`espeak-ng`).

---

## 🚀 Panduan Deployment

### Langkah 1: Deploy VPS Server (Cloud)

1. Pastikan port 8080 terbuka pada firewall VPS Anda.
2. Salin direktori `vps-server` ke VPS:
   ```bash
   cd vps-server
   ```
3. **Menggunakan Docker Compose (Direkomendasikan):**
   ```bash
   docker compose up -d --build
   ```
   *Atau langsung menggunakan Python:*
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   uvicorn app.main:app --host 0.0.0.0 --port 8080
   ```
4. Buka browser: `https://DOMAIN_ANDA:8080` atau `http://IP_VPS:8080`.
5. Masuk menggunakan akun SSO Admin terdaftar (`josapratama`).

---

### Langkah 2: Deploy Home Agent di Rumah (Raspberry Pi)

1. Hubungkan Raspberry Pi ke port LAN router **Huawei HG8145V5** menggunakan kabel LAN Ethernet.
2. Salin direktori `home-agent` ke Raspberry Pi.
3. Edit file konfigurasi `home-agent/agent_config.env`:
   ```env
   VPS_WS_URL=wss://wifi-controller.josapratama.com/ws/agent
   AGENT_TOKEN=secret-agent-key-2026

   ROUTER_IP=192.168.100.1
   ROUTER_USERNAME=Admin
   ROUTER_PASSWORD=Admin123

   ENABLE_VOICE_ALERT=true
   AUTO_REBOOT_ENABLED=true
   QOS_ENABLED=false
   QOS_IFACE=eth0
   ROUTER_AUTO_MOCK=false
   ```
4. Jalankan script instalasi service otomatis:
   ```bash
   cd home-agent
   chmod +x install_agent_service.sh
   sudo ./install_agent_service.sh
   ```
5. Layanan `wifi-home-agent` akan otomatis mendaftar ke `systemd`, menginstal dependensi (`espeak-ng`, `speedtest-cli`, `wireless-tools`, `iproute2`), dan berjalan 24/7 saat booting.
6. Cek status service di Raspberry Pi:
   ```bash
   sudo systemctl status wifi-home-agent
   ```

---

## 🎛️ Fitur Lengkap Sistem

### 1. Manajemen Jaringan & Perangkat Keras Router
* **Inspeksi Perangkat Real-Time:** Menampilkan daftar nama perangkat, IP, MAC address, vendor OUI, jalur koneksi (2.4G/5G/LAN), kekuatan sinyal (RSSI), dan pemakaian bandwidth.
* **Blokir & Buka Blokir Instan:** Memasukkan MAC address ke blacklist router Huawei secara instan via integrasi form ASP.
* **Master Saklar Wi-Fi & Dual Band:** Matikan/hidupkan frekuensi 2.4 GHz atau 5 GHz secara terpisah tanpa memutus koneksi server kabel LAN.
* **Band Steering 5G:** Mengarahkan perangkat berkemampuan dual-band yang berada dekat router agar pindah ke 5 GHz.
* **Ganti Nama SSID & Sandi:** Memperbarui SSID dan WPA2 key langsung dari dashboard cloud.
* **Remote Soft Reboot:** Me-restart router Huawei secara halus dari jarak jauh saat performa internet menurun.
* **Backup File Konfigurasi XML:** Ekspor file konfigurasi router secara aman.

### 2. Keamanan & Threat Defense
* **Deteksi Rogue AP / Evil Twin:** Pemindai spektrum nirkabel mendeteksi pemancar asing yang meniru nama SSID rumah Anda, dengan verifikasi 5-oktet BSSID multi-band agar tidak memicu alarm palsu pada pemancar sendiri.
* **Penyusup Baru Terdeteksi:** MAC baru yang tersambung memicu pengumuman suara Raspberry Pi dan pesan darurat Telegram dengan tombol aksi: `[🚫 Putus & Blokir]` dan `[👨‍👩‍👧‍👦 Jadikan Keluarga]`.
* **Analisis Interferensi Kanal:** Memetakan interferensi kanal 1, 6, dan 11 sekitar rumah dan merekomendasikan kanal paling optimal.
* **DNS Sinkhole AdBlocker:** Menghalau domain iklan dan pelacak pada port 53 UDP/TCP di jaringan lokal.

### 3. Bandwidth, QoS & Telemetri
* **Pengukur Kecepatan Riil (Speedtest):** Pengujian non-blocking di latar belakang menggunakan `speedtest-cli` tanpa membekukan perintah kontrol lainnya.
* **QoS Traffic Limiter (`traffic_shaper.py`):** Pembatasan kecepatan unduh/unggah per IP/MAC menggunakan antrean kernel Linux **`tc` (Traffic Control HTB)**.
* **Pelacak Kuota FUP Bulanan:** Monitoring pemakaian kuota bulanan IndiHome (misal 1200 GB) dengan kalkulasi sisa hari dan peringatan limit.
* **Wake-on-LAN (WoL):** Mengirim paket sakti UDP 192.168.100.255:9 untuk menyalakan komputer desktop dari luar rumah.

### 4. Otomasi & Akses Tamu
* **Jadwal Jam Tidur (Bedtime Curfew):** Memutus internet perangkat anak secara otomatis pada jam tidur, didahului notifikasi peringatan toleransi 5 menit sebelumnya.
* **Eco-Mode Otomatis:** Mematikan pemancar Wi-Fi 5 GHz atau Guest Wi-Fi pada pukul 23:00 dan menyalakannya kembali pukul 06:00 WIB.
* **Voucher Tamu Sementara:** Menghasilkan kode voucher 6-digit (1 jam, 3 jam, 24 jam) yang secara otomatis membuka blokir MAC dan menguncinya kembali begitu waktu habis.
* **Laporan Mingguan Otomatis:** Setiap Senin pukul 07:00 WIB, ringkasan uptime dan pemakaian dikirim ke Telegram dan Discord Webhook.

### 5. Multi-Saluran Alert & Keamanan Akses
* **Bot Telegram Interaktif:** Mendukung polling callback inline button dari chat Telegram untuk aksi blokir cepat.
* **Notifikasi Suara Bahasa Indonesia:** TTS melalui jack 3.5mm/speaker Raspberry Pi via `espeak-ng`.
* **Web Push (PWA):** Notifikasi standar VAPID Web Push langsung ke browser perangkat admin.
* **Watchdog Agent Offline:** Alert otomatis jika koneksi Raspberry Pi ke VPS putus lebih dari 5 menit.
* **Josapratama SSO & Step-Up 2FA:** Aksi berbahaya (Reboot, Ganti Password Wi-Fi, Restore Sistem) mewajibkan verifikasi ulang password dan kode TOTP 2FA.

---

## 🧪 Pengujian Unit Test

Jalankan test suite pada kedua direktori:

```bash
# Uji keamanan, routing, dan kontrak VPS (30 tests)
cd vps-server
python -m unittest discover -s tests

# Uji shaper tc, BSSID learning, validasi MAC, dan anti-mock data (9 tests)
cd ../home-agent
python -m unittest discover -s tests
```
Semua 39 pengujian dipastikan lulus 100% (`OK`).
