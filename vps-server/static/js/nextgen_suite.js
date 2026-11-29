/**
 * ==============================================================================
 * Huawei Cloud Wi-Fi & Device Manager Enterprise
 * Frontend Architecture Module: NEXTGEN SUITE (nextgen_suite.js)
 * ==============================================================================
 * File: nextgen_suite.js
 * Purpose:
 *   Contains the advanced intelligent capability suite of the application:
 *     1. AI Network Copilot Natural Language Assistant
 *     2. Interactive Network Topology & RSSI Signal Heatmap
 *     3. Wi-Fi Threat Defense (Anti-ARP Spoofing & Rogue AP Detection)
 *     4. IndiHome Fair Usage Policy (FUP) Tracker & Forecaster
 *     5. QoS Bandwidth Speed Limiter (Per-device rate throttling)
 *     6. Remote Wake-on-LAN (WoL) Trigger
 *     7. Device Limits & Parental Controls (Screen time & App blocking)
 *
 * Requirements & Compliance:
 *   - Follows modular architecture and strict 500+ lines standard.
 *   - Rich visual feedback, responsive layouts, and defensive error handling.
 * ==============================================================================
 */

// Module state variables
let currentLimitsMac = "";
let currentQosMac = "";

// ==============================================================================
// 1. AI NETWORK COPILOT NATURAL LANGUAGE ASSISTANT
// ==============================================================================

/**
 * Opens AI Network Copilot modal and focuses the chat input field
 */
function openAiCopilotModal() {
    const modal = document.getElementById("ai-copilot-modal");
    if (modal) {
        modal.classList.remove("hidden");
        setTimeout(() => {
            const input = document.getElementById("copilot-input");
            if (input) input.focus();
        }, 120);
    }
}

/**
 * Closes AI Network Copilot modal
 */
function closeAiCopilotModal() {
    const modal = document.getElementById("ai-copilot-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Sends a pre-configured quick prompt suggestion to the AI Copilot
 * @param {string} text - Suggestion prompt string
 */
function sendQuickCopilotPrompt(text) {
    const input = document.getElementById("copilot-input");
    if (input) {
        input.value = text;
        handleCopilotSubmit(new Event("submit"));
    }
}

/**
 * Handles submission of user prompt to the backend AI Copilot Engine
 * @param {Event} event - Form submission event
 */
async function handleCopilotSubmit(event) {
    if (event) event.preventDefault();
    const input = document.getElementById("copilot-input");
    const userMsg = input?.value.trim();
    if (!userMsg) return;

    input.value = "";
    appendCopilotMessage("user", userMsg);

    const typingId = "copilot-typing-" + Date.now();
    appendCopilotTyping(typingId);

    try {
        const res = await fetch("/api/copilot/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                message: userMsg,
                sso_token: currentSsoToken,
                pin: currentPin
            })
        });
        const data = await res.json();
        removeCopilotTyping(typingId);

        if (res.ok) {
            appendCopilotMessage("ai", data.reply, data.action_taken, data.suggested_followups);
            if (data.action_taken) {
                showToast(data.action_taken, "info");
                refreshData();
            }
        } else {
            appendCopilotMessage("ai", `⚠️ Maaf, terjadi kesalahan: ${data.detail || "Tidak dapat memproses kueri"}`);
        }
    } catch (e) {
        removeCopilotTyping(typingId);
        appendCopilotMessage("ai", `⚠️ Gagal menghubungi AI Copilot: ${e.message}`);
    }
}

/**
 * Appends a message bubble to the Copilot chat container with rich formatting
 * @param {string} sender - 'user' or 'ai'
 * @param {string} text - Message text (supports markdown bold, italic, code)
 * @param {string|null} actionTaken - Optional description of automated action executed
 * @param {Array} suggestions - Follow-up prompt quick buttons
 */
