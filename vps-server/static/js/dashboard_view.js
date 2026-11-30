/**
 * ==============================================================================
 * Huawei Cloud Wi-Fi & Device Manager Enterprise
 * Frontend Architecture Module: DASHBOARD VIEW CONTROLLER (dashboard_view.js)
 * ==============================================================================
 * File: dashboard_view.js
 * Purpose:
 *   Manages all primary dashboard components, real-time widget rendering,
 *   device grid cards, RSSI signal visualization, QoS speed limit badges,
 *   filter tabs (Keluarga, IoT, Tamu, Diblokir), master and individual Wi-Fi
 *   radio switches, router reboot triggers, and dual interactive Chart.js graphs
 *   (Live Bandwidth Waveform & 24-Hour Telemetry History).
 *
 * Requirements & Compliance:
 *   - Follows modular architecture and strict 500+ lines standard.
 *   - Pure vanilla JavaScript with zero external frameworks beyond Chart.js.
 *   - Reactive WebSocket updates seamlessly integrated with liveData.
 * ==============================================================================
 */

// Global reference for active device search/filtering
let currentSearchQuery = "";
let deviceSortingMode = "default"; // 'default', 'speed', 'traffic', 'name'

// ==============================================================================
// 1. FORMATTING & TELEMETRY HELPER UTILITIES
// ==============================================================================

/**
 * Format bytes per second into human-readable transfer rate (B/s, KB/s, MB/s)
 * @param {number} kbps - Speed in kilobytes per second
 * @returns {string} Human readable speed formatted string
 */
function formatSpeedRate(kbps) {
    if (!kbps || isNaN(kbps) || kbps <= 0) return "0 KB/s";
    if (kbps >= 1024) {
        return (kbps / 1024).toFixed(1) + " MB/s";
    }
    return Math.round(kbps) + " KB/s";
}

/**
 * Format traffic volume in megabytes into MB or GB
 * @param {number} mb - Traffic volume in megabytes
 * @returns {string} Human readable data volume
 */
function formatTrafficVolume(mb) {
    if (!mb || isNaN(mb) || mb <= 0) return "0 MB";
    if (mb >= 1024) {
        return (mb / 1024).toFixed(2) + " GB";
    }
    return Math.round(mb) + " MB";
}

/**
 * Evaluates Wi-Fi RSSI (dBm) and returns appropriate quality rating and CSS color classes
 * @param {number} rssi - Signal strength in dBm (-30 to -90)
 * @returns {Object} Quality assessment, signal quality label, and Tailwind color classes
 */
function evaluateRssiSignal(rssi) {
    const val = typeof rssi === "number" ? rssi : -60;
    if (val >= -55) {
        return {
            quality: "Sangat Kuat",
            colorClass: "text-emerald-400 bg-emerald-500/10 border-emerald-500/20",
            barPercent: 100,
            icon: "fa-signal"
        };
    } else if (val >= -68) {
        return {
            quality: "Kuat",
            colorClass: "text-sky-400 bg-sky-500/10 border-sky-500/20",
            barPercent: 75,
            icon: "fa-signal"
        };
    } else if (val >= -78) {
        return {
            quality: "Sedang",
            colorClass: "text-amber-400 bg-amber-500/10 border-amber-500/20",
            barPercent: 50,
            icon: "fa-signal"
        };
    } else {
        return {
            quality: "Lemah",
            colorClass: "text-rose-400 bg-rose-500/10 border-rose-500/20",
            barPercent: 25,
            icon: "fa-signal"
        };
    }
}

/**
 * Safely escape string for HTML rendering to prevent XSS
 * @param {string} str - Raw string
 * @returns {string} Escaped string
 */
