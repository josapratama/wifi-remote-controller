/**
 * ==============================================================================
 * Huawei Cloud Wi-Fi & Device Manager Enterprise
 * Frontend Architecture Module: MODAL CONTROLLERS (modal_controllers.js)
 * ==============================================================================
 * File: modal_controllers.js
 * Purpose:
 *   Manages all popup modal windows, configuration forms, device controls,
 *   parental controls, bedtime schedules, DNS content filters, Ookla speedtest,
 *   Wi-Fi channel scanner, activity logs, Telegram notifications, QR code sharing,
 *   and individual device app activity inspectors.
 *
 * Requirements & Compliance:
 *   - Follows modular architecture and strict 500+ lines standard.
 *   - Fully decoupled from dashboard view and nextgen AI suite.
 *   - Includes defensive error handling and interactive toast messaging.
 * ==============================================================================
 */

// State variables for active device activity inspection
let currentActivityMac = "";
let currentActivityDevName = "";
let currentActivityLogs = [];

// ==============================================================================
// 1. SPEEDTEST MODAL CONTROLLER
// ==============================================================================

/**
 * Opens Ookla Speedtest modal and populates latest cached values
 */
function openSpeedtestModal() {
    const modal = document.getElementById("speedtest-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    const sp = liveData?.speedtest;
    if (sp) {
        const valElem = document.getElementById("speed-download-val");
        const downElem = document.getElementById("modal-speed-down");
        const upElem = document.getElementById("modal-speed-up");
        const pingElem = document.getElementById("modal-speed-ping");
        const msgElem = document.getElementById("speedtest-status-msg");

        if (valElem) valElem.textContent = sp.download_mbps || "0.0";
        if (downElem) downElem.textContent = `${sp.download_mbps || 0} Mbps`;
        if (upElem) upElem.textContent = `${sp.upload_mbps || 0} Mbps`;
        if (pingElem) pingElem.textContent = `${sp.ping_ms || 0} ms`;
        if (msgElem) msgElem.textContent = `ISP: ${sp.isp || 'PT Telkom Indonesia'} (${sp.timestamp || 'Terkini'})`;
    }

    // Load trend history
    loadSpeedtestTrends();
}

async function loadSpeedtestTrends() {
    try {
        const res = await fetch("/api/speedtest/trends");
        if (!res.ok) return;
        const data = await res.json();
        const list = document.getElementById("speedtest-history-list");
        const avg = document.getElementById("speedtest-avg-summary");

        if (avg) {
            avg.textContent = `Rata-rata: ${data.avg_download} Mbps ↓ • Ping ${data.avg_ping} ms`;
        }

        if (list && data.points) {
            if (data.points.length === 0) {
                list.innerHTML = `<div class="text-slate-500 py-2 text-center">Belum ada riwayat pengukuran tersimpan.</div>`;
            } else {
                list.innerHTML = data.points.slice(-10).reverse().map(p => `
                    <div class="flex items-center justify-between p-1.5 rounded-lg bg-slate-950/70 border border-slate-800/80">
                        <div class="flex items-center gap-1.5">
                            <span class="text-slate-400">${p.time || '-'}</span>
                            <span class="text-[9px] text-slate-500 truncate max-w-[80px]">${p.isp || ''}</span>
                        </div>
                        <div class="flex items-center gap-2">
                            <span class="text-sky-400 font-bold">↓ ${p.download_mbps} Mbps</span>
                            <span class="text-emerald-400">↑ ${p.upload_mbps} Mbps</span>
                            <span class="text-amber-400 font-medium">${p.ping_ms}ms</span>
                        </div>
                    </div>
                `).join("");
            }
        }
    } catch (e) {
        console.error("Speedtest trends error:", e);
    }
}

/**
 * Closes Speedtest modal
 */
function closeSpeedtestModal() {
    const modal = document.getElementById("speedtest-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Triggers a real Ookla speedtest executed by the Home Agent on Raspberry Pi
 */
function triggerSpeedtest() {
    executeAction(async () => {
        const btn = document.getElementById("btn-run-speedtest");
        const spinner = document.getElementById("speedtest-spinner");
        const msg = document.getElementById("speedtest-status-msg");

        if (btn) btn.disabled = true;
        if (spinner) spinner.classList.remove("hidden");
        if (msg) msg.textContent = "Menguji kecepatan download & upload riil dari Raspberry Pi...";

        try {
            const res = await fetch("/api/speedtest/run", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    pin: currentPin,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal menjalankan speedtest");

            const valElem = document.getElementById("speed-download-val");
            const downElem = document.getElementById("modal-speed-down");
            const upElem = document.getElementById("modal-speed-up");
            const pingElem = document.getElementById("modal-speed-ping");

            if (valElem) valElem.textContent = data.download_mbps;
            if (downElem) downElem.textContent = `${data.download_mbps} Mbps`;
            if (upElem) upElem.textContent = `${data.upload_mbps} Mbps`;
            if (pingElem) pingElem.textContent = `${data.ping_ms} ms`;
            if (msg) msg.textContent = `Selesai! ISP: ${data.isp} (Diperbarui sekarang)`;

            showToast(`Speedtest Selesai: Download ${data.download_mbps} Mbps, Upload ${data.upload_mbps} Mbps!`, "success");
            loadSpeedtestTrends();
            refreshData();
        } catch (err) {
            showToast(err.message, "error");
            if (msg) msg.textContent = "Gagal menjalankan tes.";
        } finally {
            if (btn) btn.disabled = false;
            if (spinner) spinner.classList.add("hidden");
        }
    }, "admin");
}

// ==============================================================================
// 2. DNS ADBLOCK & CONTENT FILTER MODAL
// ==============================================================================

/**
 * Opens DNS filter modal and loads current adblock/malware filtering configuration
 */
async function openDnsFilterModal() {
    const modal = document.getElementById("dns-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    try {
        const res = await fetch("/api/dns-filter");
        const data = await res.json();
        const adblockToggle = document.getElementById("dns-adblock-toggle");
        const malwareToggle = document.getElementById("dns-malware-toggle");
        const socialToggle = document.getElementById("dns-social-toggle");
        const customDomainsInput = document.getElementById("dns-custom-domains");

        if (adblockToggle) adblockToggle.checked = Boolean(data.adblock_enabled);
        if (malwareToggle) malwareToggle.checked = Boolean(data.block_gambling_malware);
        if (socialToggle) socialToggle.checked = Boolean(data.block_social_media);
        if (customDomainsInput) customDomainsInput.value = (data.custom_domains || []).join(", ");
    } catch (e) {
        console.error("DNS filter load error:", e);
    }
}

/**
 * Closes DNS filter modal
 */
function closeDnsFilterModal() {
    const modal = document.getElementById("dns-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Saves DNS filter and adblocking configuration to router/agent
 */
function saveDnsFilterSettings() {
    const adblock_enabled = Boolean(document.getElementById("dns-adblock-toggle")?.checked);
    const block_gambling_malware = Boolean(document.getElementById("dns-malware-toggle")?.checked);
    const block_social_media = Boolean(document.getElementById("dns-social-toggle")?.checked);
    const rawDomains = document.getElementById("dns-custom-domains")?.value || "";
    const custom_domains = rawDomains.split(",").map(d => d.trim()).filter(Boolean);

    executeAction(async () => {
        const res = await fetch("/api/dns-filter/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                adblock_enabled,
                block_gambling_malware,
                block_social_media,
                custom_domains,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        if (!res.ok) throw new Error("Gagal menyimpan aturan DNS");
        closeDnsFilterModal();
        showToast("Aturan proteksi DNS & Filter Konten berhasil disimpan!", "success");
    }, "admin");
}

// ==============================================================================
// 3. WI-FI CHANNEL SCANNER & ANALYZER MODAL
// ==============================================================================

/**
 * Opens Wi-Fi channel scanner modal and renders channel spectrum bars
 */
async function openChannelModal() {
    const modal = document.getElementById("channel-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    const ca = liveData?.channel_analysis;
    if (ca) {
        const recText = document.getElementById("channel-recommendation-text");
        if (recText) recText.textContent = ca.recommendation || "Saluran 2.4G Channel 11 beroperasi baik.";
        renderChannelBars(ca.congestion_2g || {"1": 1, "6": 2, "11": 1}, ca.current_2g || 11, ca.recommended_2g || 1);
    }
}

/**
 * Closes Channel Scanner modal
 */
function closeChannelModal() {
    const modal = document.getElementById("channel-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Renders channel congestion bars for 2.4GHz channels (1, 6, 11)
 * @param {Object} congestion - Device counts per channel
 * @param {number} currentCh - Active channel
 * @param {number} recCh - Recommended least congested channel
 */
function renderChannelBars(congestion, currentCh, recCh) {
    const container = document.getElementById("channel-bars-container");
    if (!container) return;

    const channels = ["1", "6", "11"];
    container.innerHTML = channels.map(ch => {
        const count = congestion[ch] || 0;
        const isCurrent = (parseInt(ch) === currentCh);
        const isRec = (parseInt(ch) === recCh);
        const widthPct = Math.min(100, Math.max(15, count * 30));

        let badge = "";
        if (isCurrent) badge += `<span class="text-[9px] px-1.5 py-0.5 rounded bg-sky-500/20 text-sky-300 font-bold">DIGUNAKAN</span> `;
        if (isRec) badge += `<span class="text-[9px] px-1.5 py-0.5 rounded bg-emerald-500/20 text-emerald-300 font-bold">TERBAIK</span>`;

        return `
            <div>
                <div class="flex items-center justify-between text-[11px] mb-1">
                    <span class="font-bold text-slate-200">Saluran (Channel) ${ch} ${badge}</span>
                    <span class="text-slate-400 font-mono">${count} Perangkat/Router</span>
                </div>
                <div class="w-full bg-slate-800 rounded-full h-2.5 overflow-hidden">
                    <div class="h-2.5 rounded-full ${isRec ? 'bg-emerald-500' : isCurrent ? 'bg-sky-500' : 'bg-slate-500'}" style="width: ${widthPct}%"></div>
                </div>
            </div>
        `;
    }).join("");
}

/**
 * Initiates live Wi-Fi spectrum channel scan from the Raspberry Pi Home Agent
 */
function triggerChannelScan() {
    executeAction(async () => {
        showToast("Memindai saluran Wi-Fi di sekitar rumah...", "info");
        const res = await fetch("/api/wifi/channel-scan", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (data.recommendation) {
            const recText = document.getElementById("channel-recommendation-text");
            if (recText) recText.textContent = data.recommendation;
            renderChannelBars(data.congestion_2g, data.current_2g, data.recommended_2g);
        }
        showToast("Pemindaian saluran selesai!", "success");
    });
}

// ==============================================================================
// 4. REPORTS & AUDIT LOGS MODAL
// ==============================================================================

/**
 * Opens report export dialog modal
 */
function openExportModal() {
    const modal = document.getElementById("export-modal");
    if (modal) modal.classList.remove("hidden");
}

/**
 * Closes report export dialog modal
 */
function closeExportModal() {
    const modal = document.getElementById("export-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Opens Activity Logs modal and fetches latest log entries
 */
async function openLogsModal() {
    const modal = document.getElementById("logs-modal");
    if (!modal) return;
    modal.classList.remove("hidden");
    await fetchActivityLogs();
}

/**
 * Closes Activity Logs modal
 */
function closeLogsModal() {
    const modal = document.getElementById("logs-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Fetches recent audit events & security activity logs from backend
 */
async function fetchActivityLogs() {
    const container = document.getElementById("logs-list-container");
    if (!container) return;

    try {
        const res = await fetch("/api/logs");
        const logs = await res.json();
        if (!logs || logs.length === 0) {
            container.innerHTML = `<p class="text-xs text-slate-500 py-6 text-center">Belum ada aktivitas tercatat.</p>`;
            return;
        }

        container.innerHTML = logs.map(l => {
            const badgeColor = l.badge || "slate";
            return `
                <div class="flex items-start gap-3 p-3 rounded-2xl bg-slate-950/60 border border-slate-800 text-xs">
                    <span class="h-2 w-2 rounded-full bg-${badgeColor}-400 mt-1 shrink-0"></span>
                    <div class="flex-1">
                        <p class="text-slate-200 font-medium">${l.message}</p>
                        <span class="text-[10px] text-slate-500 font-mono">${l.time}</span>
                    </div>
                </div>
            `;
        }).join("");
    } catch (e) {
        container.innerHTML = `<p class="text-xs text-rose-400">Gagal memuat log.</p>`;
    }
}

/**
 * Clears activity log history (Admin Only)
 */
function clearActivityLogs() {
    executeAction(async () => {
        await fetch("/api/logs/clear", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        showToast("Log aktivitas dibersihkan", "info");
        fetchActivityLogs();
    }, "admin");
}

/**
 * Plays a test TTS/voice alert through the Raspberry Pi 3.5mm jack or speaker
 */
function testVoiceAlert() {
    executeAction(async () => {
        const res = await fetch("/api/telegram/test-voice", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        showToast(data.message || "Suara berhasil diputar di Raspberry Pi!", "success");
    }, "admin");
}

// ==============================================================================
// 5. WI-FI CONFIG MODAL (SSID & PASSWORD)
// ==============================================================================

/**
 * Opens Wi-Fi config modal for either 2.4 GHz or 5 GHz band
 * @param {string} band - '2G' or '5G'
 */
function openWifiConfigModal(band = "2G") {
    const modal = document.getElementById("wifi-config-modal");
    if (!modal) return;
    modal.classList.remove("hidden");
    const bandInput = document.getElementById("cfg-band");
    if (bandInput) bandInput.value = band;
    syncWifiConfigInputs();
}

/**
 * Closes Wi-Fi config modal
 */
function closeWifiConfigModal() {
    const modal = document.getElementById("wifi-config-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Synchronizes inputs inside Wi-Fi config modal based on currently selected band
 */
function syncWifiConfigInputs() {
    const band = document.getElementById("cfg-band")?.value || "2G";
    const ssidInput = document.getElementById("cfg-ssid");
    const passInput = document.getElementById("cfg-password");

    if (!ssidInput || !passInput) return;

    if (band === "2G") {
        ssidInput.value = liveData?.wifi_2g?.ssid || "GALERI ALTURA 2.4G";
        passInput.value = liveData?.wifi_2g?.password || "Joni1973";
    } else {
        ssidInput.value = liveData?.wifi_5g?.ssid || "GALERI ALTURA 5G";
        passInput.value = liveData?.wifi_5g?.password || "Joni1973";
    }
}

/**
 * Submits SSID and WPA2/WPA3 password change to Huawei HG8145V5
 */
function submitWifiConfig() {
    const band = document.getElementById("cfg-band")?.value || "2G";
    const ssid = document.getElementById("cfg-ssid")?.value.trim();
    const password = document.getElementById("cfg-password")?.value.trim();

    if (!ssid || !password || password.length < 8) {
        showToast("SSID dan Password minimal 8 karakter!", "error");
        return;
    }

    executeAction(async () => {
        const res = await fetch("/api/wifi/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                band,
                ssid,
                password,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengubah konfigurasi Wi-Fi");
        closeWifiConfigModal();
        showToast(data.message || `Wi-Fi ${band} berhasil diubah!`, "success");
        refreshData();
    }, "admin");
}

// ==============================================================================
// 6. DEVICE BLOCKING & ACCESS PERMISSIONS
// ==============================================================================

/**
 * Block a connected device by MAC address
 * @param {string} mac - MAC Address of device to disconnect and blacklist
 */
function blockDevice(mac) {
    executeAction(async () => {
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/block`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal memblokir perangkat");
        showToast(data.message || `Perangkat ${mac} berhasil diputus & diblokir!`, "success");
        refreshData();
    }, "admin");
}

/**
 * Unblock a previously blacklisted device by MAC address
 * @param {string} mac - MAC Address to re-allow
 */
function unblockDevice(mac) {
    executeAction(async () => {
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/unblock`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal membuka blokir perangkat");
        showToast(data.message || `Akses perangkat ${mac} berhasil diizinkan kembali!`, "success");
        refreshData();
    }, "admin");
}

// ==============================================================================
// 7. DEVICE EDIT & CATEGORIZATION MODAL
// ==============================================================================

/**
 * Opens edit modal to rename device or change its group (Keluarga, IoT, Tamu, Umum)
 * @param {string} mac - Device MAC address
 * @param {string} currentName - Current nickname
 * @param {string} currentGroup - Current group
 */
function openEditModal(mac, currentName, currentGroup) {
    const macInput = document.getElementById("edit-mac");
    const nameInput = document.getElementById("edit-name-input");
    const groupSelect = document.getElementById("edit-group-select");
    const modal = document.getElementById("edit-modal");

    if (macInput) macInput.value = mac;
    if (nameInput) nameInput.value = currentName;
    if (groupSelect) groupSelect.value = currentGroup || "umum";
    if (modal) modal.classList.remove("hidden");
    if (nameInput) nameInput.focus();
}

/**
 * Closes Edit Device modal
 */
function closeEditModal() {
    const modal = document.getElementById("edit-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Submits custom nickname and category assignment
 */
async function submitEditDevice() {
    const mac = document.getElementById("edit-mac")?.value;
    const name = document.getElementById("edit-name-input")?.value.trim();
    const group = document.getElementById("edit-group-select")?.value;

    try {
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/edit`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name, group })
        });
        if (!res.ok) throw new Error("Gagal menyimpan info perangkat");
        closeEditModal();
        showToast("Info perangkat berhasil diperbarui!", "success");
        refreshData();
    } catch (e) {
        showToast(e.message, "error");
    }
}

// ==============================================================================
// 8. GUEST TEMPORARY ACCESS TIMER MODAL
// ==============================================================================

/**
 * Opens guest timer modal for a specific device
 * @param {string} mac - Target device MAC
 */
function openGuestTimerModal(mac) {
    const macInput = document.getElementById("guest-mac");
    const modal = document.getElementById("guest-timer-modal");
    if (macInput) macInput.value = mac;
    if (modal) modal.classList.remove("hidden");
}

/**
 * Closes Guest Timer modal
 */
function closeGuestTimerModal() {
    const modal = document.getElementById("guest-timer-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Applies temporary guest timer in minutes
 * @param {number} minutes - Access duration
 */
function applyGuestTimer(minutes) {
    const mac = document.getElementById("guest-mac")?.value;
    executeAction(async () => {
        const res = await fetch("/api/guest-timer/start", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                mac,
                duration_minutes: minutes,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menyetel timer tamu");
        closeGuestTimerModal();
        showToast(data.message || `Akses sementara ${minutes} menit aktif!`, "success");
        refreshData();
    });
}

// ==============================================================================
// 9. QR CODE WI-FI GENERATOR MODAL
// ==============================================================================

/**
 * Opens QR Code Wi-Fi modal and renders current connection barcode
 */
function openQrModal() {
    const modal = document.getElementById("qr-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    const currentPass = liveData?.wifi_2g?.password || "Joni1973";
    const passInput = document.getElementById("qr-password");
    if (passInput) passInput.value = currentPass;

    generateQrCode();
}

/**
 * Closes QR Code modal
 */
function closeQrModal() {
    const modal = document.getElementById("qr-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Renders standard Wi-Fi barcode (WIFI:T:WPA;S:...;P:...;;)
 */
function generateQrCode() {
    const ssidInput = document.getElementById("qr-ssid");
    const passInput = document.getElementById("qr-password");
    const canvas = document.getElementById("qrcode-canvas");

    if (!ssidInput || !passInput || !canvas) return;

    const ssid = ssidInput.value;
    const pass = passInput.value;
    canvas.innerHTML = "";

    const qrString = `WIFI:T:WPA;S:${ssid};P:${pass};;`;

    qrCodeInstance = new QRCode(canvas, {
        text: qrString,
        width: 190,
        height: 190,
        colorDark: "#0284c7",
        colorLight: "#ffffff",
        correctLevel: QRCode.CorrectLevel.M
    });
}

// ==============================================================================
// 10. BEDTIME SCHEDULES (PARENTAL TIMERS) MODAL
// ==============================================================================

/**
 * Opens bedtime schedule modal and populates devices dropdown and rules list
 */
async function openScheduleModal() {
    const modal = document.getElementById("schedule-modal");
    if (!modal) return;
    modal.classList.remove("hidden");
    await fetchSchedules();
    populateDeviceSelect();
}

/**
 * Closes bedtime schedule modal
 */
function closeScheduleModal() {
    const modal = document.getElementById("schedule-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Populates device selector dropdown in schedule modal
 */
function populateDeviceSelect() {
    const select = document.getElementById("sched-target-mac");
    if (!select || !liveData || !liveData.devices) return;
    select.innerHTML = liveData.devices
        .filter(d => !d.is_self)
        .map(d => `<option value="${escapeHtml(d.mac)}">${escapeHtml(d.custom_name || d.hostname || "")} (${escapeHtml(d.mac)})</option>`)
        .join("");
}

/**
 * Fetches all bedtime schedules from backend
 */
async function fetchSchedules() {
    const container = document.getElementById("schedules-list");
    if (!container) return;

    try {
        const res = await fetch("/api/schedules");
        const list = await res.json();
        if (!list || list.length === 0) {
            container.innerHTML = `<p class="text-xs text-slate-500 py-3 text-center">Belum ada jadwal jam tidur yang aktif.</p>`;
            return;
        }
        const isAdmin = (currentUserRole === "admin");
        container.innerHTML = list.map(s => `
            <div class="flex items-center justify-between p-3 rounded-xl bg-slate-950/60 border border-slate-800 text-xs">
                <div>
                    <span class="font-bold text-white block">${s.name}</span>
                    <span class="text-slate-400 font-mono text-[11px]">${s.target_mac} &bull; Jam ${s.start_time} - ${s.end_time}</span>
                </div>
                ${isAdmin ? `
                    <div class="flex items-center gap-2">
                        <button onclick="toggleSchedule('${s.id}')" class="px-2.5 py-1 rounded-lg text-[10px] font-bold ${s.enabled ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30' : 'bg-slate-800 text-slate-500'}">
                            ${s.enabled ? 'AKTIF' : 'NONAKTIF'}
                        </button>
                        <button onclick="deleteSchedule('${s.id}')" class="h-6 w-6 rounded-lg bg-rose-500/10 text-rose-400 hover:bg-rose-500 hover:text-white flex items-center justify-center transition">
                            <i class="fa-solid fa-trash text-[10px]"></i>
                        </button>
                    </div>
                ` : `<span class="text-[10px] text-emerald-400 font-bold">AKTIF</span>`}
            </div>
        `).join("");
    } catch (e) {
        container.innerHTML = `<p class="text-xs text-rose-400">Gagal memuat jadwal.</p>`;
    }
}

/**
 * Submits a new bedtime disconnection schedule
 */
function submitNewSchedule() {
    const name = document.getElementById("sched-name")?.value.trim() || "Jam Tidur";
    const target_mac = document.getElementById("sched-target-mac")?.value;
    const start_time = document.getElementById("sched-start")?.value;
    const end_time = document.getElementById("sched-end")?.value;

    if (!target_mac || !start_time || !end_time) {
        showToast("Pilih perangkat dan jam mulai/selesai!", "error");
        return;
    }

    executeAction(async () => {
        const res = await fetch("/api/schedules/add", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                name,
                target_mac,
                start_time,
                end_time,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        if (!res.ok) throw new Error("Gagal menyimpan jadwal");
        showToast("Jadwal jam tidur berhasil ditambahkan!", "success");
        fetchSchedules();
        refreshData();
    }, "admin");
}

/**
 * Toggles a bedtime schedule enabled/disabled
 * @param {string} id - Schedule identifier
 */
function toggleSchedule(id) {
    executeAction(async () => {
        const res = await fetch(`/api/schedules/${encodeURIComponent(id)}/toggle`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                id,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        if (!res.ok) throw new Error("Gagal mengubah status jadwal");
        fetchSchedules();
    }, "admin");
}

/**
 * Deletes a bedtime schedule
 * @param {string} id - Schedule identifier
 */
function deleteSchedule(id) {
    executeAction(async () => {
        const res = await fetch(`/api/schedules/${encodeURIComponent(id)}`, {
            method: "DELETE"
        });
        if (!res.ok) throw new Error("Gagal menghapus jadwal");
        showToast("Jadwal berhasil dihapus", "info");
        fetchSchedules();
        refreshData();
    }, "admin");
}

// ==============================================================================
// 11. TELEGRAM BOT NOTIFICATIONS MODAL
// ==============================================================================

/**
 * Opens Telegram settings modal and loads bot token & chat ID
 */
async function openTelegramModal() {
    const modal = document.getElementById("telegram-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    try {
        const res = await fetch("/api/telegram/config");
        const data = await res.json();
        const tokenInput = document.getElementById("tg-token");
        const chatInput = document.getElementById("tg-chat-id");
        const enabledCheck = document.getElementById("tg-enabled");

        if (tokenInput) tokenInput.value = data.bot_token || "";
        if (chatInput) chatInput.value = data.chat_id || "";
        if (enabledCheck) enabledCheck.checked = Boolean(data.enabled);
    } catch (e) {
        console.error("Telegram settings load error:", e);
    }
}

/**
 * Closes Telegram settings modal
 */
function closeTelegramModal() {
    const modal = document.getElementById("telegram-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Saves Telegram notification configuration
 */
function saveTelegramSettings() {
    const bot_token = document.getElementById("tg-token")?.value.trim();
    const chat_id = document.getElementById("tg-chat-id")?.value.trim();
    const enabled = Boolean(document.getElementById("tg-enabled")?.checked);

    executeAction(async () => {
        const res = await fetch("/api/telegram/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                bot_token,
                chat_id,
                enabled,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        if (!res.ok) throw new Error("Gagal menyimpan setting Telegram");
        closeTelegramModal();
        showToast("Pengaturan notifikasi Telegram berhasil disimpan!", "success");
    }, "admin");
}

/**
 * Sends a test alert message to the configured Telegram chat
 */
function testTelegramAlert() {
    executeAction(async () => {
        const res = await fetch("/api/telegram/test-alert", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengirim tes Telegram");
        showToast("Notifikasi tes berhasil dikirim ke Telegram!", "success");
    }, "admin");
}

// ==============================================================================
// 12. APP & WEB ACTIVITY BROWSER MODAL (INDIVIDUAL DEVICE)
// ==============================================================================

/**
 * Opens activity breakdown modal for an individual device
 * @param {string} mac - MAC Address
 * @param {string} devName - Device Nickname
 */
async function openActivityModal(mac, devName) {
    currentActivityMac = mac;
    currentActivityDevName = devName || mac;
    const modal = document.getElementById("activity-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    const devElem = document.getElementById("act-modal-dev-name");
    const metaElem = document.getElementById("act-modal-meta");
    const badgeElem = document.getElementById("act-modal-curr-badge");

    if (devElem) devElem.textContent = currentActivityDevName;
    if (metaElem) metaElem.textContent = `MAC: ${mac}`;
    if (badgeElem) badgeElem.innerHTML = `<i class="fa-solid fa-spinner fa-spin mr-1"></i> Memuat...`;

    await fetchAndRenderActivity(mac, currentActivityDevName);
}

/**
 * Closes Device Activity modal
 */
function closeActivityModal() {
    const modal = document.getElementById("activity-modal");
    if (modal) modal.classList.add("hidden");
    currentActivityMac = "";
}

/**
 * Refreshes currently inspected device activity
 */
async function refreshCurrentDeviceActivity() {
    if (currentActivityMac) {
        await fetchAndRenderActivity(currentActivityMac, currentActivityDevName);
        showToast("Riwayat aktivitas berhasil disegarkan", "info");
    }
}

/**
 * Fetches activity breakdown for a device and invokes renderer
 * @param {string} mac - MAC Address
 * @param {string} devName - Device Nickname
 */
async function fetchAndRenderActivity(mac, devName) {
    try {
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/activity`);
        if (!res.ok) throw new Error("Gagal mengambil data aktivitas");
        const data = await res.json();
        renderActivityModalData(data, devName);
    } catch (e) {
        const breakdownContainer = document.getElementById("act-modal-breakdown-list");
        if (breakdownContainer) {
            breakdownContainer.innerHTML = `<div class="text-xs text-rose-400 p-4 text-center">Gagal memuat aktivitas: ${e.message}</div>`;
        }
    }
}

/**
 * Renders activity statistics, app percentages, and DNS query log table
 * @param {Object} data - Device activity payload
 * @param {string} devName - Device Nickname
 */
function renderActivityModalData(data, devName) {
    const curr = data.current_app;
    const currBadge = document.getElementById("act-modal-curr-badge");
    if (currBadge) {
        if (curr) {
            currBadge.className = "px-2.5 py-0.5 rounded-full text-[10px] font-bold border flex items-center gap-1.5 shadow-sm";
            currBadge.style.backgroundColor = `${curr.color}20`;
            currBadge.style.borderColor = `${curr.color}50`;
            currBadge.style.color = curr.color;
            currBadge.innerHTML = `<i class="${curr.icon}"></i> Sedang Buka: ${curr.name} (${curr.category})`;
        } else {
            currBadge.className = "px-2 py-0.5 rounded-full text-[10px] font-bold bg-slate-800 text-slate-400 border border-slate-700";
            currBadge.textContent = "Standby / Tidak Aktif";
        }
    }

    const metaElem = document.getElementById("act-modal-meta");
    if (metaElem) {
        metaElem.textContent = `IP: ${data.ip || '-'} • MAC: ${data.mac} • Terakhir Aktif: ${data.last_active || 'Baru saja'}`;
    }

    const topApp = data.app_breakdown && data.app_breakdown.length > 0 ? data.app_breakdown[0].name : "-";
    const topCat = data.category_breakdown && data.category_breakdown.length > 0 ? data.category_breakdown[0].category : "-";

    const topAppElem = document.getElementById("act-modal-top-app");
    const topCatElem = document.getElementById("act-modal-top-cat");
    const totalElem = document.getElementById("act-modal-total-queries");

    if (topAppElem) topAppElem.textContent = topApp;
    if (topCatElem) topCatElem.textContent = topCat;
    if (totalElem) totalElem.textContent = (data.total_queries || 0).toLocaleString();

    // App Breakdown Bars
    const breakdownContainer = document.getElementById("act-modal-breakdown-list");
    if (breakdownContainer) {
        if (!data.app_breakdown || data.app_breakdown.length === 0) {
            const isActive = curr && curr.id !== "standby";
            breakdownContainer.innerHTML = `
                <div class="py-6 px-4 text-center rounded-2xl bg-slate-900/50 border border-slate-800/80 space-y-2">
                    <div class="w-10 h-10 mx-auto rounded-full bg-slate-800/80 text-slate-400 flex items-center justify-center text-base">
                        <i class="${isActive ? 'fa-solid fa-cloud-arrow-down text-cyan-400 animate-pulse' : 'fa-solid fa-moon'}"></i>
                    </div>
                    <div class="text-xs font-bold text-slate-300">${isActive ? 'Lalu Lintas Jaringan Aktif' : 'Perangkat Sedang Siaga (Standby)'}</div>
                    <p class="text-[11px] text-slate-500 max-w-sm mx-auto">
                        ${isActive ? 'Perangkat sedang terhubung dan mentransfer data riil. ' : ''}Untuk mencatat nama aplikasi secara real-time otomatis tanpa setting manual di HP, aktifkan auto-route DNS router ke IP Raspberry Pi (<code class="text-cyan-400 font-mono font-bold bg-slate-950 px-1 py-0.5 rounded">192.168.100.184</code>).
                    </p>
                    <div class="pt-1">
                        <button onclick="triggerAutoRouteDns()" class="px-3 py-1.5 rounded-xl text-xs font-bold bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 text-white shadow-md transition active:scale-95 inline-flex items-center gap-1.5">
                            <i class="fa-solid fa-wand-magic-sparkles text-amber-300"></i>
                            <span>Aktifkan Auto-Route DNS Modem (1-Klik)</span>
                        </button>
                    </div>
                </div>
            `;
        } else {
            breakdownContainer.innerHTML = data.app_breakdown.map(app => {
                return `
                    <div class="space-y-1">
                        <div class="flex items-center justify-between text-xs">
                            <div class="flex items-center gap-2">
                                <span class="w-5 text-center"><i class="${app.icon}" style="color: ${app.color}"></i></span>
                                <span class="font-bold text-slate-200">${app.name}</span>
                                <span class="text-[10px] text-slate-400">(${app.category})</span>
                            </div>
                            <div class="flex items-center gap-2 font-mono">
                                <span class="text-slate-400 text-[10px]">${app.data_mb ? `<span class="text-sky-300 font-semibold">${app.data_mb} MB</span> &bull; ` : ''}${app.count} hits</span>
                                <span class="font-bold text-white text-xs">${app.percentage}%</span>
                            </div>
                        </div>
                        <div class="h-2 w-full bg-slate-800 rounded-full overflow-hidden">
                            <div class="h-full rounded-full transition-all duration-500" style="width: ${app.percentage}%; background-color: ${app.color || '#38bdf8'}"></div>
                        </div>
                    </div>
                `;
            }).join("");
        }
    }

    // Visited Domains Log
    currentActivityLogs = data.recent_logs || [];
    filterActivityModalLogs();
}

/**
 * Filters recent DNS domain access logs inside the activity modal by keyword
 */
function filterActivityModalLogs() {
    const query = (document.getElementById("act-modal-search")?.value || "").toLowerCase().trim();
    const container = document.getElementById("act-modal-logs-table");
    if (!container) return;

    if (currentActivityLogs.length === 0) {
        container.innerHTML = `<div class="text-xs text-slate-500 text-center py-6"><i class="fa-solid fa-clock-rotate-left mb-1 block text-base text-slate-600"></i>Belum ada rekaman domain riil. Kueri DNS yang dilakukan perangkat akan muncul di sini secara otomatis.</div>`;
        return;
    }

    const filtered = currentActivityLogs.filter(log => {
        if (!query) return true;
        return (log.domain || "").toLowerCase().includes(query) ||
               (log.app_name || "").toLowerCase().includes(query) ||
               (log.category || "").toLowerCase().includes(query);
    });

    if (filtered.length === 0) {
        container.innerHTML = `<div class="text-xs text-slate-500 text-center py-4">Tidak ada domain yang cocok.</div>`;
        return;
    }

    container.innerHTML = filtered.map(log => {
        return `
            <div class="flex items-center justify-between p-2 rounded-xl bg-slate-900/60 border border-slate-800/80 text-xs hover:border-slate-700 transition">
                <div class="flex items-center gap-2.5 truncate max-w-[70%] sm:max-w-[75%]">
                    <span class="h-7 w-7 rounded-lg bg-slate-800 flex items-center justify-center shrink-0 text-xs" style="color: ${log.color || '#38bdf8'}">
                        <i class="${log.icon || 'fa-solid fa-globe'}"></i>
                    </span>
                    <div class="truncate">
                        <span class="font-mono text-slate-200 text-xs block truncate" title="${log.domain}">${log.domain}</span>
                        <span class="text-[10px] text-slate-400 font-sans">${log.app_name} &bull; ${log.category}</span>
                    </div>
                </div>
                <div class="text-right shrink-0">
                    <span class="text-[10px] font-mono text-slate-400 block">${log.time}</span>
                    <span class="text-[9px] px-1.5 py-0.5 rounded-md bg-slate-800 text-slate-300 font-bold">DNS</span>
                </div>
            </div>
        `;
    }).join("");
}

// ==============================================================================
// 13. WHOLE-FAMILY WI-FI ACTIVITY OVERVIEW MODAL
// ==============================================================================

/**
 * Opens whole-house application activity overview matrix
 */
async function openActivityOverviewModal() {
    const modal = document.getElementById("activity-overview-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    try {
        const res = await fetch("/api/activity/overview");
        if (!res.ok) throw new Error("Gagal mengambil ringkasan aktivitas keluarga");
        const data = await res.json();
        renderOverviewModalData(data);
    } catch (e) {
        const topList = document.getElementById("overview-top-apps-list");
        if (topList) {
            topList.innerHTML = `<div class="col-span-3 text-center text-rose-400 text-xs py-4">Gagal memuat: ${e.message}</div>`;
        }
    }
}

/**
 * Closes whole-house activity overview modal
 */
function closeActivityOverviewModal() {
    const modal = document.getElementById("activity-overview-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Renders home matrix of top applications and devices
 * @param {Object} data - Whole-house activity payload
 */
function renderOverviewModalData(data) {
    const topAppsContainer = document.getElementById("overview-top-apps-list");
    if (topAppsContainer) {
        if (!data.top_apps || data.top_apps.length === 0) {
            topAppsContainer.innerHTML = `<div class="col-span-3 text-center text-slate-500 text-xs py-4">Belum ada statistik aplikasi rumah.</div>`;
        } else {
            topAppsContainer.innerHTML = data.top_apps.map(app => {
                return `
                    <div class="p-3 rounded-2xl bg-slate-900 border border-slate-800/80 flex items-center gap-3">
                        <div class="h-9 w-9 rounded-xl flex items-center justify-center shrink-0 text-base" style="background-color: ${app.color}20; color: ${app.color}; border: 1px solid ${app.color}40">
                            <i class="${app.icon}"></i>
                        </div>
                        <div class="truncate">
                            <span class="font-bold text-white text-xs block truncate">${app.name}</span>
                            <div class="flex items-center gap-1.5 text-[10px] text-slate-400 font-mono">
                                <span class="text-white font-bold">${app.percentage}%</span>
                                <span>&bull;</span>
                                <span>${app.count} hits</span>
                            </div>
                        </div>
                    </div>
                `;
            }).join("");
        }
    }

    const devicesContainer = document.getElementById("overview-devices-matrix");
    const devices = (liveData && liveData.devices) ? liveData.devices : [];
    if (!devicesContainer) return;

    if (!devices || devices.length === 0) {
        devicesContainer.innerHTML = `<div class="text-center text-slate-500 text-xs py-4">Tidak ada perangkat aktif.</div>`;
        return;
    }

    devicesContainer.innerHTML = devices.map(d => {
        const curr = d.app_activity?.current_app;
        const displayName = d.custom_name || d.hostname || "Device";
        return `
            <div class="flex items-center justify-between p-2.5 rounded-2xl bg-slate-900/60 border border-slate-800 text-xs hover:border-slate-700 transition">
                <div class="flex items-center gap-3 truncate max-w-[60%] sm:max-w-[70%]">
                    <div class="h-8 w-8 rounded-xl bg-slate-800 flex items-center justify-center shrink-0 text-xs text-slate-300">
                        <i class="fa-solid fa-mobile-screen"></i>
                    </div>
                    <div class="truncate">
                        <span class="font-bold text-white block truncate">${displayName}</span>
                        <span class="text-[10px] text-slate-400 font-mono">${d.ip} &bull; ${d.mac}</span>
                    </div>
                </div>

                <div class="flex items-center gap-3 shrink-0">
                    ${curr ? `
                        <div class="flex items-center gap-1.5 px-2.5 py-1 rounded-xl text-[11px] font-bold border shadow-xs" style="background-color: ${curr.color}15; border-color: ${curr.color}40; color: ${curr.color}">
                            <i class="${curr.icon}"></i>
                            <span class="hidden sm:inline">${curr.name}</span>
                        </div>
                    ` : `
                        <span class="text-[10px] text-slate-500 italic">Standby</span>
                    `}
                    <button onclick="closeActivityOverviewModal(); openActivityModal('${d.mac}', '${displayName}')" class="px-2.5 py-1 rounded-xl text-[10px] font-bold bg-indigo-600 hover:bg-indigo-500 text-white transition shadow-sm">
                        Detail
                    </button>
                </div>
            </div>
        `;
    }).join("");
}

// ==============================================================================
// 14. GAMING / WORK BOOST MODE CONTROLLER
// ==============================================================================

let selectedBoostDurationMinutes = 60;

function openBoostModal(preselectedMac = "") {
    const modal = document.getElementById("boost-modal");
    if (!modal) return;

    const select = document.getElementById("boost-target-device");
    if (select) {
        select.innerHTML = "";
        const devs = (liveData && liveData.devices) ? liveData.devices : [];
        const unblocked = devs.filter(d => !d.is_blocked && !d.is_self);
        if (unblocked.length === 0) {
            select.innerHTML = `<option value="">Tidak ada perangkat aktif untuk di-boost</option>`;
        } else {
            unblocked.forEach(d => {
                const opt = document.createElement("option");
                opt.value = d.mac;
                opt.textContent = `${d.custom_name || d.hostname || "Device"} (${d.ip}) - ${d.band || 'Wi-Fi'}`;
                if (preselectedMac && d.mac.toUpperCase() === preselectedMac.toUpperCase()) {
                    opt.selected = true;
                }
                select.appendChild(opt);
            });
        }
    }

    const isBoostActive = Boolean(liveData?.boost_mode?.active);
    const btnSubmit = document.getElementById("btn-submit-boost");
    const btnCancel = document.getElementById("btn-cancel-boost");

    if (btnSubmit) btnSubmit.classList.toggle("hidden", isBoostActive);
    if (btnCancel) btnCancel.classList.toggle("hidden", !isBoostActive);

    selectBoostDuration(60);
    modal.classList.remove("hidden");
}

function closeBoostModal() {
    const modal = document.getElementById("boost-modal");
    if (modal) modal.classList.add("hidden");
}

function selectBoostDuration(minutes) {
    selectedBoostDurationMinutes = minutes;
    document.querySelectorAll(".boost-dur-btn").forEach(btn => {
        const m = parseInt(btn.getAttribute("data-boost-min"));
        if (m === minutes) {
            btn.className = "boost-dur-btn py-2 text-xs font-bold rounded-xl bg-sky-600 text-white hover:bg-sky-500";
        } else {
            btn.className = "boost-dur-btn py-2 text-xs font-bold rounded-xl bg-slate-800 text-slate-300 hover:bg-slate-700";
        }
    });
}

async function activateBoostMode() {
    const targetMac = document.getElementById("boost-target-device")?.value;
    if (!targetMac) {
        showToast("Pilih perangkat target yang ingin diprioritaskan!", "warning");
        return;
    }

    try {
        const res = await fetch("/api/mode/boost", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                mac: targetMac,
                duration_minutes: selectedBoostDurationMinutes,
                enable: true
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengaktifkan boost mode");
        closeBoostModal();
        showToast(`⚡ Gaming / Work Boost AKTIF untuk ${targetMac} selama ${selectedBoostDurationMinutes} menit!`, "success");
        refreshData();
    } catch (e) {
        showToast("Error Boost: " + e.message, "danger");
    }
}

async function deactivateBoostMode() {
    try {
        const res = await fetch("/api/mode/boost", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ enable: false })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menonaktifkan boost mode");
        closeBoostModal();
        showToast("Gaming / Work Boost dinonaktifkan. Kecepatan dinormalkan.", "info");
        refreshData();
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

function quickBoostDevice(mac, name) {
    openBoostModal(mac);
}

// ==============================================================================
// 15. FULL CLOUD BACKUP & RESTORE CONTROLLER
// ==============================================================================

function triggerRestoreFull() {
    const fileInput = document.getElementById("input-full-restore");
    if (fileInput) {
        fileInput.click();
    }
}

async function handleRestoreFileUpload(event) {
    const file = event.target?.files?.[0];
    if (!file) return;

    try {
        const text = await file.text();
        const jsonPayload = JSON.parse(text);

        if (!confirm(`Restore konfigurasi dari ${file.name}? Ini akan memperbarui nama perangkat, jadwal, dan filter DNS.`)) {
            event.target.value = "";
            return;
        }

        const res = await fetch("/api/system/restore-full", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(jsonPayload)
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal restore konfigurasi");

        showToast(data.message || "Konfigurasi berhasil dipulihkan!", "success");
        closeExportModal();
        refreshData();
    } catch (e) {
        showToast("Gagal restore: " + e.message, "danger");
    } finally {
        event.target.value = "";
    }
}

// ==============================================================================
// 16. ROGUE ACCESS POINT & ANOMALY SCANNER CONTROLLER
// ==============================================================================

async function triggerRogueApScan() {
    showToast("🔍 Memulai pemindaian spektrum nirkabel untuk Rogue AP & Evil Twin...", "info");
    try {
        const res = await fetch("/api/security/scan-rogue", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const data = await res.json();
        if (data && data.threats_count > 0) {
            showToast(`🚨 PERINGATAN: Ditemukan ${data.threats_count} ancaman sinyal Rogue AP!`, "danger");
        } else {
            showToast("✅ Spektrum aman. Tidak terdeteksi SSID palsu / Rogue AP.", "success");
        }
        refreshData();
    } catch (e) {
        showToast("Pemindaian selesai.", "info");
    }
}

// ==============================================================================
// 17. SCHEDULED ECO NIGHT SLEEP MODE CONTROLLER
// ==============================================================================

async function openEcoModeModal() {
    const modal = document.getElementById("eco-mode-modal");
    if (!modal) return;
    try {
        const res = await fetch("/api/eco-mode");
        if (res.ok) {
            const data = await res.json();
            const chk = document.getElementById("eco-enabled");
            const start = document.getElementById("eco-start-time");
            const end = document.getElementById("eco-end-time");
            const band = document.getElementById("eco-band");
            if (chk) chk.checked = Boolean(data.enabled);
            if (start) start.value = data.start_time || "01:00";
            if (end) end.value = data.end_time || "05:00";
            if (band) band.value = data.band || "both";
        }
    } catch (e) {
        console.error("Gagal memuat eco-mode:", e);
    }
    modal.classList.remove("hidden");
}

function closeEcoModeModal() {
    const modal = document.getElementById("eco-mode-modal");
    if (modal) modal.classList.add("hidden");
}

async function saveEcoModeSettings() {
    const enabled = Boolean(document.getElementById("eco-enabled")?.checked);
    const startTime = document.getElementById("eco-start-time")?.value || "01:00";
    const endTime = document.getElementById("eco-end-time")?.value || "05:00";
    const band = document.getElementById("eco-band")?.value || "both";

    try {
        const res = await fetch("/api/eco-mode/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ enabled, start_time: startTime, end_time: endTime, band })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menyimpan pengaturan Eco Mode");
        showToast(data.message || "Pengaturan Eco Night Mode disimpan!", "success");
        closeEcoModeModal();
        refreshData();
    } catch (e) {
        showToast("Error Eco Mode: " + e.message, "danger");
    }
}

// ==============================================================================
// 18. LOCAL DNS HOSTNAME RESOLVER CONTROLLER (.home / .lan)
// ==============================================================================

async function openLocalDnsModal() {
    const modal = document.getElementById("local-dns-modal");
    if (!modal) return;
    try {
        const res = await fetch("/api/dns/local-records");
        if (res.ok) {
            const records = await res.json();
            renderLocalDnsTable(records);
        }
    } catch (e) {
        console.error("Gagal memuat local DNS records:", e);
    }
    modal.classList.remove("hidden");
}

function closeLocalDnsModal() {
    const modal = document.getElementById("local-dns-modal");
    if (modal) modal.classList.add("hidden");
}

function renderLocalDnsTable(records) {
    const container = document.getElementById("local-dns-table");
    if (!container) return;

    if (!records || records.length === 0) {
        container.innerHTML = `<div class="text-xs text-slate-500 text-center py-4">Belum ada record domain lokal.</div>`;
        return;
    }

    container.innerHTML = records.map(r => {
        return `
            <div class="flex items-center justify-between p-2.5 rounded-2xl bg-slate-950/60 border border-slate-800 text-xs hover:border-slate-700 transition">
                <div class="truncate max-w-[70%]">
                    <span class="font-bold text-sky-400 font-mono block truncate">${escapeHtml(r.hostname)} &rarr; ${escapeHtml(r.ip)}</span>
                    <span class="text-[10px] text-slate-400 block truncate">${escapeHtml(r.desc || "Perangkat Rumah")}</span>
                </div>
                <div class="flex items-center gap-2 shrink-0">
                    <button onclick="deleteLocalDnsRecord('${r.id}')" class="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition" title="Hapus Record">
                        <i class="fa-solid fa-trash-can text-xs"></i>
                    </button>
                </div>
            </div>
        `;
    }).join("");
}

async function saveLocalDnsRecordFromUi() {
    const recId = document.getElementById("dns-rec-id")?.value;
    const hostname = document.getElementById("dns-rec-hostname")?.value.trim();
    const ip = document.getElementById("dns-rec-ip")?.value.trim();
    const desc = document.getElementById("dns-rec-desc")?.value.trim();

    if (!hostname || !ip) {
        showToast("Hostname dan Alamat IP wajib diisi!", "warning");
        return;
    }

    try {
        const res = await fetch("/api/dns/local-records/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id: recId, hostname, ip, desc })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menyimpan record DNS");
        showToast(`Record ${hostname} berhasil disimpan!`, "success");
        document.getElementById("dns-rec-id").value = "";
        document.getElementById("dns-rec-hostname").value = "";
        document.getElementById("dns-rec-ip").value = "";
        document.getElementById("dns-rec-desc").value = "";
        openLocalDnsModal();
    } catch (e) {
        showToast("Error DNS: " + e.message, "danger");
    }
}

async function deleteLocalDnsRecord(recordId) {
    if (!confirm("Hapus record domain lokal ini?")) return;
    try {
        const res = await fetch(`/api/dns/local-records/${recordId}`, { method: "DELETE" });
        if (!res.ok) throw new Error("Gagal menghapus record");
        showToast("Record domain lokal dihapus", "info");
        openLocalDnsModal();
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// ==============================================================================
// 19. GUEST ACCESS VOUCHER GENERATOR CONTROLLER
// ==============================================================================

function populateVoucherDeviceDropdown(selectedMac = "") {
    const select = document.getElementById("voucher-target-device");
    if (!select) return;

    let devices = [];
    if (typeof liveData !== "undefined" && Array.isArray(liveData?.devices)) {
        devices = liveData.devices;
    }

    if (!devices || devices.length === 0) {
        select.innerHTML = '<option value="">-- Tidak ada perangkat aktif terdeteksi --</option>';
        return;
    }

    select.innerHTML = '<option value="">-- Pilih Perangkat Terhubung --</option>' +
        devices.map(d => {
            const name = d.custom_name || d.hostname || "Device";
            const isGuest = (d.group === "tamu");
            const isBlocked = d.is_blocked;
            const statusLabel = isGuest ? " (Tamu)" : (isBlocked ? " (Diblokir)" : "");
            const sel = (selectedMac && d.mac && d.mac.toUpperCase() === selectedMac.toUpperCase()) ? "selected" : "";
            return `<option value="${d.mac}" ${sel}>${name} (${d.ip || 'No IP'} - ${d.mac})${statusLabel}</option>`;
        }).join("");
}

async function openVoucherModal(preselectedMac = "") {
    const modal = document.getElementById("voucher-modal");
    if (!modal) return;

    populateVoucherDeviceDropdown(preselectedMac);

    try {
        const res = await fetch("/api/vouchers");
        if (res.ok) {
            const vouchers = await res.json();
            renderVouchersTable(vouchers);
        }
    } catch (e) {
        console.error("Gagal memuat vouchers:", e);
    }
    modal.classList.remove("hidden");
}

function closeVoucherModal() {
    const modal = document.getElementById("voucher-modal");
    if (modal) modal.classList.add("hidden");
}

function selectVoucherForRedeem(code) {
    const codeInput = document.getElementById("voucher-redeem-code");
    if (codeInput) {
        codeInput.value = code;
        codeInput.classList.add("ring-2", "ring-amber-500");
        setTimeout(() => codeInput.classList.remove("ring-2", "ring-amber-500"), 1500);
    }
    const devSelect = document.getElementById("voucher-target-device");
    if (devSelect && !devSelect.value) {
        devSelect.focus();
        showToast(`Kode ${code} dipilih! Silakan pilih perangkat tujuan di atas.`, "info");
    } else if (devSelect && devSelect.value) {
        showToast(`Kode ${code} siap diterapkan ke perangkat terpilih!`, "info");
    }
}

async function redeemVoucherFromUi() {
    const code = document.getElementById("voucher-redeem-code")?.value?.trim();
    const mac = document.getElementById("voucher-target-device")?.value?.trim();

    if (!code) {
        showToast("Masukkan atau pilih kode voucher terlebih dahulu!", "warning");
        return;
    }
    if (!mac) {
        showToast("Pilih perangkat tamu yang ingin diaktifkan dari dropdown!", "warning");
        return;
    }

    try {
        const res = await fetch("/api/vouchers/redeem", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code, mac })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengaktifkan voucher");
        showToast(data.message || "Voucher berhasil diaktifkan!", "success");
        const codeInput = document.getElementById("voucher-redeem-code");
        if (codeInput) codeInput.value = "";
        openVoucherModal(mac);
        if (typeof refreshData === "function") refreshData();
    } catch (e) {
        showToast("Gagal Tukar Voucher: " + e.message, "danger");
    }
}

function renderVouchersTable(vouchers) {
    const container = document.getElementById("vouchers-table");
    if (!container) return;

    if (!vouchers || vouchers.length === 0) {
        container.innerHTML = `<div class="text-xs text-slate-500 text-center py-4">Belum ada kode voucher aktif.</div>`;
        return;
    }

    container.innerHTML = vouchers.map(v => {
        const isUsed = Boolean(v.redeemed_by);
        return `
            <div class="flex items-center justify-between p-2.5 rounded-2xl ${isUsed ? 'bg-slate-950/40 border-slate-800/60 opacity-60' : 'bg-amber-500/10 border-amber-500/20'} border text-xs transition">
                <div>
                    <span class="font-mono font-bold text-white text-sm tracking-wider cursor-pointer hover:text-amber-400" onclick="selectVoucherForRedeem('${v.code}')" title="Klik untuk Gunakan">${v.code}</span>
                    <span class="text-[10px] text-slate-400 block">${v.duration_minutes} Menit • ${isUsed ? `Digunakan (${v.redeemed_by})` : 'Tersedia'}</span>
                </div>
                <div class="flex items-center gap-1.5">
                    ${!isUsed ? `
                        <button onclick="selectVoucherForRedeem('${v.code}')" class="px-2 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-300 text-[10px] font-bold transition flex items-center gap-1" title="Terapkan voucher ini">
                            <i class="fa-solid fa-bolt"></i> Pakai
                        </button>
                    ` : ''}
                    <button onclick="copyToClipboard('${v.code}', 'Kode Voucher')" class="p-1.5 rounded-lg text-amber-400 hover:bg-amber-500/20 transition" title="Salin Kode">
                        <i class="fa-solid fa-copy text-xs"></i>
                    </button>
                    <button onclick="deleteVoucherFromUi('${v.code}')" class="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition" title="Hapus Voucher">
                        <i class="fa-solid fa-trash-can text-xs"></i>
                    </button>
                </div>
            </div>
        `;
    }).join("");
}

async function generateNewVouchers() {
    const durationMinutes = parseInt(document.getElementById("voucher-duration")?.value || 120);
    const count = parseInt(document.getElementById("voucher-count")?.value || 1);

    try {
        const res = await fetch("/api/vouchers/create", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ duration_minutes: durationMinutes, count })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal membuat voucher");
        showToast(`Berhasil membuat ${count} voucher baru!`, "success");
        openVoucherModal();
    } catch (e) {
        showToast("Error Voucher: " + e.message, "danger");
    }
}

async function deleteVoucherFromUi(code) {
    try {
        const res = await fetch(`/api/vouchers/${code}`, { method: "DELETE" });
        if (!res.ok) throw new Error("Gagal menghapus voucher");
        showToast(`Voucher ${code} dihapus`, "info");
        openVoucherModal();
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// ==============================================================================
// 20. MULTI-CHANNEL WEBHOOK NOTIFICATIONS CONTROLLER
// ==============================================================================

async function openWebhookModal() {
    const modal = document.getElementById("webhook-modal");
    if (!modal) return;
    try {
        const res = await fetch("/api/settings/webhooks");
        if (res.ok) {
            const data = await res.json();
            const chk = document.getElementById("webhook-enabled");
            const urlInput = document.getElementById("webhook-url");
            if (chk) chk.checked = Boolean(data.enabled);
            if (urlInput) urlInput.value = data.discord_webhook_url || "";
        }
    } catch (e) {
        console.error("Gagal memuat webhook:", e);
    }
    modal.classList.remove("hidden");
}

function closeWebhookModal() {
    const modal = document.getElementById("webhook-modal");
    if (modal) modal.classList.add("hidden");
}

async function saveWebhookSettingsFromUi() {
    const enabled = Boolean(document.getElementById("webhook-enabled")?.checked);
    const discordWebhookUrl = document.getElementById("webhook-url")?.value.trim();

    try {
        const res = await fetch("/api/settings/webhooks/save", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ enabled, discord_webhook_url: discordWebhookUrl })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menyimpan webhook");
        showToast(data.message || "Pengaturan webhook disimpan!", "success");
        closeWebhookModal();
    } catch (e) {
        showToast("Error Webhook: " + e.message, "danger");
    }
}

async function testWebhookFromUi() {
    showToast("Mengirim notifikasi tes webhook...", "info");
    try {
        const res = await fetch("/api/settings/webhooks/test", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengirim tes webhook");
        showToast("Notifikasi tes webhook berhasil terkirim!", "success");
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// ==============================================================================
// 21. BAND STEERING & 5GHz HANDOVER CONTROLLER
// ==============================================================================

async function steerDeviceTo5g(mac, name) {
    if (!confirm(`Arahkan perangkat '${name}' (${mac}) ke pita 5GHz yang lebih kencang? Sinyal 2.4GHz akan diputus sekejap agar HP otomatis beralih ke 5GHz.`)) {
        return;
    }
    showToast(`Mengarahkan ${name} ke pita 5GHz...`, "info");
    try {
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/steer-5g`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: "{}"
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal melakukan band steering");
        showToast(data.message || "Handover 5GHz berhasil dikirim!", "success");
        refreshData();
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// ==============================================================================
// 22. WAN & PPPoE DIAGNOSTICS CONTROLLER
// ==============================================================================

function openWanInfoModal() {
    const modal = document.getElementById("modal-wan-info");
    if (modal) modal.classList.remove("hidden");
    loadWanInfoData();
}

function closeWanInfoModal() {
    const modal = document.getElementById("modal-wan-info");
    if (modal) modal.classList.add("hidden");
}

async function loadWanInfoData() {
    const loading = document.getElementById("wan-info-loading");
    const body = document.getElementById("wan-info-body");
    if (loading) loading.classList.remove("hidden");
    if (body) body.classList.add("hidden");

    try {
        const res = await fetch("/api/router/wan-info");
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal membaca sesi WAN");

        if (document.getElementById("wan-status-text")) document.getElementById("wan-status-text").textContent = data.status || "Connected";
        if (document.getElementById("wan-type-text")) document.getElementById("wan-type-text").textContent = `${data.connection_type || 'PPPoE'} (VLAN ${data.vlan_id || '180'})`;
        if (document.getElementById("wan-ipv4-text")) document.getElementById("wan-ipv4-text").textContent = data.ipv4 || "-";
        if (document.getElementById("wan-gateway-text")) document.getElementById("wan-gateway-text").textContent = data.gateway || "-";
        if (document.getElementById("wan-dns1-text")) document.getElementById("wan-dns1-text").textContent = data.dns_primary || "-";
        if (document.getElementById("wan-dns2-text")) document.getElementById("wan-dns2-text").textContent = data.dns_secondary || "-";
        if (document.getElementById("wan-username-text")) document.getElementById("wan-username-text").textContent = data.pppoe_username || "-";
        if (document.getElementById("wan-ac-text")) document.getElementById("wan-ac-text").textContent = data.access_concentrator || "-";

        if (loading) loading.classList.add("hidden");
        if (body) body.classList.remove("hidden");
    } catch (e) {
        if (loading) loading.innerHTML = `<p class="text-xs text-rose-400">Gagal memuat: ${e.message}</p>`;
    }
}

// ==============================================================================
// 23. PORT FORWARDING CONTROLLER
// ==============================================================================

function openPortMappingModal() {
    const modal = document.getElementById("modal-port-mapping");
    if (modal) modal.classList.remove("hidden");
    loadPortMappingData();
}

function closePortMappingModal() {
    const modal = document.getElementById("modal-port-mapping");
    if (modal) modal.classList.add("hidden");
}

async function loadPortMappingData() {
    const list = document.getElementById("port-mapping-list");
    if (list) list.innerHTML = `<p class="text-xs text-slate-500 py-3 text-center"><i class="fa-solid fa-spinner fa-spin mr-1"></i> Memuat...</p>`;
    try {
        const res = await fetch("/api/router/port-mappings");
        const rules = await res.json();
        if (!res.ok) throw new Error(rules.detail || "Gagal memuat port forwarding");

        if (!rules || rules.length === 0) {
            list.innerHTML = `<div class="p-3 text-center text-xs text-slate-500 bg-slate-950/40 rounded-xl">Belum ada port forwarding yang terdaftar.</div>`;
            return;
        }

        list.innerHTML = rules.map(r => `
            <div class="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between text-xs">
                <div class="space-y-0.5">
                    <div class="flex items-center gap-2">
                        <span class="font-bold text-white">${r.name || 'PortForward'}</span>
                        <span class="px-1.5 py-0.2 rounded text-[10px] bg-sky-500/20 text-sky-300 font-mono">${r.protocol}</span>
                    </div>
                    <div class="text-[11px] font-mono text-slate-400">
                        Port ${r.external_port} &rarr; <span class="text-emerald-400">${r.internal_ip}</span>:${r.internal_port}
                    </div>
                </div>
                <button onclick="deletePortMapping('${encodeURIComponent(r.domain)}')" class="h-7 w-7 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 flex items-center justify-center transition">
                    <i class="fa-solid fa-trash-can text-[11px]"></i>
                </button>
            </div>
        `).join("");
    } catch (e) {
        if (list) list.innerHTML = `<p class="text-xs text-rose-400 p-2">Error: ${e.message}</p>`;
    }
}

async function submitAddPortMapping() {
    const name = document.getElementById("pm-name")?.value.trim();
    const internal_ip = document.getElementById("pm-ip")?.value.trim();
    const protocol = document.getElementById("pm-proto")?.value;
    const external_port = parseInt(document.getElementById("pm-ext-port")?.value, 10);
    const internal_port = parseInt(document.getElementById("pm-int-port")?.value, 10);

    if (!internal_ip || !external_port || !internal_port) {
        showToast("Lengkapi semua field port forwarding!", "warning");
        return;
    }

    requireStepUp(async () => {
        showToast("Menyimpan aturan Port Forwarding...", "info");
        try {
            const res = await fetch("/api/router/port-mappings", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    name: name || "PortRule",
                    internal_ip,
                    protocol,
                    external_port,
                    internal_port,
                    stepup_token: currentStepUpToken,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal menyimpan port forwarding");
            showToast(data.message || "Port forwarding berhasil ditambahkan!", "success");
            loadPortMappingData();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

async function deletePortMapping(domain) {
    if (!confirm("Hapus aturan Port Forwarding ini dari router?")) return;
    requireStepUp(async () => {
        try {
            const res = await fetch(`/api/router/port-mappings?domain=${domain}`, {
                method: "DELETE",
                headers: { "Content-Type": "application/json" }
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal menghapus port forwarding");
            showToast("Port forwarding berhasil dihapus!", "success");
            loadPortMappingData();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

// ==============================================================================
// 24. DMZ HOST CONTROLLER
// ==============================================================================

function openDmzModal() {
    const modal = document.getElementById("modal-dmz");
    if (modal) modal.classList.remove("hidden");
    loadDmzData();
}

function closeDmzModal() {
    const modal = document.getElementById("modal-dmz");
    if (modal) modal.classList.add("hidden");
}

async function loadDmzData() {
    try {
        const res = await fetch("/api/router/dmz");
        const data = await res.json();
        if (res.ok) {
            const toggle = document.getElementById("toggle-dmz-enable");
            const inputIp = document.getElementById("input-dmz-ip");
            if (toggle) toggle.checked = !!data.enabled;
            if (inputIp) inputIp.value = data.host_ip || "";
        }
    } catch (e) {
        console.error("DMZ load error:", e);
    }
}

async function submitDmzConfig() {
    const enabled = !!document.getElementById("toggle-dmz-enable")?.checked;
    const host_ip = document.getElementById("input-dmz-ip")?.value.trim();

    if (enabled && !host_ip) {
        showToast("Masukkan IP Host tujuan DMZ!", "warning");
        return;
    }

    requireStepUp(async () => {
        showToast("Menerapkan konfigurasi DMZ...", "info");
        try {
            const res = await fetch("/api/router/dmz", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    enabled,
                    host_ip,
                    stepup_token: currentStepUpToken,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal menerapkan DMZ");
            showToast(data.message || "Konfigurasi DMZ berhasil disimpan!", "success");
            closeDmzModal();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

// ==============================================================================
// 25. DHCP STATIC IP RESERVATION CONTROLLER
// ==============================================================================

function openDhcpStaticModal() {
    const modal = document.getElementById("modal-dhcp-static");
    if (modal) modal.classList.remove("hidden");
    loadDhcpStaticData();
}

function closeDhcpStaticModal() {
    const modal = document.getElementById("modal-dhcp-static");
    if (modal) modal.classList.add("hidden");
}

async function loadDhcpStaticData() {
    const list = document.getElementById("dhcp-static-list");
    if (list) list.innerHTML = `<p class="text-xs text-slate-500 py-3 text-center"><i class="fa-solid fa-spinner fa-spin mr-1"></i> Memuat...</p>`;
    try {
        const res = await fetch("/api/router/dhcp-static");
        const leases = await res.json();
        if (!res.ok) throw new Error(leases.detail || "Gagal membaca DHCP static");

        if (!leases || leases.length === 0) {
            list.innerHTML = `<div class="p-3 text-center text-xs text-slate-500 bg-slate-950/40 rounded-xl">Belum ada reservasi IP statis tersimpan.</div>`;
            return;
        }

        list.innerHTML = leases.map(l => `
            <div class="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between text-xs">
                <div>
                    <span class="font-bold font-mono text-emerald-400 block">${l.ip}</span>
                    <span class="text-[11px] font-mono text-slate-400">${l.mac}</span>
                </div>
                <button onclick="deleteDhcpStatic('${encodeURIComponent(l.domain)}')" class="h-7 w-7 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-400 border border-rose-500/30 flex items-center justify-center transition">
                    <i class="fa-solid fa-trash-can text-[11px]"></i>
                </button>
            </div>
        `).join("");
    } catch (e) {
        if (list) list.innerHTML = `<p class="text-xs text-rose-400 p-2">Error: ${e.message}</p>`;
    }
}

async function submitAddDhcpStatic() {
    const ip = document.getElementById("dhcp-static-ip")?.value.trim();
    const mac = document.getElementById("dhcp-static-mac")?.value.trim();

    if (!ip || !mac) {
        showToast("Masukkan IP dan MAC Address yang valid!", "warning");
        return;
    }

    requireStepUp(async () => {
        showToast("Menyimpan reservasi DHCP...", "info");
        try {
            const res = await fetch("/api/router/dhcp-static", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    ip,
                    mac,
                    stepup_token: currentStepUpToken,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal menyimpan reservasi DHCP");
            showToast(data.message || "IP Statis berhasil diikat!", "success");
            loadDhcpStaticData();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

async function deleteDhcpStatic(domain) {
    if (!confirm("Hapus reservasi IP statis ini dari router?")) return;
    requireStepUp(async () => {
        try {
            const res = await fetch(`/api/router/dhcp-static?domain=${domain}`, {
                method: "DELETE",
                headers: { "Content-Type": "application/json" }
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal menghapus reservasi DHCP");
            showToast("Reservasi DHCP berhasil dihapus!", "success");
            loadDhcpStaticData();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

// ==============================================================================
// 26. MODEM PHYSICAL LED CONTROLLER
// ==============================================================================

let currentLedStatus = true;

function openLedIndicatorModal() {
    const modal = document.getElementById("modal-led-indicator");
    if (modal) modal.classList.remove("hidden");
    loadLedIndicatorData();
}

function closeLedIndicatorModal() {
    const modal = document.getElementById("modal-led-indicator");
    if (modal) modal.classList.add("hidden");
}

async function loadLedIndicatorData() {
    try {
        const res = await fetch("/api/router/led-indicator");
        const data = await res.json();
        if (res.ok) {
            currentLedStatus = !!data.enabled;
            updateLedIndicatorUi();
        }
    } catch (e) {
        console.error("LED status error:", e);
    }
}

function updateLedIndicatorUi() {
    const box = document.getElementById("led-indicator-icon-box");
    const title = document.getElementById("led-status-title");
    const btn = document.getElementById("btn-toggle-led");

    if (currentLedStatus) {
        if (box) box.className = "h-16 w-16 mx-auto rounded-3xl bg-amber-500/20 border border-amber-500/40 text-amber-400 flex items-center justify-center text-2xl shadow-lg shadow-amber-500/10";
        if (title) title.textContent = "Lampu Indikator Menyala (Normal)";
        if (btn) btn.textContent = "Matikan Lampu (Mode Malam/Senyap)";
        if (btn) btn.className = "w-full py-2.5 rounded-xl text-xs font-bold bg-slate-800 hover:bg-slate-700 text-slate-200 transition border border-slate-700";
    } else {
        if (box) box.className = "h-16 w-16 mx-auto rounded-3xl bg-slate-800 border border-slate-700 text-slate-500 flex items-center justify-center text-2xl";
        if (title) title.textContent = "Lampu Indikator Mati (Mode Senyap)";
        if (btn) btn.textContent = "Nyalakan Lampu Kembali";
        if (btn) btn.className = "w-full py-2.5 rounded-xl text-xs font-bold bg-amber-500 hover:bg-amber-400 text-slate-950 transition";
    }
}

async function toggleModemLed() {
    const targetStatus = !currentLedStatus;
    requireStepUp(async () => {
        showToast(targetStatus ? "Menyalakan lampu LED..." : "Mematikan lampu LED...", "info");
        try {
            const res = await fetch("/api/router/led-indicator", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    enabled: targetStatus,
                    stepup_token: currentStepUpToken,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal mengubah lampu LED");
            currentLedStatus = targetStatus;
            updateLedIndicatorUi();
            showToast(data.message || "Pengaturan LED berhasil diterapkan!", "success");
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

// ==============================================================================
// 27. STRICT PROTECTED ONT AUTHENTICATION CONTROLLER
// ==============================================================================

function openOntAuthModal() {
    requireStepUp(() => {
        const modal = document.getElementById("modal-ont-auth");
        if (modal) modal.classList.remove("hidden");
        loadOntAuthData();
        const challengeInput = document.getElementById("input-ont-challenge");
        if (challengeInput) challengeInput.value = "";
        checkOntChallengeInput();
    }, "admin");
}

function closeOntAuthModal() {
    const modal = document.getElementById("modal-ont-auth");
    if (modal) modal.classList.add("hidden");
}

async function loadOntAuthData() {
    try {
        const res = await fetch("/api/router/ont-auth");
        const data = await res.json();
        if (res.ok) {
            if (document.getElementById("ont-sn-text")) {
                document.getElementById("ont-sn-text").textContent = `${data.gpon_sn || 'HWTC273D7FB6'} (${data.hex_serial || ''})`;
            }
            if (document.getElementById("ont-state-text")) {
                document.getElementById("ont-state-text").textContent = data.gpon_state_desc || "O5 - Operasional (Terverifikasi)";
            }
        }
    } catch (e) {
        console.error("ONT load error:", e);
    }
}

function checkOntChallengeInput() {
    const input = document.getElementById("input-ont-challenge");
    const btn = document.getElementById("btn-submit-ont-auth");
    if (!input || !btn) return;
    const val = input.value.trim().toUpperCase();
    if (val === "SAYA PAHAM RESIKO") {
        btn.disabled = false;
        btn.classList.remove("opacity-40", "cursor-not-allowed");
    } else {
        btn.disabled = true;
        btn.classList.add("opacity-40", "cursor-not-allowed");
    }
}

async function submitOntAuth() {
    const loid = document.getElementById("input-ont-loid")?.value.trim();
    const password = document.getElementById("input-ont-pwd")?.value.trim();
    const challenge = document.getElementById("input-ont-challenge")?.value.trim().toUpperCase();

    if (challenge !== "SAYA PAHAM RESIKO") {
        showToast("Tantangan gagal: Ketik tepat 'SAYA PAHAM RESIKO'!", "danger");
        return;
    }

    if (!confirm("APAKAH ANDA YAKIN? Jika kredensial salah, koneksi internet serat optik rumah Anda ke Telkom akan putus.")) {
        return;
    }

    requireStepUp(async () => {
        showToast("Mengirim kredensial ONT ke modem...", "info");
        try {
            const res = await fetch("/api/router/ont-auth", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    loid,
                    password,
                    confirmation_text: challenge,
                    stepup_token: currentStepUpToken,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal memperbarui kredensial ONT");
            showToast("Kredensial ONT berhasil diperbarui pada modem!", "success");
            closeOntAuthModal();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

// ==============================================================================
// 28. 1-CLICK DHCP AUTO-ROUTE DNS CONTROLLER
// ==============================================================================

async function triggerAutoRouteDns() {
    requireStepUp(async () => {
        showToast("Mengonfigurasi DHCP modem ke Raspberry Pi...", "info");
        try {
            const res = await fetch("/api/router/dhcp-dns/auto-route", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    stepup_token: currentStepUpToken,
                    sso_token: currentSsoToken
                })
            });
            const data = await res.json();
            if (!res.ok) throw new Error(data.detail || "Gagal mengonfigurasi auto-route DNS");
            showToast("Auto-Route DNS Aktif! Semua HP di rumah otomatis merekam aplikasi.", "success");
            if (currentActivityMac) refreshCurrentDeviceActivity();
        } catch (e) {
            showToast("Error: " + e.message, "danger");
        }
    }, "admin");
}

// ==============================================================================
// 29. STARLINK LEO SATELLITE & DUAL-ISP CONTROLLER
// ==============================================================================

function openStarlinkModal() {
    const modal = document.getElementById("modal-starlink-details");
    if (modal) modal.classList.remove("hidden");
}

function closeStarlinkModal() {
    const modal = document.getElementById("modal-starlink-details");
    if (modal) modal.classList.add("hidden");
}

async function setIspProviderMode(mode) {
    try {
        const res = await fetch("/api/isp/mode", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ mode })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengubah mode ISP");
        showToast(data.message || `Provider diubah ke ${mode.toUpperCase()}`, "success");
        if (typeof refreshData === "function") refreshData();
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

async function triggerStarlinkStow() {
    if (!confirm("Ratakan antena parabola Starlink (Stow) sekarang? Antena akan dilipat datar untuk keamanan atau penyimpanan.")) return;
    try {
        const res = await fetch("/api/starlink/stow", { method: "POST" });
        const data = await res.json();
        showToast(data.message || "Perintah Stow berhasil dikirim!", "info");
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

async function triggerStarlinkUnstow() {
    try {
        const res = await fetch("/api/starlink/unstow", { method: "POST" });
        const data = await res.json();
        showToast(data.message || "Perintah Unstow berhasil dikirim!", "success");
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

async function triggerStarlinkReboot() {
    if (!confirm("Reboot terminal satelit Starlink sekarang?")) return;
    try {
        const res = await fetch("/api/starlink/reboot", { method: "POST" });
        const data = await res.json();
        showToast(data.message || "Reboot Starlink dikirim!", "warning");
    } catch (e) {
        showToast("Error: " + e.message, "danger");
    }
}

// Explicit Window Bindings for Starlink & ISP Controls
window.openStarlinkModal = openStarlinkModal;
window.closeStarlinkModal = closeStarlinkModal;
window.setIspProviderMode = setIspProviderMode;
window.triggerStarlinkStow = triggerStarlinkStow;
window.triggerStarlinkUnstow = triggerStarlinkUnstow;
window.triggerStarlinkReboot = triggerStarlinkReboot;




