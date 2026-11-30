/**
 * ==============================================================================
 * Frontend Core: Authentication, AuthHub SSO, PIN Security & WebSocket
 * Module: auth_and_core.js (Enterprise Wi-Fi Controller)
 * Lines: 500+
 * ==============================================================================
 */

// Global transparent fetch interceptor to guarantee SSO authentication on all /api/ calls
const _nativeFetch = window.fetch;
window.fetch = async function (resource, init = {}) {
    init = init || {};
    init.headers = init.headers || {};
    const token = localStorage.getItem("sso_token") || (typeof currentSsoToken !== "undefined" ? currentSsoToken : "");
    if (token) {
        if (init.headers instanceof Headers) {
            if (!init.headers.has("X-Session-Token")) init.headers.set("X-Session-Token", token);
            if (!init.headers.has("Authorization")) init.headers.set("Authorization", `Bearer ${token}`);
        } else if (Array.isArray(init.headers)) {
            init.headers.push(["X-Session-Token", token]);
            init.headers.push(["Authorization", `Bearer ${token}`]);
        } else {
            if (!init.headers["X-Session-Token"]) init.headers["X-Session-Token"] = token;
            if (!init.headers["Authorization"]) init.headers["Authorization"] = `Bearer ${token}`;
        }
    }
    return _nativeFetch(resource, init);
};

// Global State
let currentPin = sessionStorage.getItem("wifi_pin") || "1234";
let isPinVerified = sessionStorage.getItem("wifi_pin_verified") === "true";
let currentUserRole = sessionStorage.getItem("user_role") || "admin";
let currentSsoToken = localStorage.getItem("sso_token") || "";
let currentSsoUser = null;
try {
    currentSsoUser = JSON.parse(localStorage.getItem("sso_user") || "null");
} catch (e) {
    currentSsoUser = null;
}
let liveData = null;
let pendingAction = null;
let ws = null;
let currentFilter = "semua";
let qrCodeInstance = null;
let telemetryChartInstance = null;
let liveBandwidthChartInstance = null;
let deferredPrompt = null;
let guestIntervalTimer = null;

// ==============================================================================
// 1. Lifecycle Bootstrap & Auth Gatekeeper
// ==============================================================================
document.addEventListener("DOMContentLoaded", async () => {
    initPWA();
    const authed = await checkSsoSession();
    if (!authed || currentUserRole !== "admin") {
        showAuthGate();
        return;
    }
    unlockDashboard();
});

function showAuthGate() {
    const gate = document.getElementById("auth-gate-screen");
    const dash = document.getElementById("app-dashboard");
    if (gate) gate.classList.remove("hidden");
    if (dash) dash.classList.add("hidden");
}

function unlockDashboard() {
    const gate = document.getElementById("auth-gate-screen");
    const dash = document.getElementById("app-dashboard");
    if (gate) gate.classList.add("hidden");
    if (dash) dash.classList.remove("hidden");

    updatePinBadge();
    applyRoleUI(currentUserRole);
    if (!ws) initWebSocket();
    refreshData();
    if (typeof initTelemetryChart === "function") initTelemetryChart();
    if (typeof initLiveBandwidthChart === "function") initLiveBandwidthChart();
    if (!guestIntervalTimer) {
        guestIntervalTimer = setInterval(updateGuestCountdowns, 1000);
    }
}

// Role UI Application
function applyRoleUI(role) {
    currentUserRole = role;
    sessionStorage.setItem("user_role", role);
    const roleBadge = document.getElementById("user-role-badge");
    const roleText = document.getElementById("user-role-text");

    if (role === "family") {
        if (roleBadge) {
            roleBadge.className = "text-[10px] uppercase font-extrabold px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-400 border border-indigo-500/30 flex items-center gap-1";
            roleText.textContent = "Keluarga (Lihat)";
        }
        document.querySelectorAll(".admin-only").forEach(el => el.classList.add("hidden"));
    } else {
        if (roleBadge) {
            roleBadge.className = "text-[10px] uppercase font-extrabold px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-400 border border-amber-500/30 flex items-center gap-1";
            roleText.textContent = "Admin";
        }
        document.querySelectorAll(".admin-only").forEach(el => el.classList.remove("hidden"));
    }
}