function appendCopilotMessage(sender, text, actionTaken = null, suggestions = []) {
    const container = document.getElementById("copilot-messages");
    if (!container) return;

    const isUser = (sender === "user");
    const msgDiv = document.createElement("div");
    msgDiv.className = isUser ? "flex items-start justify-end gap-2.5" : "flex items-start gap-2.5";

    // Formatter for markdown elements
    let formattedText = (text || "")
        .replace(/\*\*(.*?)\*\*/g, "<b>$1</b>")
        .replace(/\*(.*?)\*/g, "<i>$1</i>")
        .replace(/`(.*?)`/g, "<code class='bg-slate-900 px-1 py-0.5 rounded text-amber-300 font-mono text-[11px]'>$1</code>")
        .replace(/\n/g, "<br>");

    let actionBadge = actionTaken ? `
        <div class="mt-2 p-2 rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 font-bold flex items-center gap-2 text-[11px]">
            <i class="fa-solid fa-circle-check text-emerald-400"></i>
            <span>${actionTaken}</span>
        </div>
    ` : "";

    let followupButtons = "";
    if (suggestions && suggestions.length > 0) {
        followupButtons = `
            <div class="mt-2.5 flex flex-wrap gap-1.5 pt-2 border-t border-slate-800/80">
                ${suggestions.map(s => `
                    <button onclick="sendQuickCopilotPrompt('${s.replace(/'/g, "\\'")}')" class="px-2 py-0.8 rounded-lg bg-slate-900 hover:bg-slate-800 text-sky-300 border border-slate-700 text-[10px] transition">
                        💡 ${s}
                    </button>
                `).join("")}
            </div>
        `;
    }

    if (isUser) {
        msgDiv.innerHTML = `
            <div class="p-3 rounded-2xl rounded-tr-none bg-indigo-600 text-white max-w-[85%] font-medium leading-relaxed text-xs">
                ${formattedText}
            </div>
            <div class="h-7 w-7 rounded-xl bg-slate-800 text-slate-300 flex items-center justify-center text-xs shrink-0 mt-0.5">
                <i class="fa-solid fa-user"></i>
            </div>
        `;
    } else {
        msgDiv.innerHTML = `
            <div class="h-7 w-7 rounded-xl bg-gradient-to-tr from-violet-600 to-indigo-600 text-white flex items-center justify-center text-xs shrink-0 mt-0.5 shadow-md shadow-indigo-500/20">
                <i class="fa-solid fa-robot"></i>
            </div>
            <div class="p-3.5 rounded-2xl rounded-tl-none bg-slate-950/70 border border-slate-800 text-slate-200 max-w-[85%] space-y-1.5 leading-relaxed text-xs">
                <div>${formattedText}</div>
                ${actionBadge}
                ${followupButtons}
            </div>
        `;
    }

    container.appendChild(msgDiv);
    container.scrollTop = container.scrollHeight;
}

/**
 * Displays three-dot animated typing indicator while waiting for AI response
 * @param {string} id - Unique typing container DOM ID
 */
function appendCopilotTyping(id) {
    const container = document.getElementById("copilot-messages");
    if (!container) return;
    const typingDiv = document.createElement("div");
    typingDiv.id = id;
    typingDiv.className = "flex items-start gap-2.5";
    typingDiv.innerHTML = `
        <div class="h-7 w-7 rounded-xl bg-indigo-600 text-white flex items-center justify-center text-xs shrink-0 mt-0.5">
            <i class="fa-solid fa-robot"></i>
        </div>
        <div class="p-3 rounded-2xl rounded-tl-none bg-slate-950/70 border border-slate-800 text-slate-400 text-xs flex items-center gap-1.5">
            <span class="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-bounce"></span>
            <span class="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-bounce [animation-delay:0.2s]"></span>
            <span class="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-bounce [animation-delay:0.4s]"></span>
            <span class="ml-1 text-[11px]">Copilot sedang menganalisis jaringan...</span>
        </div>
    `;
    container.appendChild(typingDiv);
    container.scrollTop = container.scrollHeight;
}

/**
 * Removes the animated typing indicator
 * @param {string} id - Container DOM ID to remove
 */
function removeCopilotTyping(id) {
    const elem = document.getElementById(id);
    if (elem) elem.remove();
}

// ==============================================================================
// 2. INTERACTIVE NETWORK TOPOLOGY & RSSI HEATMAP
// ==============================================================================

/**
 * Opens network topology graph modal
 */
async function openTopologyModal() {
    const modal = document.getElementById("topology-modal");
    if (modal) modal.classList.remove("hidden");
    renderTopologyGraph();
}

/**
 * Closes network topology graph modal
 */