function escapeHtml(str) {
    if (!str) return "";
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

/**
 * Copy string text to clipboard with user toast feedback
 * @param {string} text - Text to copy
 * @param {string} label - Label for toast confirmation
 */
function copyToClipboard(text, label = "Data") {
    if (!navigator.clipboard) {
        const textArea = document.createElement("textarea");
        textArea.value = text;
        document.body.appendChild(textArea);
        textArea.select();
        try {
            document.execCommand("copy");
            showToast(`${label} berhasil disalin ke clipboard!`, "info");
        } catch (err) {
            showToast(`Gagal menyalin ${label}`, "error");
        }
        document.body.removeChild(textArea);
        return;
    }
    navigator.clipboard.writeText(text).then(() => {
        showToast(`${label} berhasil disalin: ${text}`, "info");
    }).catch(err => {
        showToast(`Gagal menyalin: ${err.message}`, "error");
    });
}

// ==============================================================================
// 2. PRIMARY DASHBOARD RENDERER
// ==============================================================================

/**
 * Main dashboard render entrypoint. Receives router telemetry snapshot from WebSocket or polling.
 * @param {Object} data - Realtime router status payload
 */
function renderDashboard(data) {
    if (!data) return;

    // Cache latest live snapshot
    liveData = data;

    // 1. Agent Connectivity Status Badge
    renderAgentStatusBadge(data.agent_online);

    // 2. Device Counters & Summary Badges
    const devices = data.devices || [];
    const blockedDevices = devices.filter(d => d.is_blocked);

    const statDevs = document.getElementById("stat-devices-count");
    const statBlocked = document.getElementById("stat-blocked-count");
    const badgeDevs = document.getElementById("badge-total-devs");
    const badgeBlocked = document.getElementById("badge-blocked-devs");
    const badgeScheds = document.getElementById("badge-schedules-count");

    if (statDevs) statDevs.textContent = `${devices.length} Unit`;
    if (statBlocked) statBlocked.textContent = `${blockedDevices.length} Unit`;
    if (badgeDevs) badgeDevs.textContent = devices.length;
    if (badgeBlocked) badgeBlocked.textContent = blockedDevices.length;
    if (badgeScheds) badgeScheds.textContent = data.schedules_count || 0;

    // 3. Ookla Speedtest Results Summary Card
    renderSpeedtestSummary(data.speedtest);

    // 4. 1-Click VIP Isolation Button
    renderVipIsolationButton(data.vip_isolation);

    // 4b. Gaming & Work Latency Prioritization (Boost Mode)
    renderBoostModeButton(data.boost_mode);

    // 4c. Scheduled Eco & Night Sleep Mode
    renderEcoModeButton(data.eco_mode);

    // 4d. Physical Ethernet LAN Ports
    renderLanPortsWidget(data.lan_ports);

    // 5. Optical GPON Fiber Power Widget
    renderOpticalFiberWidget(data.optical_info);

    // 6. Network Latency, Ping & Auto-Heal Widget
    renderNetworkLatencyWidget(data.network_health);

    // 7. Wi-Fi Radios (2.4 GHz & 5 GHz) and Master Switch
    renderWifiRadioSwitches(data.wifi_2g, data.wifi_5g);

    // 8. Filter Tab Counters
    updateFilterTabCounters(devices, blockedDevices);

    // 9. IndiHome Fair Usage Policy (FUP) Card
    renderFupCardWidget(data.activity_overview?.fup);

    // 10. Wi-Fi Threat Defense Header Counter Badge
    renderThreatBadgeWidget(data.activity_overview?.threats);

    // 11. Connected Devices Grid Cards
    renderDeviceCards(devices);

    // 12. Live Realtime Bandwidth Waveform
    if (data.activity_overview?.bandwidth_waveform) {
        updateLiveBandwidthWaveform(data.activity_overview.bandwidth_waveform);
    }

    // 13. Dual-ISP Mode & SpaceX Starlink Satellite Widget
    renderDualIspWidget(data.isp_mode, data.starlink);

    // 14. Re-apply role based element visibility
    applyRoleUI(currentUserRole);
}

/**
 * Renders Dual-ISP (IndiHome + SpaceX Starlink) active state and satellite card
 * @param {string} ispMode - 'indihome', 'starlink', or 'hybrid'
 * @param {Object} starlink - Starlink Dishy status and telemetry
 */
function renderDualIspWidget(ispMode = "indihome", starlink = {}) {
    // 1. Update Ribbon and Modal Switcher Buttons
    const modes = ["indihome", "starlink", "hybrid"];
    modes.forEach(m => {
        const btnRibbon = document.getElementById(`btn-isp-${m}`);
        const btnModal = document.getElementById(`btn-modal-isp-${m}`);
        const isActive = (ispMode === m);

        if (btnRibbon) {
            if (isActive) {
                btnRibbon.className = (m === "hybrid")
                    ? "py-1 px-2.5 rounded-lg transition flex items-center gap-1.5 bg-gradient-to-r from-amber-600 to-orange-500 text-white font-bold shadow-xs active:scale-95"
                    : (m === "starlink")
                        ? "py-1 px-2.5 rounded-lg transition flex items-center gap-1.5 bg-gradient-to-r from-sky-600 to-blue-600 text-white font-bold shadow-xs active:scale-95"
                        : "py-1 px-2.5 rounded-lg transition flex items-center gap-1.5 bg-sky-500 text-white font-bold shadow-xs active:scale-95";
            } else {
                btnRibbon.className = "py-1 px-2.5 rounded-lg transition flex items-center gap-1.5 text-slate-400 hover:text-slate-200 font-bold active:scale-95";
            }
        }

        if (btnModal) {
            if (isActive) {
                btnModal.className = "py-2 px-2 rounded-xl transition flex flex-col items-center justify-center gap-1 bg-sky-600 text-white shadow-sm font-bold text-center";
            } else {
                btnModal.className = "py-2 px-2 rounded-xl transition flex flex-col items-center justify-center gap-1 bg-slate-800 hover:bg-slate-700 text-slate-300 font-bold text-center border border-slate-700";
            }
        }
    });

    // 2. Update Ribbon Status Badge
    const ribbonBadge = document.getElementById("badge-starlink-status");
    if (ribbonBadge) {
        if (starlink && starlink.hardware_detected && starlink.online) {
            ribbonBadge.className = "px-1.5 py-0.2 rounded-full text-[10px] bg-emerald-500/20 text-emerald-300 font-mono font-bold animate-pulse";
            ribbonBadge.textContent = "Online";
        } else {
            ribbonBadge.className = "px-1.5 py-0.2 rounded-full text-[10px] bg-sky-500/20 text-sky-300 font-mono font-bold";
            ribbonBadge.textContent = "Siap";
        }
    }

    // 3. Update Diagnostic Bar Starlink Card
    const cardBadge = document.getElementById("starlink-card-badge");
    const cardSpeed = document.getElementById("starlink-card-speed");
    const cardPing = document.getElementById("starlink-card-ping");

    if (cardBadge) {
        const isOnline = Boolean(starlink && starlink.hardware_detected && starlink.online);
        cardBadge.textContent = isOnline ? "Optimal" : "Standby";
        cardBadge.className = isOnline
            ? "text-[9px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
            : "text-[9px] font-bold px-2 py-0.5 rounded-full bg-sky-500/10 text-sky-400 border border-sky-500/20";
    }

    if (cardSpeed) {
        const down = starlink?.downlink_mbps || 0;
        const up = starlink?.uplink_mbps || 0;
        cardSpeed.textContent = `${down} / ${up} Mbps`;
    }

    if (cardPing) {
        const ping = starlink?.pop_ping_ms || 0;
        const drop = starlink?.ping_drop_rate || 0;
        cardPing.textContent = `${ping} ms • ${drop}%`;
    }

    // 4. Update Modal Elements
    const modalMode = document.getElementById("starlink-modal-current-mode");
    if (modalMode) {
        modalMode.textContent = (ispMode === "hybrid") ? "Hybrid Auto-Failover Aktif" : (ispMode === "starlink" ? "Starlink Satelit Aktif" : "IndiHome Fiber Aktif");
        modalMode.className = (ispMode === "hybrid") ? "text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-500/20 text-amber-300" : (ispMode === "starlink" ? "text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300" : "text-[10px] font-bold px-2 py-0.5 rounded-full bg-sky-500/20 text-sky-300");
    }

    const mState = document.getElementById("starlink-modal-state");
    const mSpeed = document.getElementById("starlink-modal-speed");
    const mPing = document.getElementById("starlink-modal-ping");
    const mObstr = document.getElementById("starlink-modal-obstr");
    const mAngle = document.getElementById("starlink-modal-angle");
    const mTemp = document.getElementById("starlink-modal-temp");

    if (mState) mState.textContent = starlink?.state || "STANDBY";
    if (mSpeed) mSpeed.textContent = `${starlink?.downlink_mbps || 0} / ${starlink?.uplink_mbps || 0} Mbps`;
    if (mPing) mPing.textContent = `${starlink?.pop_ping_ms || 0} ms • ${starlink?.ping_drop_rate || 0}%`;
    if (mObstr) mObstr.textContent = starlink?.obstruction_label || "0.0% (Aman)";
    if (mAngle) mAngle.textContent = `${starlink?.elevation_deg || 64.1}° Elevasi`;
    if (mTemp) mTemp.textContent = `${starlink?.dish_temp_c || 35.0} °C`;
}

/**
 * Updates Agent online/offline pulse indicator
 * @param {boolean} isOnline - Whether agent is connected
 */
function renderAgentStatusBadge(isOnline) {
    const agentDot = document.getElementById("agent-dot");
    const agentText = document.getElementById("agent-text");
    const agentBadge = document.getElementById("agent-badge");

    if (!agentDot || !agentText || !agentBadge) return;

    if (isOnline) {
        agentDot.className = "h-2 w-2 rounded-full bg-emerald-400 animate-pulse";
        agentText.textContent = "Home Agent Online (Rumah Terhubung)";
        agentBadge.className = "text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20 flex items-center gap-1.5";
    } else {
        agentDot.className = "h-2 w-2 rounded-full bg-rose-400";
        agentText.textContent = "Home Agent Offline (Terputus)";
        agentBadge.className = "text-[10px] uppercase font-bold px-2 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/20 flex items-center gap-1.5";
    }
}

/**
 * Renders Ookla speedtest download/upload metrics
 * @param {Object} speedtest - Speedtest result object
 */
function renderSpeedtestSummary(speedtest) {
    if (!speedtest) return;
    const downElem = document.getElementById("summary-speed-down");
    const upElem = document.getElementById("summary-speed-up");
    if (downElem) downElem.textContent = `${speedtest.download_mbps || 0} Mbps`;
    if (upElem) upElem.textContent = `${speedtest.upload_mbps || 0} Mbps`;
}

/**
 * Updates VIP Isolation status button
 * @param {boolean} isVipActive - Whether VIP isolation mode is currently engaged
 */
function renderVipIsolationButton(isVipActive) {
    const btnVip = document.getElementById("btn-vip-isolation");
    const iconVip = document.getElementById("icon-vip-isolation");
    const textVip = document.getElementById("text-vip-isolation");
    if (!btnVip || !iconVip || !textVip) return;

    if (isVipActive) {
        btnVip.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-lg bg-rose-600 text-white border border-rose-500 animate-pulse";
        iconVip.className = "fa-solid fa-shield-virus text-white";
        textVip.textContent = "Prioritas VIP: AKTIF";
    } else {
        btnVip.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-sm bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700";
        iconVip.className = "fa-solid fa-shield-cat text-indigo-400";
        textVip.textContent = "Prioritas VIP: Off";
    }
}

/**
 * Updates Gaming & Work Latency Prioritization (Boost Mode) header button
 * @param {Object} boostMode - Boost state payload
 */
function renderBoostModeButton(boostMode) {
    const btn = document.getElementById("btn-boost-mode");
    const text = document.getElementById("text-boost-mode");
    if (!btn || !text) return;

    if (boostMode && boostMode.active) {
        const remaining = boostMode.remaining_sec || 0;
        const mins = Math.floor(remaining / 60);
        const secs = remaining % 60;
        btn.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-md bg-sky-500 text-white border border-sky-400 animate-pulse";
        text.textContent = `Boost: ON (${mins}m ${secs}s)`;
    } else {
        btn.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-sm bg-sky-500/10 hover:bg-sky-500/20 text-sky-400 border border-sky-500/30";
        text.textContent = "Boost: Off";
    }
}

/**
 * Updates Scheduled Eco Night Mode header button
 * @param {Object} ecoMode - Eco mode config payload
 */
function renderEcoModeButton(ecoMode) {
    const btn = document.getElementById("btn-eco-mode");
    const text = document.getElementById("text-eco-mode");
    if (!btn || !text) return;

    if (ecoMode && ecoMode.enabled) {
        if (ecoMode.in_eco_window) {
            btn.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-md bg-teal-500 text-white border border-teal-400 animate-pulse";
            text.textContent = "Eco: TIDUR (Off)";
        } else {
            btn.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-sm bg-teal-500/20 text-teal-300 border border-teal-500/40";
            text.textContent = `Eco: ON (${ecoMode.start_time})`;
        }
    } else {
        btn.className = "admin-only flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-bold transition shadow-sm bg-teal-500/10 hover:bg-teal-500/20 text-teal-400 border border-teal-500/30";
        text.textContent = "Eco: Off";
    }
}

/**
 * Renders physical Ethernet LAN Ports negotiation status
 * @param {Array} lanPorts - List of LAN port statuses
 */
function renderLanPortsWidget(lanPorts) {
    const container = document.getElementById("lan-ports-grid");
    if (!container) return;

    const ports = (lanPorts && lanPorts.length > 0) ? lanPorts : [
        { port: 1, status: "Up", speed: "1000M" },
        { port: 2, status: "Up", speed: "1000M" },
        { port: 3, status: "Down", speed: "0M" },
        { port: 4, status: "Down", speed: "0M" }
    ];

    container.innerHTML = ports.map(p => {
        const isUp = String(p.status).toLowerCase() === "up";
        const isGigabit = isUp && String(p.speed).includes("1000");
        const speedText = isUp ? p.speed : "Down";
        const colorClass = !isUp ? "text-slate-500" : (isGigabit ? "text-emerald-400" : "text-amber-400");
        return `
            <div class="bg-slate-950/60 p-2 rounded-xl border border-slate-800" title="Port LAN ${p.port}: ${isUp ? `${p.speed} ${p.duplex || 'Full'}` : 'Tidak Terhubung'}">
                <span class="text-[9px] text-slate-400 block font-sans">LAN ${p.port}</span>
                <span class="text-[10px] font-bold ${colorClass}">${speedText}</span>
            </div>
        `;
    }).join("");
}

/**
 * Displays GPON Optical Fiber Redaman, Transmit Power, and Health
 * @param {Object} optic - Optical info payload
 */
function renderOpticalFiberWidget(optic) {
    if (!optic) return;
    const rxElem = document.getElementById("optic-rx");
    const txElem = document.getElementById("optic-tx");
    const badgeElem = document.getElementById("optic-health-badge");

    if (rxElem) rxElem.textContent = optic.rx_power || "-23.10 dBm";
    if (txElem) txElem.textContent = optic.tx_power || "2.14 dBm";
    if (badgeElem) {
        badgeElem.textContent = optic.health_status || "Sangat Baik (Optimal)";
        const color = optic.health_color || "emerald";
        badgeElem.className = `text-[9px] font-bold px-2 py-0.5 rounded-full bg-${color}-500/10 text-${color}-400 border border-${color}-500/20`;
    }
}

/**
 * Displays Network Latency (Ping) & DNS auto-heal health status
 * @param {Object} net - Network health payload
 */
function renderNetworkLatencyWidget(net) {
    if (!net) return;
    const pingElem = document.getElementById("net-ping");
    const badgeNet = document.getElementById("net-status-badge");
    if (pingElem) pingElem.textContent = `${net.ping_ms || 20} ms`;
    if (badgeNet) {
        const isOnline = net.internet_online !== false;
        badgeNet.textContent = isOnline ? "Online" : "Terputus";
        badgeNet.className = isOnline
            ? "text-[9px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
            : "text-[9px] font-bold px-2 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/20";
    }
}

/**
 * Renders Wi-Fi 2.4G & 5G radio state cards and the Master Power Switch
 * @param {Object} wifi2g - 2.4GHz Wi-Fi state
 * @param {Object} wifi5g - 5GHz Wi-Fi state
 */
function renderWifiRadioSwitches(wifi2g, wifi5g) {
    const is2gOn = Boolean(wifi2g?.enabled);
    const is5gOn = Boolean(wifi5g?.enabled);
    const isAnyOn = is2gOn || is5gOn;

    // Status Texts
    const stat2g = document.getElementById("stat-2g-status");
    const stat5g = document.getElementById("stat-5g-status");
    if (stat2g) {
        stat2g.textContent = is2gOn ? "Aktif" : "Nonaktif";
        stat2g.className = is2gOn ? "text-sm font-bold text-emerald-400 mt-1" : "text-sm font-bold text-slate-500 mt-1";
    }
    if (stat5g) {
        stat5g.textContent = is5gOn ? "Aktif" : "Nonaktif";
        stat5g.className = is5gOn ? "text-sm font-bold text-sky-400 mt-1" : "text-sm font-bold text-slate-500 mt-1";
    }

    // SSIDs in Radio Cards
    const cardSsid2g = document.getElementById("card-ssid-2g");
    const cardSsid5g = document.getElementById("card-ssid-5g");
    if (wifi2g?.ssid && cardSsid2g) cardSsid2g.textContent = `SSID: ${wifi2g.ssid}`;
    if (wifi5g?.ssid && cardSsid5g) cardSsid5g.textContent = `SSID: ${wifi5g.ssid}`;

    // Master Switch button & status
    const btnMaster = document.getElementById("btn-master-toggle");
    const btnMasterLabel = document.getElementById("btn-master-label");
    const masterIndicator = document.getElementById("master-indicator");
    const masterText = document.getElementById("master-status-text");

    if (btnMaster && btnMasterLabel && masterIndicator && masterText) {
        if (isAnyOn) {
            masterIndicator.className = "flex h-3 w-3 rounded-full bg-emerald-500 shadow-lg shadow-emerald-500/50";
            masterText.className = "text-xs font-bold uppercase tracking-wider text-emerald-400";
            masterText.textContent = "Wi-Fi Rumah Aktif";
            btnMaster.className = "admin-only px-6 py-3.5 rounded-2xl font-bold text-sm flex items-center gap-2.5 transition-all duration-300 shadow-xl bg-rose-500 hover:bg-rose-400 text-white shadow-rose-500/25 active:scale-95";
            btnMasterLabel.textContent = "Matikan Semua Wi-Fi";
        } else {
            masterIndicator.className = "flex h-3 w-3 rounded-full bg-slate-500";
            masterText.className = "text-xs font-bold uppercase tracking-wider text-slate-400";
            masterText.textContent = "Wi-Fi Rumah Mati";
            btnMaster.className = "admin-only px-6 py-3.5 rounded-2xl font-bold text-sm flex items-center gap-2.5 transition-all duration-300 shadow-xl bg-emerald-500 hover:bg-emerald-400 text-white shadow-emerald-500/25 active:scale-95";
            btnMasterLabel.textContent = "Nyalakan Semua Wi-Fi";
        }
    }

    // Individual Band Buttons
    const badge2g = document.getElementById("badge-2g");
    const btn2g = document.getElementById("btn-toggle-2g");
    const btn2gLabel = document.getElementById("btn-label-2g");
    if (badge2g && btn2g && btn2gLabel) {
        if (is2gOn) {
            badge2g.className = "text-xs font-bold px-2.5 py-1 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30";
            badge2g.textContent = "Aktif";
            btn2g.className = "admin-only py-3 rounded-2xl font-bold text-xs flex items-center justify-center gap-2 transition bg-slate-800 hover:bg-rose-500/20 hover:text-rose-400 text-slate-200 border border-slate-700";
            btn2gLabel.textContent = "Matikan";
        } else {
            badge2g.className = "text-xs font-bold px-2.5 py-1 rounded-full bg-slate-800 text-slate-500 border border-slate-700";
            badge2g.textContent = "Mati";
            btn2g.className = "admin-only py-3 rounded-2xl font-bold text-xs flex items-center justify-center gap-2 transition bg-emerald-600 hover:bg-emerald-500 text-white";
            btn2gLabel.textContent = "Nyalakan";
        }
    }

    const badge5g = document.getElementById("badge-5g");
    const btn5g = document.getElementById("btn-toggle-5g");
    const btn5gLabel = document.getElementById("btn-label-5g");
    if (badge5g && btn5g && btn5gLabel) {
        if (is5gOn) {
            badge5g.className = "text-xs font-bold px-2.5 py-1 rounded-full bg-sky-500/15 text-sky-400 border border-sky-500/30";
            badge5g.textContent = "Aktif";
            btn5g.className = "admin-only py-3 rounded-2xl font-bold text-xs flex items-center justify-center gap-2 transition bg-slate-800 hover:bg-rose-500/20 hover:text-rose-400 text-slate-200 border border-slate-700";
            btn5gLabel.textContent = "Matikan";
        } else {
            badge5g.className = "text-xs font-bold px-2.5 py-1 rounded-full bg-slate-800 text-slate-500 border border-slate-700";
            badge5g.textContent = "Mati";
            btn5g.className = "admin-only py-3 rounded-2xl font-bold text-xs flex items-center justify-center gap-2 transition bg-emerald-600 hover:bg-emerald-500 text-white";
            btn5gLabel.textContent = "Nyalakan";
        }
    }
}

/**
 * Updates counts on category filter tabs
 * @param {Array} devices - Full list of devices
 * @param {Array} blockedDevices - List of blocked devices
 */
function updateFilterTabCounters(devices, blockedDevices) {
    const countSemua = devices.length;
    const countKeluarga = devices.filter(d => (d.group || "").toLowerCase() === "keluarga").length;
    const countIot = devices.filter(d => (d.group || "").toLowerCase() === "iot").length;
    const countTamu = devices.filter(d => (d.group || "").toLowerCase() === "tamu").length;
    const countDiblokir = blockedDevices.length;

    const elSemua = document.getElementById("count-tab-semua");
    const elKeluarga = document.getElementById("count-tab-keluarga");
    const elIot = document.getElementById("count-tab-iot");
    const elTamu = document.getElementById("count-tab-tamu");
    const elDiblokir = document.getElementById("count-tab-diblokir");

    if (elSemua) elSemua.textContent = countSemua;
    if (elKeluarga) elKeluarga.textContent = countKeluarga;
    if (elIot) elIot.textContent = countIot;
    if (elTamu) elTamu.textContent = countTamu;
    if (elDiblokir) elDiblokir.textContent = countDiblokir;
}

/**
 * Updates FUP (Fair Usage Policy) quota progress card
 * @param {Object} fup - FUP status payload
 */
function renderFupCardWidget(fup) {
    if (!fup) return;
    const fupUsage = document.getElementById("fup-usage-text");
    if (fupUsage) fupUsage.textContent = `${fup.used_gb || 0} GB / ${fup.limit_gb || 1000} GB`;
    
    const fupPct = document.getElementById("fup-percent-text");
    if (fupPct) fupPct.textContent = `${fup.percentage || 0}%`;

    const fupBar = document.getElementById("fup-progress-bar");
    if (fupBar) {
        const pct = Math.min(100, fup.percentage || 0);
        fupBar.style.width = `${pct}%`;
        if (pct >= 90) {
            fupBar.className = "bg-gradient-to-r from-rose-500 to-red-600 h-full rounded-full transition-all duration-500";
        } else if (pct >= 75) {
            fupBar.className = "bg-gradient-to-r from-amber-500 to-orange-500 h-full rounded-full transition-all duration-500";
        } else {
            fupBar.className = "bg-gradient-to-r from-emerald-500 to-sky-500 h-full rounded-full transition-all duration-500";
        }
    }

    const fupRem = document.getElementById("fup-remaining-text");
    if (fupRem) fupRem.textContent = `Sisa: ${fup.remaining_gb || 0} GB`;

    const fupReset = document.getElementById("fup-reset-text");
    if (fupReset) fupReset.textContent = `Reset: ${fup.days_remaining || 0} hari`;

    const fupBadge = document.getElementById("fup-status-badge");
    if (fupBadge) {
        const pct = fup.percentage || 0;
        fupBadge.textContent = pct < 75 ? "Aman (100% Speed)" : (pct < 90 ? "FUP 1 (50% Speed)" : "FUP 2 (20% Speed)");
        fupBadge.className = pct < 75
            ? "text-[9px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
            : (pct < 90
                ? "text-[9px] font-bold px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-400 border border-amber-500/20"
                : "text-[9px] font-bold px-2 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/20");
    }
}

/**
 * Updates Wi-Fi Threat Defense Counter Badge in Navigation Bar
 * @param {Object} threatsSummary - Threat summary object
 */
function renderThreatBadgeWidget(threatsSummary) {
    const badgeThreats = document.getElementById("badge-threats-count");
    if (!badgeThreats) return;
    const actCnt = threatsSummary?.active_count || 0;
    badgeThreats.textContent = actCnt;
    if (actCnt > 0) {
        badgeThreats.className = "px-1.5 py-0.2 rounded-full text-[10px] bg-rose-500 text-white font-mono font-black animate-bounce";
    } else {
        badgeThreats.className = "px-1.5 py-0.2 rounded-full text-[10px] bg-rose-500/20 text-rose-300 font-mono font-bold";
    }
}

// ==============================================================================
// 3. FILTER TAB CONTROLLER
// ==============================================================================

/**
 * Filter Tab Switcher (semua, keluarga, iot, tamu, diblokir)
 * @param {string} group - Target filter identifier
 */
function setFilterGroup(group) {
    currentFilter = group;
    document.querySelectorAll(".tab-btn").forEach(btn => {
        btn.className = "tab-btn px-3.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 transition shrink-0";
    });
    const activeBtn = document.getElementById(`tab-${group}`);
    if (activeBtn) {
        activeBtn.className = "tab-btn px-3.5 py-1.5 rounded-xl bg-sky-500 text-white transition shrink-0";
    }
    if (liveData && liveData.devices) {
        renderDeviceCards(liveData.devices);
    }
}

// ==============================================================================
// 4. CONNECTED DEVICES GRID CARDS RENDERER
// ==============================================================================

/**
 * Renders all device cards with full security, QoS, RSSI, and activity features
 * @param {Array} devices - Connected devices list
 */
function renderDeviceCards(devices) {
    const container = document.getElementById("devices-container");
    if (!container) return;

    if (!devices || devices.length === 0) {
        container.innerHTML = `<div class="py-12 text-center text-xs text-slate-500 col-span-2">Tidak ada perangkat yang terhubung.</div>`;
        return;
    }

    // Apply active filter
    let filtered = devices;
    if (currentFilter === "keluarga") {
        filtered = devices.filter(d => (d.group || "").toLowerCase() === "keluarga");
    } else if (currentFilter === "iot") {
        filtered = devices.filter(d => (d.group || "").toLowerCase() === "iot");
    } else if (currentFilter === "tamu") {
        filtered = devices.filter(d => (d.group || "").toLowerCase() === "tamu");
    } else if (currentFilter === "diblokir") {
        filtered = devices.filter(d => d.is_blocked);
    }

    if (filtered.length === 0) {
        container.innerHTML = `<div class="py-12 text-center text-xs text-slate-500 col-span-2">Tidak ada perangkat dalam kategori ini.</div>`;
        return;
    }

    const isAdmin = (currentUserRole === "admin");

    container.innerHTML = filtered.map(d => {
        const isBlocked = Boolean(d.is_blocked);
        const isSelf = Boolean(d.is_self);
        const displayName = escapeHtml(d.custom_name || d.hostname || "Device");
        const rawDisplayName = d.custom_name || d.hostname || "Device";
        const isWifi5G = d.band === "5GHz";
        const group = (d.group || "umum").toLowerCase();

        // 1. App Activity Badge
        const act = d.app_activity;
        const currApp = act?.current_app;
        let appBadge = "";
        if (currApp) {
            appBadge = `
                <span class="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[10px] font-bold border shadow-xs" style="background-color: ${currApp.color}15; border-color: ${currApp.color}40; color: ${currApp.color};" title="Aplikasi Aktif: ${escapeHtml(currApp.name)} (${escapeHtml(currApp.category)})">
                    <i class="${escapeHtml(currApp.icon)}"></i>
                    <span class="truncate max-w-[85px]">${escapeHtml(currApp.name)}</span>
                </span>
            `;
        }

        // 2. Group Badge
        let groupBadge = `<span class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-slate-800 text-slate-400">Umum</span>`;
        if (group === "keluarga") {
            groupBadge = `<span class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-indigo-500/15 text-indigo-400 border border-indigo-500/30">👨‍👩‍👧‍👦 Keluarga</span>`;
        } else if (group === "iot") {
            groupBadge = `<span class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">💡 Smart Home</span>`;
        } else if (group === "tamu") {
            groupBadge = `<span class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-amber-500/15 text-amber-400 border border-amber-500/30">👤 Tamu</span>`;
        }

        // 3. New Device & Bandwidth Hog Badges
        const newBadge = d.is_new ? `<span class="px-2 py-0.5 rounded-md text-[10px] font-black bg-rose-500 text-white animate-bounce">🚨 BARU</span>` : "";
        const hogBadge = d.is_bandwidth_hog ? `<span class="px-2 py-0.5 rounded-md text-[10px] font-black bg-amber-500/20 text-amber-400 border border-amber-500/30 flex items-center gap-1"><i class="fa-solid fa-fire text-amber-500"></i> PEMAKAN KUOTA</span>` : "";

        const speedFormatted = formatSpeedRate(d.speed_kbps);
        const trafficFormatted = formatTrafficVolume(d.traffic_mb);

        // 4. Signal RSSI Badge
        const rssiVal = typeof d.rssi === "number" ? d.rssi : -55;
        const rssiEval = evaluateRssiSignal(rssiVal);
        const rssiBadge = `
            <span class="px-2 py-0.5 rounded-md text-[10px] font-bold border flex items-center gap-1 ${rssiEval.colorClass}" title="Kekuatan Sinyal RSSI">
                <i class="fa-solid fa-signal text-[9px]"></i>
                <span>${rssiVal} dBm (${rssiEval.quality})</span>
            </span>
        `;

        // 5. QoS Speed Limit Badge
        const speedLimit = d.app_activity?.speed_limit_mbps || d.app_activity?.limits?.speed_limit_mbps || d.speed_limit || 0;
        const qosBadge = speedLimit > 0 ? `
            <span class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-amber-500/15 text-amber-300 border border-amber-500/30 flex items-center gap-1 shadow-xs" title="Batas Kecepatan Bandwidth QoS Aktif">
                <i class="fa-solid fa-traffic-light text-amber-400"></i>
                <span>⚡ Limit: ${speedLimit} Mbps</span>
            </span>
        ` : "";

        // 6. Guest Temporary Access Timer Countdown
        let guestTimerBadge = "";
        if (d.guest_remaining_sec && d.guest_remaining_sec > 0) {
            const mins = Math.floor(d.guest_remaining_sec / 60);
            const secs = d.guest_remaining_sec % 60;
            guestTimerBadge = `
                <div class="px-2.5 py-1 rounded-xl bg-amber-500/10 text-amber-400 border border-amber-500/20 text-[10px] font-bold flex items-center gap-1.5" data-guest-mac="${d.mac}">
                    <i class="fa-solid fa-hourglass-half animate-pulse"></i>
                    <span>Akses: Sisa <span class="guest-time">${mins}m ${secs}s</span></span>
                </div>
            `;
        }

        // 7. Parental Limits (Quota, Screen Time, Blocked Apps)
        const qStats = d.app_activity?.quota_stats;
        let limitsBadge = "";
        if (qStats && (qStats.max_mb > 0 || qStats.max_screen_time_mins > 0 || (qStats.blocked_apps && qStats.blocked_apps.length > 0))) {
            let limitDetails = [];
            if (qStats.max_mb > 0) {
                limitDetails.push(`Kuota: ${qStats.used_mb}/${qStats.max_mb} MB (${qStats.quota_percent}%)`);
            }
            if (qStats.max_screen_time_mins > 0) {
                limitDetails.push(`Layar: ${qStats.screen_time_mins}/${qStats.max_screen_time_mins}m`);
            }
            if (qStats.blocked_apps && qStats.blocked_apps.length > 0) {
                limitDetails.push(`Kunci: ${qStats.blocked_apps.length} App`);
            }

            const isWarn = qStats.is_quota_exceeded || qStats.is_screen_time_exceeded;
            limitsBadge = `
                <div class="px-2.5 py-1 rounded-xl text-[10px] font-bold flex items-center justify-between border ${isWarn ? 'bg-rose-500/15 text-rose-300 border-rose-500/30' : 'bg-purple-500/10 text-purple-300 border-purple-500/20'}">
                    <span class="flex items-center gap-1.5 truncate">
                        <i class="fa-solid fa-user-shield text-purple-400"></i>
                        <span>${limitDetails.join(" • ")}</span>
                    </span>
                    ${isWarn ? '<span class="text-rose-400 font-extrabold uppercase ml-2 animate-pulse">BATAS HABIS</span>' : ''}
                </div>
            `;
        }

        // 8. App Activity Row
        let appActivityRow = "";
        if (currApp) {
            appActivityRow = `
                <div class="flex items-center justify-between text-[11px] px-2.5 py-1.5 rounded-xl bg-slate-900/70 border border-slate-800 text-slate-300">
                    <div class="flex items-center gap-2 truncate">
                        <span class="text-[10px] text-slate-400">Aktif:</span>
                        <span class="font-bold flex items-center gap-1.5 truncate" style="color: ${currApp.color}">
                            <i class="${escapeHtml(currApp.icon)}"></i>
                            <span>${escapeHtml(currApp.name)}</span>
                        </span>
                        <span class="text-[10px] text-slate-500 font-normal hidden sm:inline">&bull; ${escapeHtml(currApp.category)}</span>
                    </div>
                    <button onclick="openActivityModal('${d.mac}', '${rawDisplayName}')" class="text-[10px] font-bold text-sky-400 hover:text-sky-300 flex items-center gap-1 shrink-0 ml-2 transition">
                        <span>Riwayat Web</span>
                        <i class="fa-solid fa-chevron-right text-[9px]"></i>
                    </button>
                </div>
            `;
        } else {
            appActivityRow = `
                <div class="flex items-center justify-between text-[11px] px-2.5 py-1.5 rounded-xl bg-slate-900/40 border border-slate-800/60 text-slate-400">
                    <span class="text-[10px]"><i class="fa-solid fa-chart-pie mr-1 text-slate-500"></i> Pantau Web & Aplikasi</span>
                    <button onclick="openActivityModal('${d.mac}', '${rawDisplayName}')" class="text-[10px] font-bold text-sky-400 hover:text-sky-300 flex items-center gap-1 transition">
                        <span>Buka Detail</span>
                        <i class="fa-solid fa-chevron-right text-[9px]"></i>
                    </button>
                </div>
            `;
        }

        // 9. Full Card HTML Structure
        return `
            <div class="rounded-2xl border ${isSelf ? 'border-sky-500/40 bg-sky-500/[0.04]' : isBlocked ? 'border-rose-500/40 bg-rose-500/[0.04]' : 'border-slate-800 bg-slate-950/60'} p-4 space-y-3.5 transition hover:border-slate-700 shadow-sm">
                <div class="flex items-start justify-between gap-3">
                    <div class="flex items-center gap-3">
                        ${(() => {
                            let iconCls = "fa-mobile-screen";
                            let iconClr = "text-slate-300";
                            const vLow = (d.vendor || "").toLowerCase();
                            const dLow = (displayName || "").toLowerCase();
                            if (isSelf) {
                                iconCls = "fa-shield-halved";
                                iconClr = "text-sky-400";
                            } else if (isBlocked) {
                                iconCls = "fa-ban";
                                iconClr = "text-rose-400";
                            } else if (vLow.includes("apple") || dLow.includes("iphone") || dLow.includes("ipad") || dLow.includes("mac")) {
                                iconCls = dLow.includes("mac") ? "fa-laptop" : "fa-brands fa-apple";
                                iconClr = "text-slate-100";
                            } else if (vLow.includes("samsung") || dLow.includes("samsung") || dLow.includes("galaxy")) {
                                iconCls = "fa-mobile-screen";
                                iconClr = "text-indigo-400";
                            } else if (vLow.includes("xiaomi") || dLow.includes("redmi") || dLow.includes("poco")) {
                                iconCls = "fa-mobile";
                                iconClr = "text-orange-400";
                            } else if (vLow.includes("playstation") || dLow.includes("ps5") || dLow.includes("ps4")) {
                                iconCls = "fa-gamepad";
                                iconClr = "text-blue-400";
                            } else if (vLow.includes("tv") || dLow.includes("smarttv") || dLow.includes("box")) {
                                iconCls = "fa-tv";
                                iconClr = "text-emerald-400";
                            } else if (vLow.includes("camera") || vLow.includes("tapo") || dLow.includes("cam") || dLow.includes("cctv")) {
                                iconCls = "fa-video";
                                iconClr = "text-amber-400";
                            } else if (vLow.includes("pc") || vLow.includes("intel") || vLow.includes("dell") || vLow.includes("hp") || dLow.includes("laptop") || dLow.includes("desktop")) {
                                iconCls = "fa-laptop";
                                iconClr = "text-sky-300";
                            }
                            return `
                                <div class="h-10 w-10 rounded-2xl ${isSelf ? 'bg-sky-500/15 text-sky-400 border border-sky-500/30' : isBlocked ? 'bg-rose-500/10 text-rose-400 border border-rose-500/20' : 'bg-slate-800/80 border border-slate-700/80'} flex items-center justify-center text-base shrink-0 shadow-inner">
                                    <i class="fa-solid ${iconCls} ${iconClr}"></i>
                                </div>
                            `;
                        })()}
                        <div>
                            <div class="flex items-center gap-1.5 flex-wrap">
                                <span class="font-bold text-white text-sm truncate max-w-[150px] sm:max-w-[190px]" title="${displayName}">
                                    ${displayName}
                                </span>
                                ${appBadge}
                                ${newBadge}
                                ${hogBadge}
                                ${(!isSelf && isAdmin) ? `
                                    <button onclick="openEditModal('${d.mac}', '${rawDisplayName}', '${group}')" class="text-slate-500 hover:text-sky-400 transition" title="Edit Nama & Kategori">
                                        <i class="fa-solid fa-pen text-[10px]"></i>
                                    </button>
                                ` : ''}
                            </div>
                            <p class="text-[11px] text-slate-400 font-mono">
                                <span onclick="copyToClipboard('${d.ip}', 'Alamat IP')" class="cursor-pointer hover:text-sky-400" title="Klik untuk salin IP">${d.ip}</span>
                                &bull; 
                                <span onclick="copyToClipboard('${d.mac}', 'MAC Address')" class="text-slate-500 cursor-pointer hover:text-sky-400" title="Klik untuk salin MAC">${d.mac}</span>
                            </p>
                        </div>
                    </div>

                    <div class="flex flex-col items-end gap-1 shrink-0">
                        <span class="text-[10px] font-bold px-2 py-0.5 rounded-full ${isSelf ? 'bg-sky-500/20 text-sky-300 border border-sky-500/30' : isBlocked ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30' : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20'}">
                            ${isSelf ? '🛡️ SERVER AGENT (WLAN)' : isBlocked ? 'DIBLOKIR' : 'TERHUBUNG'}
                        </span>
                        ${groupBadge}
                    </div>
                </div>

                <div class="flex items-center justify-between text-[11px] pt-1 border-t border-slate-800/60 text-slate-400">
                    <div class="flex items-center gap-1.5 flex-wrap">
                        <span class="px-2 py-0.5 rounded-md font-semibold ${isWifi5G ? 'bg-sky-500/10 text-sky-400' : 'bg-emerald-500/10 text-emerald-400'}">
                            ${d.band || '2.4GHz'}
                        </span>
                        <span class="text-slate-300 font-medium">${escapeHtml(d.vendor || 'Wi-Fi Client')}</span>
                        ${rssiBadge}
                        ${d.can_steer_5g ? `
                            <button onclick="steerDeviceTo5g('${d.mac}', '${rawDisplayName}')" class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-sky-500/15 text-sky-300 border border-sky-500/30 hover:bg-sky-500 hover:text-white transition flex items-center gap-1 shadow-xs" title="Band Steering: Pindahkan perangkat ke pita 5GHz yang lebih kencang">
                                <i class="fa-solid fa-plane-departure text-[9px]"></i>
                                <span>Pindah 5G</span>
                            </button>
                        ` : ''}
                        ${d.in_dead_zone ? `
                            <span class="px-2 py-0.5 rounded-md text-[10px] font-bold bg-rose-500/20 text-rose-300 border border-rose-500/30 flex items-center gap-1" title="Sinyal Wi-Fi Lemah (< -80 dBm)">
                                <i class="fa-solid fa-triangle-exclamation text-rose-400"></i>
                                <span>Dead Zone</span>
                            </span>
                        ` : ''}
                    </div>
                    <div class="flex items-center gap-2 font-mono">
                        ${qosBadge}
                        <span class="text-sky-400 font-bold"><i class="fa-solid fa-gauge-high text-[10px] mr-1"></i>${speedFormatted}</span>
                        <span class="text-slate-400">&bull;</span>
                        <span class="text-slate-300 font-semibold">${trafficFormatted}</span>
                    </div>
                </div>

                ${limitsBadge}

                ${appActivityRow}

                ${guestTimerBadge}

                <div class="pt-1 flex items-center gap-2 flex-wrap sm:flex-nowrap">
                    ${isSelf ? `
                        <div class="w-full py-2 rounded-xl text-center font-semibold text-[11px] bg-sky-500/10 text-sky-300 border border-sky-500/20 flex items-center justify-center gap-1.5">
                            <i class="fa-solid fa-wifi"></i>
                            <span>Koneksi Nirkabel WLAN Dilindungi (Anti-Lockout)</span>
                        </div>
                    ` : isBlocked ? (
                        isAdmin ? `
                            <button onclick="unblockDevice('${d.mac}')" class="flex-1 py-2 rounded-xl font-bold text-xs bg-emerald-600 hover:bg-emerald-500 text-white flex items-center justify-center gap-2 transition shadow-sm active:scale-98">
                                <i class="fa-solid fa-check"></i>
                                <span>Buka Blokir</span>
                            </button>
                            <button onclick="openSpeedLimitModal('${d.mac}', '${rawDisplayName}', ${speedLimit})" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-amber-500/10 hover:bg-amber-500/20 text-amber-400 border border-amber-500/30 transition shadow-xs" title="Batas Kecepatan Bandwidth (QoS)">
                                <i class="fa-solid fa-traffic-light"></i>
                            </button>
                            <button onclick="triggerWakeOnLan('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition shadow-xs" title="Wake-on-LAN: Nyalakan Komputer / Laptop dari Jauh">
                                <i class="fa-solid fa-power-off"></i>
                            </button>
                            <button onclick="quickBoostDevice('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-sky-500/10 hover:bg-sky-500/20 text-sky-400 border border-sky-500/30 transition shadow-xs" title="1-Click Gaming / Work Boost: Prioritaskan Latensi">
                                <i class="fa-solid fa-bolt"></i>
                            </button>
                            <button onclick="openDeviceLimitsModal('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-purple-500/10 hover:bg-purple-500/20 text-purple-400 border border-purple-500/30 transition shadow-xs" title="Batas Kuota & Kunci Aplikasi">
                                <i class="fa-solid fa-user-shield"></i>
                            </button>
                            <button onclick="openActivityModal('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 transition shadow-xs" title="Lihat Aktivitas Web & Aplikasi">
                                <i class="fa-solid fa-chart-pie"></i>
                            </button>
                            <button onclick="openVoucherModal('${d.mac}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-amber-500/15 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 transition shadow-xs" title="Buka Blokir dengan Voucher Tamu">
                                <i class="fa-solid fa-ticket"></i>
                            </button>
                        ` : `
                            <div class="w-full py-1.5 text-center text-xs text-rose-400 font-semibold bg-rose-500/10 rounded-xl">Perangkat Ini Diblokir oleh Admin</div>
                        `
                    ) : (
                        isAdmin ? `
                            <button onclick="blockDevice('${d.mac}')" class="flex-1 py-2 rounded-xl font-bold text-xs bg-rose-500/15 hover:bg-rose-500 text-rose-300 hover:text-white border border-rose-500/30 flex items-center justify-center gap-2 transition active:scale-98">
                                <i class="fa-solid fa-ban"></i>
                                <span>Putus Akses (Blokir)</span>
                            </button>
                            <button onclick="openSpeedLimitModal('${d.mac}', '${rawDisplayName}', ${speedLimit})" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-amber-500/10 hover:bg-amber-500/20 text-amber-400 border border-amber-500/30 transition shadow-xs" title="Batas Kecepatan Bandwidth (QoS)">
                                <i class="fa-solid fa-traffic-light"></i>
                            </button>
                            <button onclick="triggerWakeOnLan('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition shadow-xs" title="Wake-on-LAN: Nyalakan Komputer / Laptop dari Jauh">
                                <i class="fa-solid fa-power-off"></i>
                            </button>
                            <button onclick="quickBoostDevice('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-sky-500/10 hover:bg-sky-500/20 text-sky-400 border border-sky-500/30 transition shadow-xs" title="1-Click Gaming / Work Boost: Prioritaskan Latensi">
                                <i class="fa-solid fa-bolt"></i>
                            </button>
                            <button onclick="openDeviceLimitsModal('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-purple-500/10 hover:bg-purple-500/20 text-purple-400 border border-purple-500/30 transition shadow-xs" title="Batas Kuota, Waktu Layar & Kunci Aplikasi">
                                <i class="fa-solid fa-user-shield"></i>
                            </button>
                            <button onclick="openActivityModal('${d.mac}', '${rawDisplayName}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-indigo-500/10 hover:bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 transition shadow-xs" title="Lihat Aktivitas Web & Aplikasi">
                                <i class="fa-solid fa-chart-pie"></i>
                            </button>
                            <button onclick="openVoucherModal('${d.mac}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-amber-500/15 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 transition shadow-xs" title="Buka Blokir dengan Voucher Tamu">
                                <i class="fa-solid fa-ticket"></i>
                            </button>
                            <button onclick="openGuestTimerModal('${d.mac}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-slate-800 hover:bg-slate-700 text-amber-400 border border-slate-700 transition" title="Beri Akses Sementara (Timer)">
                                <i class="fa-solid fa-hourglass-half"></i>
                            </button>
                            <button onclick="openVoucherModal('${d.mac}')" class="px-2.5 py-2 rounded-xl text-xs font-semibold bg-amber-500/15 hover:bg-amber-500/30 text-amber-300 border border-amber-500/30 transition shadow-xs" title="Terapkan Voucher Tamu ke Perangkat Ini">
                                <i class="fa-solid fa-ticket"></i>
                            </button>
                        ` : `
                            <button onclick="openActivityModal('${d.mac}', '${rawDisplayName}')" class="w-full py-1.5 text-center text-xs text-indigo-400 font-semibold bg-indigo-500/10 rounded-xl hover:bg-indigo-500/20 transition flex items-center justify-center gap-1.5">
                                <i class="fa-solid fa-chart-pie"></i>
                                <span>Lihat Aktivitas Aplikasi</span>
                            </button>
                        `
                    )}
                </div>
            </div>
        `;
    }).join("");
}

// ==============================================================================
// 5. HARDWARE ROUTER & WI-FI CONTROLS
// ==============================================================================

/**
 * Master Toggle: Turn all Wi-Fi radios (2.4G & 5G) On or Off together
 */
function toggleBothWifi() {
    if (!liveData) return;
    const isAnyOn = liveData.wifi_2g?.enabled || liveData.wifi_5g?.enabled;
    const targetEnable = !isAnyOn;

    executeAction(async () => {
        const res = await fetch("/api/wifi/toggle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                band: "both",
                enable: targetEnable,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengubah saklar Wi-Fi");
        showToast(data.message || "Status Wi-Fi berhasil diubah", "success");
        refreshData();
    }, "admin");
}

/**
 * Individual Band Toggle: Turn 2.4 GHz or 5 GHz radio On or Off
 * @param {string} band - '2.4g' or '5g'
 */
function toggleWifi(band) {
    if (!liveData) return;
    const is2g = band === "2.4g";
    const currentEnabled = is2g ? liveData.wifi_2g?.enabled : liveData.wifi_5g?.enabled;
    const targetEnable = !currentEnabled;

    executeAction(async () => {
        const res = await fetch("/api/wifi/toggle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                band,
                enable: targetEnable,
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengubah status pita Wi-Fi");
        showToast(data.message || "Status pita Wi-Fi berhasil diubah", "success");
        refreshData();
    }, "admin");
}

/**
 * Remote Router Reboot: Sends reboot command to Huawei HG8145V5
 */
function rebootRouter() {
    if (!confirm("Reboot router Huawei dari jarak jauh? Internet rumah akan terputus sekitar 45 detik.")) {
        return;
    }
    executeAction(async () => {
        const res = await fetch("/api/router/reboot", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal me-reboot router");
        showToast(data.message || "Router sedang me-reboot...", "success");
    }, "admin");
}

/**
 * VIP Mode Toggle: Disconnects non-family clients to dedicate 100% bandwidth
 */
function toggleVipIsolation() {
    executeAction(async () => {
        const res = await fetch("/api/vip-isolation/toggle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengubah mode isolasi VIP");
        showToast(data.message, "success");
        refreshData();
    }, "admin");
}

// ==============================================================================
// 6. DUAL INTERACTIVE CHART.JS GRAPHS
// ==============================================================================

/**
 * Initializes the realtime Live Bandwidth Waveform (Download & Upload kB/s)
 */
function initLiveBandwidthChart() {
    const ctx = document.getElementById("liveBandwidthChart");
    if (!ctx) return;

    // Destroy existing instance to prevent canvas recreation conflicts
    if (liveBandwidthChartInstance) {
        liveBandwidthChartInstance.destroy();
    }

    liveBandwidthChartInstance = new Chart(ctx, {
        type: "line",
        data: {
            labels: [],
            datasets: [
                {
                    label: "Download (KB/s)",
                    data: [],
                    borderColor: "#38bdf8",
                    backgroundColor: "rgba(56, 189, 248, 0.12)",
                    borderWidth: 2,
                    tension: 0.4,
                    fill: true,
                    pointRadius: 1
                },
                {
                    label: "Upload (KB/s)",
                    data: [],
                    borderColor: "#34d399",
                    backgroundColor: "rgba(52, 211, 153, 0.08)",
                    borderWidth: 2,
                    tension: 0.4,
                    fill: true,
                    pointRadius: 1
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: false,
            plugins: {
                legend: {
                    display: true,
                    labels: { color: "#94a3b8", font: { size: 10, weight: "bold" } }
                }
            },
            scales: {
                x: {
                    grid: { color: "#1e293b" },
                    ticks: { color: "#64748b", font: { size: 9 }, maxTicksLimit: 6 }
                },
                y: {
                    grid: { color: "#1e293b" },
                    ticks: { color: "#94a3b8", font: { size: 9 } },
                    title: { display: false }
                }
            }
        }
    });
}

/**
 * Pushes newest real-time bandwidth sample to the Live Waveform Chart
 * @param {Array} waveform - Array of {time, rx_kbps, tx_kbps}
 */
function updateLiveBandwidthWaveform(waveform) {
    if (!liveBandwidthChartInstance || !waveform || waveform.length === 0) return;
    const labels = waveform.map(p => p.time);
    const rxData = waveform.map(p => p.rx_kbps);
    const txData = waveform.map(p => p.tx_kbps);

    liveBandwidthChartInstance.data.labels = labels;
    liveBandwidthChartInstance.data.datasets[0].data = rxData;
    liveBandwidthChartInstance.data.datasets[1].data = txData;
    liveBandwidthChartInstance.update("none");
}

/**
 * Initializes the 24-Hour Telemetry Historical Chart (GPON dBm & Ping ms)
 */
function initTelemetryChart() {
    const ctx = document.getElementById("telemetryChart");
    if (!ctx) return;

    if (telemetryChartInstance) {
        telemetryChartInstance.destroy();
    }

    telemetryChartInstance = new Chart(ctx, {
        type: "line",
        data: {
            labels: [],
            datasets: [
                {
                    label: "Redaman Fiber GPON (dBm)",
                    data: [],
                    borderColor: "#10b981",
                    backgroundColor: "rgba(16, 185, 129, 0.1)",
                    borderWidth: 2,
                    tension: 0.35,
                    fill: true,
                    yAxisID: "yOptic"
                },
                {
                    label: "Latensi Ping (ms)",
                    data: [],
                    borderColor: "#0284c7",
                    backgroundColor: "rgba(2, 132, 199, 0.1)",
                    borderWidth: 2,
                    tension: 0.35,
                    fill: false,
                    yAxisID: "yPing"
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { labels: { color: "#94a3b8", font: { size: 10, weight: "bold" } } }
            },
            scales: {
                x: { grid: { color: "#1e293b" }, ticks: { color: "#64748b", font: { size: 10 } } },
                yOptic: {
                    type: "linear",
                    position: "left",
                    grid: { color: "#1e293b" },
                    ticks: { color: "#10b981", font: { size: 10 } },
                    title: { display: true, text: "dBm", color: "#10b981" }
                },
                yPing: {
                    type: "linear",
                    position: "right",
                    grid: { drawOnChartArea: false },
                    ticks: { color: "#0284c7", font: { size: 10 } },
                    title: { display: true, text: "ms", color: "#0284c7" }
                }
            }
        }
    });

    fetchTelemetryHistory();
}

/**
 * Fetches 24-hour telemetry snapshots from the backend and plots them
 */
async function fetchTelemetryHistory() {
    try {
        const res = await fetch("/api/telemetry/history");
        const list = await res.json();
        if (telemetryChartInstance && list && list.length > 0) {
            telemetryChartInstance.data.labels = list.map(s => s.time);
            telemetryChartInstance.data.datasets[0].data = list.map(s => s.rx_power);
            telemetryChartInstance.data.datasets[1].data = list.map(s => s.ping_ms);
            telemetryChartInstance.update();
        }
    } catch (e) {
        console.error("Telemetry chart error:", e);
    }
}