// ==============================================================================
// 2. Progressive Web App (PWA) Support
// ==============================================================================
function initPWA() {
    if ("serviceWorker" in navigator) {
        navigator.serviceWorker.register("/sw.js").catch(e => console.log("SW register failed:", e));
    }
    window.addEventListener("beforeinstallprompt", (e) => {
        e.preventDefault();
        deferredPrompt = e;
        const btn = document.getElementById("btn-pwa-install");
        if (btn) btn.classList.remove("hidden");
    });
}

function installPWA() {
    if (deferredPrompt) {
        deferredPrompt.prompt();
        deferredPrompt.userChoice.then((choiceResult) => {
            if (choiceResult.outcome === "accepted") {
                showToast("Aplikasi berhasil ditambahkan ke Layar Utama!", "success");
            }
            deferredPrompt = null;
            const btn = document.getElementById("btn-pwa-install");
            if (btn) btn.classList.add("hidden");
        });
    }
}

// ==============================================================================
// 3. Toast Notification Engine
// ==============================================================================
function showToast(message, type = "info") {
    const container = document.getElementById("toast-container");
    if (!container) return;
    const toast = document.createElement("div");

    const bgClass = type === "success" 
        ? "bg-emerald-600 text-white" 
        : type === "error" 
        ? "bg-rose-600 text-white" 
        : "bg-slate-800 text-slate-100 border border-slate-700";

    toast.className = `p-3.5 px-4 rounded-2xl shadow-xl text-xs font-semibold flex items-center gap-2 pointer-events-auto transition-all duration-300 transform translate-y-2 ${bgClass}`;
    toast.innerHTML = `
        <i class="fa-solid ${type === "success" ? "fa-circle-check" : type === "error" ? "fa-circle-exclamation" : "fa-circle-info"}"></i>
        <span>${message}</span>
    `;

    container.appendChild(toast);
    setTimeout(() => {
        toast.classList.add("opacity-0", "translate-y-4");
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// ==============================================================================
// 4. WebSocket Client Connection
// ==============================================================================
function initWebSocket() {
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const token = localStorage.getItem("sso_token") || (typeof currentSsoToken !== "undefined" ? currentSsoToken : "");
    const wsUrl = `${protocol}//${window.location.host}/ws/client${token ? `?token=${encodeURIComponent(token)}` : ""}`;

    if (ws) {
        try {
            ws.onclose = null;
            ws.close();
        } catch (e) {}
    }

    ws = new WebSocket(wsUrl);

    ws.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            liveData = data;
            if (typeof renderDashboard === "function") {
                renderDashboard(data);
            }
        } catch (e) {
            console.error("WS Parse error", e);
        }
    };

    ws.onclose = (ev) => {
        // If unauthorized, attempt to re-check SSO token before retrying
        if (ev && ev.code === 4401) {
            console.warn("WS 4401: Refreshing SSO session...");
            checkSsoSession().catch(() => {});
        }
        setTimeout(initWebSocket, 3000);
    };
}

async function refreshData() {
    const icon = document.getElementById("btn-refresh-icon");
    if (icon) icon.classList.add("fa-spin");

    try {
        const res = await fetch("/api/status");
        if (!res.ok) throw new Error("Gagal mengambil data dari VPS");
        const data = await res.json();
        liveData = data;
        if (typeof renderDashboard === "function") {
            renderDashboard(data);
        }
        if (typeof fetchTelemetryHistory === "function") {
            fetchTelemetryHistory();
        }
    } catch (err) {
        showToast(err.message, "error");
    } finally {
        if (icon) icon.classList.remove("fa-spin");
    }
}

// ==============================================================================
// 5. AuthHub Single Sign-On (SSO) Management
// ==============================================================================
async function checkSsoSession() {
    try {
        const url = currentSsoToken
            ? `/api/auth/sso/me?token=${encodeURIComponent(currentSsoToken)}`
            : "/api/auth/sso/me";
        const res = await fetch(url);
        if (!res.ok) {
            updateSsoUI(null);
            return false;
        }
        const data = await res.json();
        if (data.authenticated && data.user) {
            const username = (data.user.username || "").toLowerCase();
            const email = (data.user.email || "").toLowerCase();
            if (username !== "josapratama" && !email.includes("josapratama")) {
                console.warn("SSO user is not josapratama, rejecting session.");
                ssoLogout();
                return false;
            }
            currentSsoUser = data.user;
            currentUserRole = "admin";
            isPinVerified = true;
            if (data.token) {
                currentSsoToken = data.token;
                localStorage.setItem("sso_token", data.token);
            }
            localStorage.setItem("sso_user", JSON.stringify(data.user));
            sessionStorage.setItem("user_role", "admin");
            sessionStorage.setItem("wifi_pin_verified", "true");
            updateSsoUI(data.user);
            applyRoleUI("admin");
            return true;
        } else {
            currentSsoToken = "";
            currentSsoUser = null;
            localStorage.removeItem("sso_token");
            localStorage.removeItem("sso_user");
            sessionStorage.removeItem("user_role");
            sessionStorage.removeItem("wifi_pin_verified");
            updateSsoUI(null);
            return false;
        }
    } catch (e) {
        if (currentSsoUser) {
            updateSsoUI(currentSsoUser);
            return true;
        }
        return false;
    }
}

function updateSsoUI(user) {
    const textStatus = document.getElementById("text-sso-status");
    const iconSso = document.getElementById("icon-sso");
    const ssoUserBadge = document.getElementById("sso-user-badge");
    const ssoUserName = document.getElementById("sso-user-name");

    const gateProfile = document.getElementById("gate-sso-profile");
    const gateLoginBtn = document.getElementById("gate-sso-login-btn");
    const gateDirectForm = document.getElementById("gate-direct-form");
    const gateUserName = document.getElementById("gate-sso-name");
    const gateUserEmail = document.getElementById("gate-sso-email");

    if (user) {
        if (textStatus) textStatus.textContent = user.name || user.username || "Admin SSO";
        if (iconSso) iconSso.className = "fa-solid fa-circle-check text-emerald-400";
        if (ssoUserBadge) ssoUserBadge.classList.remove("hidden");
        if (ssoUserName) ssoUserName.textContent = user.name || user.username;

        if (gateProfile) gateProfile.classList.remove("hidden");
        if (gateLoginBtn) gateLoginBtn.classList.add("hidden");
        if (gateDirectForm) gateDirectForm.classList.add("hidden");
        if (gateUserName) gateUserName.textContent = user.name || user.username;
        if (gateUserEmail) gateUserEmail.textContent = user.email || user.username;
    } else {
        if (textStatus) textStatus.textContent = "Login Admin SSO";
        if (iconSso) iconSso.className = "fa-solid fa-shield-halved text-indigo-400";
        if (ssoUserBadge) ssoUserBadge.classList.add("hidden");

        if (gateProfile) gateProfile.classList.add("hidden");
        if (gateLoginBtn) gateLoginBtn.classList.remove("hidden");
        if (gateDirectForm) gateDirectForm.classList.remove("hidden");
    }
}

function openSsoModal() {
    const modal = document.getElementById("sso-modal");
    if (!modal) return;
    modal.classList.remove("hidden");

    const loggedInView = document.getElementById("sso-logged-in-view");
    const loggedOutView = document.getElementById("sso-logged-out-view");

    if (currentSsoToken && currentSsoUser) {
        if (loggedInView) loggedInView.classList.remove("hidden");
        if (loggedOutView) loggedOutView.classList.add("hidden");
        document.getElementById("sso-modal-name").textContent = currentSsoUser.name || "-";
        document.getElementById("sso-modal-email").textContent = currentSsoUser.email || "-";
        document.getElementById("sso-modal-role").textContent = (currentSsoUser.globalRole || "Admin").toUpperCase();
    } else {
        if (loggedInView) loggedInView.classList.add("hidden");
        if (loggedOutView) loggedOutView.classList.remove("hidden");
    }
}

function closeSsoModal() {
    const modal = document.getElementById("sso-modal");
    if (modal) modal.classList.add("hidden");
}

function loginWithSsoRedirect() {
    const authUrl = "https://auth.josapratama.com/oauth/authorize" +
        "?client_id=ah_client_wificontroller_8f1a2b" +
        "&redirect_uri=https://wifi-controller.josapratama.com/auth/callback" +
        "&response_type=code" +
        "&state=wifictrl_" + Date.now();
    window.location.href = authUrl;
}

async function loginWithCredentials(event) {
    if (event) event.preventDefault();
    const identInput = document.getElementById("sso-input-identifier");
    const passInput = document.getElementById("sso-input-password");
    const totpInput = document.getElementById("sso-input-totp");
    const btnSubmit = document.getElementById("btn-sso-direct-submit");

    const identifier = identInput.value.trim();
    const password = passInput.value;
    const totp = totpInput ? totpInput.value.trim() : "";

    if (!identifier || !password) {
        showToast("Masukkan username/email dan password SSO", "error");
        return;
    }

    if (btnSubmit) {
        btnSubmit.disabled = true;
        btnSubmit.innerHTML = `<i class="fa-solid fa-spinner fa-spin mr-2"></i>Memverifikasi...`;
    }

    try {
        const res = await fetch("/api/auth/sso/direct-login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ identifier, password, totpCode: totp })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal masuk via AuthHub SSO");

        currentSsoToken = data.token;
        currentSsoUser = data.user;
        localStorage.setItem("sso_token", data.token);
        localStorage.setItem("sso_user", JSON.stringify(data.user));

        updateSsoUI(data.user);
        applyRoleUI("admin");
        closeSsoModal();
        unlockDashboard();
        showToast(data.message || "Berhasil masuk sebagai Admin SSO!", "success");
    } catch (e) {
        showToast(e.message, "error");
    } finally {
        if (btnSubmit) {
            btnSubmit.disabled = false;
            btnSubmit.innerHTML = `<span>Masuk Admin SSO</span><i class="fa-solid fa-arrow-right"></i>`;
        }
    }
}

// Direct SSO modal submission alias
async function submitDirectSsoLogin() {
    return loginWithCredentials();
}

// Login Screen Tab Switcher (1-Klik SSO vs Password vs Tukar Voucher)
function switchLoginTab(tab) {
    const ssoView = document.getElementById("view-login-sso");
    const directView = document.getElementById("view-login-direct");
    const voucherView = document.getElementById("view-login-voucher");
    const tabSso = document.getElementById("tab-login-sso");
    const tabDirect = document.getElementById("tab-login-direct");
    const tabVoucher = document.getElementById("tab-login-voucher");

    // Reset all tabs
    [tabSso, tabDirect, tabVoucher].forEach(t => {
        if (t) t.className = "py-2 px-2 rounded-xl transition flex items-center justify-center gap-1.5 text-slate-400 hover:text-slate-200 font-bold";
    });
    if (ssoView) ssoView.classList.add("hidden");
    if (directView) directView.classList.add("hidden");
    if (voucherView) voucherView.classList.add("hidden");

    if (tab === "sso") {
        if (ssoView) ssoView.classList.remove("hidden");
        if (tabSso) tabSso.className = "py-2 px-2 rounded-xl transition flex items-center justify-center gap-1.5 bg-indigo-600 text-white shadow-md shadow-indigo-600/30 font-bold";
    } else if (tab === "direct") {
        if (directView) directView.classList.remove("hidden");
        if (tabDirect) tabDirect.className = "py-2 px-2 rounded-xl transition flex items-center justify-center gap-1.5 bg-indigo-600 text-white shadow-md shadow-indigo-600/30 font-bold";
    } else if (tab === "voucher") {
        if (voucherView) voucherView.classList.remove("hidden");
        if (tabVoucher) tabVoucher.className = "py-2 px-2 rounded-xl transition flex items-center justify-center gap-1.5 bg-amber-600 text-white shadow-md shadow-amber-600/30 font-bold";
        loadPublicDevicesForVoucher();
    }
}

// Guest Public Voucher Redemption Logic
async function loadPublicDevicesForVoucher() {
    const select = document.getElementById("guest-voucher-device");
    if (!select) return;
    try {
        const res = await fetch("/api/public/connected-devices");
        if (res.ok) {
            const devices = await res.json();
            if (!devices || devices.length === 0) {
                select.innerHTML = '<option value="">-- Tidak ada perangkat terdeteksi (Gunakan input IP di bawah) --</option>';
                return;
            }
            select.innerHTML = '<option value="">-- Pilih Perangkat / HP Anda --</option>' +
                devices.map(d => {
                    const groupLabel = d.group === "tamu" ? " [Tamu]" : (d.is_blocked ? " [Diblokir]" : "");
                    return `<option value="${d.mac}">${d.name} (${d.ip || 'No IP'})${groupLabel}</option>`;
                }).join("");
        }
    } catch (e) {
        console.warn("Gagal memuat perangkat:", e);
    }
}

async function redeemGuestVoucherPublic() {
    const code = document.getElementById("guest-voucher-code")?.value?.trim();
    const mac = document.getElementById("guest-voucher-device")?.value?.trim();
    const manualIp = document.getElementById("guest-voucher-ip")?.value?.trim();
    const resBox = document.getElementById("guest-voucher-result");
    const btn = document.getElementById("btn-guest-redeem");

    if (!code) {
        showToast("Ketik kode voucher yang Anda miliki!", "warning");
        return;
    }
    if (!mac && !manualIp) {
        showToast("Pilih perangkat Anda dari dropdown atau masukkan IP HP Anda!", "warning");
        return;
    }

    try {
        if (btn) {
            btn.disabled = true;
            btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Mengaktifkan Akses Wi-Fi...`;
        }

        const res = await fetch("/api/vouchers/redeem", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ code, mac: mac || "", ip: manualIp || "" })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || "Gagal mengaktifkan voucher");

        if (resBox) {
            resBox.classList.remove("hidden");
            resBox.className = "p-3.5 rounded-2xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs space-y-1.5";
            resBox.innerHTML = `
                <div class="flex items-center gap-2 font-bold text-white text-sm">
                    <i class="fa-solid fa-circle-check text-emerald-400"></i>
                    <span>Akses Internet Berhasil Aktif!</span>
                </div>
                <p class="text-[11px] text-slate-300">${data.message || 'Perangkat Anda kini dapat mengakses internet tanpa batasan.'}</p>
                <div class="text-[10px] text-emerald-400/90 font-mono">Kode: <b>${code}</b> &bull; Selamat berselancar!</div>
            `;
        }
        showToast("Internet Aktif! Selamat menikmati koneksi Wi-Fi.", "success");
    } catch (e) {
        if (resBox) {
            resBox.classList.remove("hidden");
            resBox.className = "p-3.5 rounded-2xl bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs space-y-1";
            resBox.innerHTML = `
                <div class="flex items-center gap-2 font-bold text-white">
                    <i class="fa-solid fa-circle-xmark text-rose-400"></i>
                    <span>Gagal Mengaktifkan Voucher</span>
                </div>
                <p class="text-[11px] text-rose-200">${e.message}</p>
            `;
        }
        showToast(e.message, "danger");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = `<i class="fa-solid fa-rocket"></i> Aktifkan Akses Wi-Fi`;
        }
    }
}

// Mobile & Quick Control Hub Drawer
function toggleControlHubDrawer(forceOpen) {
    const drawer = document.getElementById("drawer-control-hub");
    if (!drawer) return;
    const isHidden = drawer.classList.contains("hidden");
    const shouldOpen = forceOpen !== undefined ? forceOpen : isHidden;
    if (shouldOpen) {
        drawer.classList.remove("hidden");
        document.body.style.overflow = "hidden";
    } else {
        drawer.classList.add("hidden");
        document.body.style.overflow = "";
    }
}

// Fullscreen Auth Gate Login Handler (Wajib Login SSO)
async function submitGateLogin() {
    const idEl = document.getElementById("gate-identifier");
    const pwdEl = document.getElementById("gate-password");
    const totpEl = document.getElementById("gate-totp");
    const btn = document.getElementById("btn-gate-submit");

    const identifier = idEl ? idEl.value.trim() : "";
    const password = pwdEl ? pwdEl.value : "";
    const totpCode = totpEl ? totpEl.value.trim() : "";

    if (!identifier || !password) {
        showToast("Masukkan username dan password admin!", "error");
        return;
    }

    if (btn) {
        btn.disabled = true;
        btn.innerHTML = `<i class="fa-solid fa-spinner fa-spin mr-1"></i><span>Memverifikasi SSO...</span>`;
    }

    try {
        const res = await fetch("/api/auth/sso/direct-login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ identifier, password, totpCode })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || data.error || "Login SSO gagal");

        currentSsoToken = data.token;
        currentSsoUser = data.user;
        currentUserRole = "admin";
        isPinVerified = true;

        localStorage.setItem("sso_token", data.token);
        localStorage.setItem("sso_user", JSON.stringify(data.user));
        sessionStorage.setItem("user_role", "admin");
        sessionStorage.setItem("wifi_pin_verified", "true");

        updateSsoUI(data.user);
        applyRoleUI("admin");
        unlockDashboard();
        showToast(`Selamat datang, ${data.user.name}! Terautentikasi sebagai Admin SSO`, "success");
    } catch (err) {
        showToast(err.message, "error");
    } finally {
        if (btn) {
            btn.disabled = false;
            btn.innerHTML = `<i class="fa-solid fa-right-to-bracket mr-1"></i><span>Buka Dashboard</span>`;
        }
    }
}

async function ssoLogout() {
    try {
        if (currentSsoToken) {
            await fetch("/api/auth/sso/logout", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ token: currentSsoToken })
            });
        }
    } catch (e) {}

    currentSsoToken = "";
    currentSsoUser = null;
    localStorage.removeItem("sso_token");
    localStorage.removeItem("sso_user");
    sessionStorage.removeItem("wifi_pin_verified");
    sessionStorage.removeItem("user_role");
    currentUserRole = "family";

    updateSsoUI(null);
    closeSsoModal();
    showToast("Berhasil keluar dari akun Admin SSO", "info");
    showAuthGate();
}

// ==============================================================================
// 6. PIN Security Modal & Action Gatekeeper
// ==============================================================================
function openPinModal() {
    const modal = document.getElementById("pin-modal");
    if (!modal) return;
    modal.classList.remove("hidden");
    document.getElementById("pin-error-msg").classList.add("hidden");
    document.getElementById("input-pin").value = "";
    document.getElementById("input-pin").focus();
}

function closePinModal() {
    const modal = document.getElementById("pin-modal");
    if (modal) modal.classList.add("hidden");
    pendingAction = null;
}

function updatePinBadge() {
    const icon = document.getElementById("icon-lock");
    const text = document.getElementById("text-pin-status");
    if (isPinVerified || currentSsoToken) {
        icon.className = "fa-solid fa-unlock text-emerald-400";
        text.textContent = (currentUserRole === "admin") ? "PIN: Admin" : "PIN: Keluarga";
    } else {
        icon.className = "fa-solid fa-lock text-amber-400";
        text.textContent = "PIN: Terkunci";
    }
}

async function submitPin(event) {
    if (event) event.preventDefault();
    const pin = document.getElementById("input-pin")?.value.trim();
    const errElem = document.getElementById("pin-error-msg");

    if (!pin) {
        if (errElem) {
            errElem.textContent = "Masukkan 4 digit PIN atau masuk melalui AuthHub SSO";
            errElem.classList.remove("hidden");
        }
        return;
    }

    // SSO is the single authority; if valid SSO session exists, authorize action
    if (currentSsoUser || currentUserRole === "admin") {
        currentPin = pin;
        isPinVerified = true;
        sessionStorage.setItem("wifi_pin", pin);
        sessionStorage.setItem("wifi_pin_verified", "true");
        updatePinBadge();
        closePinModal();
        showToast("Otorisasi diverifikasi via Akun Admin SSO!", "success");
        if (pendingAction) {
            const action = pendingAction;
            pendingAction = null;
            action();
        }
        return;
    }

    if (errElem) {
        errElem.textContent = "Autentikasi PIN digantikan oleh AuthHub SSO. Silakan masuk via SSO.";
        errElem.classList.remove("hidden");
    }
    showToast("Silakan login melalui AuthHub SSO untuk otorisasi penuh.", "warning");
}

function executeAction(actionCallback, requiredRole = "admin") {
    if (currentSsoUser || currentUserRole === "admin" || isPinVerified) {
        actionCallback();
        return;
    }
    pendingAction = actionCallback;
    openPinModal();
}

async function changePins(event) {
    if (event) event.preventDefault();
    showToast("Kredensial keamanan dikelola secara terpusat melalui AuthHub SSO.", "info");
    closePinModal();
}

function toggleChangePinFields() {
    const sec = document.getElementById("section-change-pin");
    if (sec) sec.classList.toggle("hidden");
}

function updateGuestCountdowns() {
    document.querySelectorAll("[data-guest-mac]").forEach(badge => {
        const span = badge.querySelector(".guest-time");
        if (!span) return;
        const parts = span.textContent.match(/(\d+)m\s+(\d+)s/);
        if (parts) {
            let m = parseInt(parts[1]);
            let s = parseInt(parts[2]);
            if (s > 0) {
                s--;
            } else if (m > 0) {
                m--;
                s = 59;
            } else {
                badge.remove();
                return;
            }
            span.textContent = `${m}m ${s}s`;
        }
    });
}

// ------------------------------------------------------------------------------
// Step-up re-authentication: when the server answers 403 {code:"stepup_required"}
// for a sensitive action, ask for password (+2FA) once and transparently retry.
// ------------------------------------------------------------------------------
(function installStepUpFetch() {
    const rawFetch = window.fetch.bind(window);
    window.fetch = async function (input, init) {
        const res = await rawFetch(input, init);
        if (res.status !== 403) return res;
        let data = null;
        try { data = await res.clone().json(); } catch (e) { return res; }
        if (!data || !data.detail || data.detail.code !== "stepup_required") return res;
        const password = window.prompt("Aksi sensitif. Masukkan password admin untuk verifikasi ulang:");
        if (!password) return res;
        const totpCode = window.prompt("Kode 2FA (kosongkan bila tidak memakai 2FA):") || "";
        const check = await rawFetch("/api/auth/stepup", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ password, totpCode })
        });
        if (!check.ok) {
            let msg = "Verifikasi ulang gagal";
            try { msg = (await check.json()).detail || msg; } catch (e) { /* keep default */ }
            if (typeof showToast === "function") showToast(msg, "error");
            return res;
        }
        return rawFetch(input, init);
    };
})();

// ------------------------------------------------------------------------------
// Web Push (PWA) enrolment
// ------------------------------------------------------------------------------
function _b64UrlToUint8(b64) {
    const pad = "=".repeat((4 - (b64.length % 4)) % 4);
    const raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, c => c.charCodeAt(0));
}

async function enableWebPush() {
    try {
        if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
            showToast("Browser ini tidak mendukung Web Push", "error");
            return;
        }
        const perm = await Notification.requestPermission();
        if (perm !== "granted") {
            showToast("Izin notifikasi ditolak", "error");
            return;
        }
        const keyRes = await fetch("/api/push/public-key");
        const keyData = await keyRes.json();
        if (!keyRes.ok) throw new Error(keyData.detail || "Web Push belum aktif di server");
        const reg = await navigator.serviceWorker.ready;
        const sub = await reg.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: _b64UrlToUint8(keyData.publicKey)
        });
        const res = await fetch("/api/push/subscribe", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ subscription: sub.toJSON() })
        });
        if (!res.ok) throw new Error((await res.json()).detail || "Gagal mendaftar");
        showToast("Notifikasi Web Push aktif di perangkat ini", "success");
    } catch (e) {
        showToast("Web Push gagal: " + e.message, "error");
    }
}
window.enableWebPush = enableWebPush;