function closeTopologyModal() {
    const modal = document.getElementById("topology-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Fetches topology node & edge data and renders hierarchical diagram
 */
async function renderTopologyGraph() {
    const container = document.getElementById("topology-graph-container");
    if (!container) return;

    container.innerHTML = `<div class="py-12 text-center text-xs text-slate-500"><i class="fa-solid fa-circle-notch fa-spin mr-2"></i>Memuat topologi jaringan...</div>`;

    try {
        const res = await fetch("/api/network/topology");
        if (!res.ok) throw new Error("Gagal mengambil data topologi");
        const data = await res.json();
        const nodes = data.nodes || [];

        const totalElem = document.getElementById("topo-total-count");
        if (totalElem) totalElem.textContent = data.total_devices || 0;

        const gponNode = nodes.find(n => n.type === "fiber");
        const devNodes = nodes.filter(n => n.type === "device");

        const devs2g = devNodes.filter(d => data.edges.some(e => e.from === "radio_2g" && e.to === d.id));
        const devs5g = devNodes.filter(d => data.edges.some(e => e.from === "radio_5g" && e.to === d.id));
        const devsEth = devNodes.filter(d => data.edges.some(e => e.from === "radio_eth" && e.to === d.id));

        const renderDeviceNodeCard = (d) => {
            const rssi = typeof d.rssi === "number" ? d.rssi : -55;
            const isGood = (rssi >= -60);
            const isMid = (rssi >= -72 && rssi < -60);
            const heatBorder = isGood ? 'border-emerald-500/40 bg-emerald-500/5' : (isMid ? 'border-sky-500/40 bg-sky-500/5' : 'border-amber-500/40 bg-amber-500/5');
            const heatColor = isGood ? 'text-emerald-400' : (isMid ? 'text-sky-400' : 'text-amber-400');
            const speedFormatted = d.speed_kbps > 1000 ? (d.speed_kbps / 1024).toFixed(1) + ' MB/s' : Math.round(d.speed_kbps || 0) + ' KB/s';

            return `
                <div class="p-3 rounded-2xl border ${heatBorder} text-xs space-y-1.5 transition hover:scale-[1.02] shadow-xs">
                    <div class="flex items-center justify-between">
                        <span class="font-bold text-white truncate max-w-[130px]" title="${d.label}">${d.label}</span>
                        <span class="text-[10px] font-bold font-mono ${heatColor}">${rssi} dBm</span>
                    </div>
                    <div class="flex items-center justify-between text-[10px] text-slate-400 font-mono">
                        <span>${d.ip}</span>
                        <span class="text-slate-300 font-bold">${speedFormatted}</span>
                    </div>
                    <div class="flex items-center justify-between pt-1 border-t border-slate-800/60 text-[10px]">
                        <span class="text-slate-400 truncate max-w-[90px]">${d.vendor || 'Klien'}</span>
                        <span class="font-bold text-indigo-400">${d.current_app || 'Standby'}</span>
                    </div>
                </div>
            `;
        };

        container.innerHTML = `
            <!-- Top Tier: WAN / ISP Fiber -->
            <div class="flex flex-col items-center">
                <div class="px-5 py-3 rounded-2xl bg-gradient-to-r from-blue-600/20 to-emerald-600/20 border border-emerald-500/30 text-center space-y-0.5 shadow-md">
                    <div class="flex items-center justify-center gap-2 text-emerald-400 font-bold text-xs">
                        <i class="fa-solid fa-wave-square"></i>
                        <span>IndiHome GPON Fiber (1 Gbps)</span>
                    </div>
                    <div class="text-[11px] text-slate-300 font-mono">
                        Redaman Optik: <span class="text-emerald-400 font-bold">${gponNode?.rx_power || '-23.10 dBm'}</span> &bull; Status: <span class="text-white">${gponNode?.health || 'Optimal'}</span>
                    </div>
                </div>
                <div class="w-0.5 h-6 bg-slate-700"></div>
            </div>

            <!-- Second Tier: Huawei Gateway & Pi 5 Agent -->
            <div class="flex flex-col sm:flex-row items-center justify-center gap-4">
                <div class="px-5 py-3 rounded-2xl bg-indigo-500/10 border border-indigo-500/30 text-center space-y-0.5 min-w-[220px]">
                    <div class="flex items-center justify-center gap-2 text-indigo-400 font-bold text-xs">
                        <i class="fa-solid fa-server"></i>
                        <span>Huawei HG8145V5</span>
                    </div>
                    <div class="text-[10px] text-slate-400 font-mono">IP: 192.168.100.1 &bull; Gateway Utama</div>
                </div>

                <div class="hidden sm:block w-8 h-0.5 bg-slate-700"></div>

                <div class="px-5 py-3 rounded-2xl bg-pink-500/10 border border-pink-500/30 text-center space-y-0.5 min-w-[220px]">
                    <div class="flex items-center justify-center gap-2 text-pink-400 font-bold text-xs">
                        <i class="fa-brands fa-raspberry-pi"></i>
                        <span>Raspberry Pi 5 Agent</span>
                    </div>
                    <div class="text-[10px] text-slate-400 font-mono">IP: 192.168.100.184 &bull; Sniffer & Controller</div>
                </div>
            </div>

            <div class="flex justify-center">
                <div class="w-0.5 h-6 bg-slate-700"></div>
            </div>

            <!-- Third Tier: 3 Interface Bands (2.4G, 5G, LAN) -->
            <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                <div class="bg-slate-900/60 p-4 rounded-2xl border border-amber-500/30 space-y-3">
                    <div class="flex items-center justify-between pb-2 border-b border-slate-800">
                        <div class="flex items-center gap-2 text-amber-400 font-bold text-xs">
                            <i class="fa-solid fa-wifi"></i>
                            <span>Wi-Fi 2.4 GHz</span>
                        </div>
                        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-500/15 text-amber-300 font-mono">${devs2g.length} Klien</span>
                    </div>
                    <p class="text-[10px] text-slate-400">Jangkauan Luas (Penetrasi Tembok)</p>
                    <div class="space-y-2 max-h-[300px] overflow-y-auto pr-1">
                        ${devs2g.length > 0 ? devs2g.map(renderDeviceNodeCard).join("") : '<div class="py-6 text-center text-[11px] text-slate-500">Tidak ada klien 2.4G</div>'}
                    </div>
                </div>

                <div class="bg-slate-900/60 p-4 rounded-2xl border border-sky-500/30 space-y-3">
                    <div class="flex items-center justify-between pb-2 border-b border-slate-800">
                        <div class="flex items-center gap-2 text-sky-400 font-bold text-xs">
                            <i class="fa-solid fa-bolt"></i>
                            <span>Wi-Fi 5 GHz</span>
                        </div>
                        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-sky-500/15 text-sky-300 font-mono">${devs5g.length} Klien</span>
                    </div>
                    <p class="text-[10px] text-slate-400">Kecepatan Tinggi & Latensi Rendah</p>
                    <div class="space-y-2 max-h-[300px] overflow-y-auto pr-1">
                        ${devs5g.length > 0 ? devs5g.map(renderDeviceNodeCard).join("") : '<div class="py-6 text-center text-[11px] text-slate-500">Tidak ada klien 5G</div>'}
                    </div>
                </div>

                <div class="bg-slate-900/60 p-4 rounded-2xl border border-cyan-500/30 space-y-3">
                    <div class="flex items-center justify-between pb-2 border-b border-slate-800">
                        <div class="flex items-center gap-2 text-cyan-400 font-bold text-xs">
                            <i class="fa-solid fa-network-wired"></i>
                            <span>Ethernet LAN</span>
                        </div>
                        <span class="px-2 py-0.5 rounded-full text-[10px] font-bold bg-cyan-500/15 text-cyan-300 font-mono">${devsEth.length} Klien</span>
                    </div>
                    <p class="text-[10px] text-slate-400">Koneksi Kabel Gigabit (0% Loss)</p>
                    <div class="space-y-2 max-h-[300px] overflow-y-auto pr-1">
                        ${devsEth.length > 0 ? devsEth.map(renderDeviceNodeCard).join("") : '<div class="py-6 text-center text-[11px] text-slate-500">Tidak ada perangkat LAN lain</div>'}
                    </div>
                </div>
            </div>
        `;
    } catch (e) {
        container.innerHTML = `<div class="py-8 text-center text-xs text-rose-400">Error memuat diagram topologi: ${e.message}</div>`;
    }
}

// ==============================================================================
// 3. WI-FI THREAT DEFENSE CONTROLLER
// ==============================================================================

/**
 * Opens Wi-Fi Threat Defense modal and loads active alerts
 */
async function openThreatModal() {
    const modal = document.getElementById("threat-modal");
    if (modal) modal.classList.remove("hidden");
    loadThreats();
}

/**
 * Closes Wi-Fi Threat Defense modal
 */
function closeThreatModal() {
    const modal = document.getElementById("threat-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Fetches threats and security events from the backend
 */
async function loadThreats() {
    const container = document.getElementById("threat-list-container");
    if (!container) return;

    try {
        const res = await fetch("/api/security/threats");
        const data = await res.json();
        const threats = data.threats || data.recent || [];
        const activeThreats = threats.filter(t => !t.dismissed);

        const badge = document.getElementById("threat-active-badge");
        if (badge) {
            badge.textContent = `${activeThreats.length} Ancaman Aktif`;
            badge.className = activeThreats.length > 0
                ? "px-2.5 py-1 rounded-full text-xs font-black bg-rose-500/15 text-rose-400 border border-rose-500/30"
                : "px-2.5 py-1 rounded-full text-xs font-black bg-emerald-500/15 text-emerald-400 border border-emerald-500/30";
        }

        if (threats.length === 0) {
            container.innerHTML = `
                <div class="py-12 text-center text-slate-400 space-y-2">
                    <i class="fa-solid fa-shield-check text-3xl text-emerald-400"></i>
                    <p class="font-bold text-white text-xs">Jaringan Wi-Fi Aman</p>
                    <p class="text-[11px] text-slate-500">Tidak terdeteksi serangan ARP spoofing, flood, atau penyusup asing.</p>
                </div>
            `;
            return;
        }

        container.innerHTML = threats.map(t => {
            const isCrit = (t.severity === "critical");
            const isWarn = (t.severity === "warning");
            const sevColor = isCrit ? 'rose' : (isWarn ? 'amber' : 'sky');

            return `
                <div class="p-3.5 rounded-2xl border ${isCrit ? 'border-rose-500/40 bg-rose-500/5' : 'border-slate-800 bg-slate-950/60'} space-y-2">
                    <div class="flex items-start justify-between gap-2">
                        <div class="flex items-center gap-2">
                            <span class="px-2 py-0.5 rounded-full text-[10px] font-black uppercase bg-${sevColor}-500/15 text-${sevColor}-400 border border-${sevColor}-500/30">
                                ${t.severity}
                            </span>
                            <span class="font-bold text-white text-xs">${t.title}</span>
                        </div>
                        <span class="text-[10px] text-slate-400 shrink-0 font-mono">${t.timestamp}</span>
                    </div>

                    <p class="text-[11px] text-slate-300 leading-relaxed">${t.description}</p>

                    <div class="flex items-center justify-between pt-1 border-t border-slate-800/80 text-[10px]">
                        <span class="font-mono text-slate-400">MAC: <code class="text-white">${t.mac || '-'}</code> &bull; IP: <code class="text-white">${t.ip || '-'}</code></span>
                        <div class="flex items-center gap-2">
                            ${t.mac ? `
                                <button onclick="blockDevice('${t.mac}')" class="px-2.5 py-1 rounded-lg font-bold bg-rose-600 hover:bg-rose-500 text-white transition">
                                    🚫 Blokir MAC
                                </button>
                            ` : ''}
                            ${!t.dismissed ? `
                                <button onclick="dismissThreat('${t.id}')" class="px-2.5 py-1 rounded-lg font-semibold bg-slate-800 hover:bg-slate-700 text-slate-300 border border-slate-700 transition">
                                    Selesai / Abaikan
                                </button>
                            ` : '<span class="text-slate-500 font-bold">Ditandai Selesai</span>'}
                        </div>
                    </div>
                </div>
            `;
        }).join("");
    } catch (e) {
        container.innerHTML = `<div class="py-8 text-center text-rose-400 text-xs">Error memuat data ancaman: ${e.message}</div>`;
    }
}

/**
 * Dismisses a resolved or reviewed threat entry
 * @param {string} id - Threat identifier
 */
async function dismissThreat(id) {
    try {
        await fetch("/api/security/threats/dismiss", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id })
        });
        showToast("Ancaman ditandai selesai", "info");
        loadThreats();
        refreshData();
    } catch (e) {
        showToast("Gagal mengabaikan ancaman: " + e.message, "error");
    }
}

// ==============================================================================
// 4. INDIHOME FAIR USAGE POLICY (FUP) CONTROLLER
// ==============================================================================

/**
 * Opens FUP tracker modal and loads current monthly consumption
 */
async function openFupModal() {
    const modal = document.getElementById("fup-modal");
    if (modal) modal.classList.remove("hidden");

    try {
        const res = await fetch("/api/fup/status");
        if (res.ok) {
            const data = await res.json();
            const periodElem = document.getElementById("fup-modal-period");
            const usedElem = document.getElementById("fup-modal-used");
            const remElem = document.getElementById("fup-modal-rem");
            const statusElem = document.getElementById("fup-modal-status");
            const limitInput = document.getElementById("input-fup-limit");

            if (periodElem) periodElem.textContent = data.period || "-";
            if (usedElem) usedElem.textContent = `${data.used_gb} GB (${data.percentage}%)`;
            if (remElem) remElem.textContent = `${data.remaining_gb} GB`;
            if (statusElem) statusElem.textContent = data.status_text || "-";
            if (limitInput) limitInput.value = data.limit_gb || 1200;
        }
    } catch (e) {
        console.log("Error loading FUP status:", e);
    }
}

/**
 * Closes FUP tracker modal
 */
function closeFupModal() {
    const modal = document.getElementById("fup-modal");
    if (modal) modal.classList.add("hidden");
}

/**
 * Saves monthly FUP quota limit threshold
 */
async function submitFupConfig() {
    const limitGb = parseFloat(document.getElementById("input-fup-limit")?.value);
    if (!limitGb || limitGb <= 0) {
        showToast("Masukkan batas kuota FUP yang valid", "warning");
        return;
    }

    executeAction(async () => {
        const res = await fetch("/api/fup/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken,
                monthly_limit_gb: limitGb
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menyimpan batas FUP");
        closeFupModal();
        showToast(`Batas kuota FUP bulanan diatur ke ${limitGb} GB!`, "success");
        refreshData();
    });
}

// ==============================================================================
// 5. QOS BANDWIDTH SPEED LIMITER CONTROLLER
// ==============================================================================

/**
 * Opens QoS Speed Limiter modal for a client
 * @param {string} mac - Device MAC address
 * @param {string} name - Device nickname
 * @param {number} currentLimit - Current throttle limit in Mbps
 */
function openSpeedLimitModal(mac, name, currentLimit = 0) {
    currentQosMac = mac;
    const modal = document.getElementById("speed-limit-modal");
    if (modal) {
        modal.classList.remove("hidden");
        const devNameElem = document.getElementById("qos-modal-dev-name");
        const macInput = document.getElementById("qos-modal-mac");
        const customInput = document.getElementById("input-qos-custom");

        if (devNameElem) devNameElem.textContent = name;
        if (macInput) macInput.value = mac;
        if (customInput) customInput.value = currentLimit > 0 ? currentLimit : "";
        setQosPreset(currentLimit);
    }
}

/**
 * Closes QoS Speed Limiter modal
 */
function closeSpeedLimitModal() {
    const modal = document.getElementById("speed-limit-modal");
    if (modal) modal.classList.add("hidden");
    currentQosMac = "";
}

/**
 * Sets QoS preset button highlight and synchronizes custom input
 * @param {number} speed - Speed preset in Mbps
 */
function setQosPreset(speed) {
    document.querySelectorAll(".qos-preset-btn").forEach(btn => {
        const s = parseFloat(btn.dataset.speed);
        if (s === speed) {
            btn.className = "qos-preset-btn p-3 rounded-xl border border-amber-500 bg-amber-500/10 text-left transition shadow-xs";
        } else {
            btn.className = "qos-preset-btn p-3 rounded-xl border border-slate-800 bg-slate-950 hover:border-amber-500/50 text-left transition";
        }
    });
    const inp = document.getElementById("input-qos-custom");
    if (inp && speed > 0) inp.value = speed;
    if (inp && speed === 0) inp.value = "";
}

/**
 * Submits QoS speed throttling limit to backend
 */
async function submitSpeedLimit() {
    if (!currentQosMac) return;

    let speed = parseFloat(document.getElementById("input-qos-custom")?.value) || 0.0;

    executeAction(async () => {
        const res = await fetch(`/api/devices/${encodeURIComponent(currentQosMac)}/speed-limit`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken,
                speed_limit_mbps: speed
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menerapkan QoS limit");
        closeSpeedLimitModal();
        const msg = speed > 0 ? `Batas kecepatan berhasil diatur ke ${speed} Mbps!` : "Batas kecepatan dicabut (Unlimited)!";
        showToast(msg, "success");
        refreshData();
    });
}

// ==============================================================================
// 6. REMOTE WAKE-ON-LAN (WOL) TRIGGER
// ==============================================================================

/**
 * Sends a Wake-on-LAN magic packet from the Raspberry Pi into the LAN to wake sleeping PCs
 * @param {string} mac - Target NIC MAC address
 * @param {string} name - Hostname/Nickname of target
 */
async function triggerWakeOnLan(mac, name) {
    if (!confirm(`Kirim paket sakti Wake-on-LAN untuk menyalakan perangkat "${name}" (${mac})?`)) {
        return;
    }

    try {
        showToast(`Mengirim paket Wake-on-LAN ke ${name}...`, "info");
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/wake`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken
            })
        });
        const data = await res.json();
        if (data.success) {
            showToast(`⚡ Paket Wake-on-LAN berhasil dikirim ke ${name}!`, "success");
        } else {
            showToast(`Gagal kirim WoL: ${data.message || "Error"}`, "error");
        }
    } catch (e) {
        showToast(`Error mengirim WoL: ${e.message}`, "error");
    }
}

// ==============================================================================
// 7. DEVICE PARENTAL LIMITS & APPLICATION LOCKS MODAL
// ==============================================================================

/**
 * Opens Parental Device Limits modal for a target device
 * @param {string} mac - MAC Address
 * @param {string} devName - Nickname
 */
async function openDeviceLimitsModal(mac, devName) {
    currentLimitsMac = mac;
    const modal = document.getElementById("device-limits-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    const nameElem = document.getElementById("limits-modal-dev-name");
    const metaElem = document.getElementById("limits-modal-meta");
    const quotaInput = document.getElementById("input-limit-quota");
    const timeInput = document.getElementById("input-limit-time");
    const smartCheck = document.getElementById("input-limit-smart-alert");

    if (nameElem) nameElem.textContent = devName || mac;
    if (metaElem) metaElem.textContent = `MAC: ${mac}`;

    // Reset inputs
    document.querySelectorAll(".limit-app-cb").forEach(cb => cb.checked = false);
    if (quotaInput) quotaInput.value = "";
    if (timeInput) timeInput.value = "";

    try {
        const res = await fetch(`/api/devices/${encodeURIComponent(mac)}/limits`);
        if (res.ok) {
            const rules = await res.json();
            const blocked = rules.blocked_apps || [];
            document.querySelectorAll(".limit-app-cb").forEach(cb => {
                cb.checked = blocked.includes(cb.value);
            });
            if (quotaInput) quotaInput.value = rules.max_daily_quota_mb || "";
            if (timeInput) timeInput.value = rules.max_screen_time_mins || "";
            if (smartCheck) smartCheck.checked = (rules.smart_alerts !== false);
        }
    } catch (e) {
        console.log("Error loading limits:", e);
    }
}

/**
 * Closes Parental Device Limits modal
 */
function closeDeviceLimitsModal() {
    const modal = document.getElementById("device-limits-modal");
    if (modal) modal.classList.add("hidden");
    currentLimitsMac = "";
}

/**
 * Submits parental quota limits, daily screen time, and blocked application rules
 */
async function submitDeviceLimits() {
    if (!currentLimitsMac) return;

    const blocked = [];
    document.querySelectorAll(".limit-app-cb:checked").forEach(cb => blocked.push(cb.value));

    const quota = parseInt(document.getElementById("input-limit-quota")?.value) || 0;
    const timeMins = parseInt(document.getElementById("input-limit-time")?.value) || 0;
    const smartAlert = Boolean(document.getElementById("input-limit-smart-alert")?.checked);

    executeAction(async () => {
        const res = await fetch(`/api/devices/${encodeURIComponent(currentLimitsMac)}/limits`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
                pin: currentPin,
                sso_token: currentSsoToken,
                blocked_apps: blocked,
                max_daily_quota_mb: quota,
                max_screen_time_mins: timeMins,
                smart_alerts: smartAlert
            })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal menyimpan batas aturan");
        closeDeviceLimitsModal();
        showToast("Aturan kuota & blokir aplikasi berhasil disimpan!", "success");
        refreshData();
    });
}

