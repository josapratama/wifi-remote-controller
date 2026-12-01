// frontend/src/context/AppContext.jsx
import React, { createContext, useContext, useState, useEffect, useCallback, useRef } from 'react';
import { useWebSocket } from '../hooks/useWebSocket';
import { useToast } from '../hooks/useToast';
import { routerApi } from '../api/routerApi';
import { ispApi } from '../api/ispApi';
import { authApi } from '../api/client';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const { toasts, showToast, removeToast } = useToast();

  // Auth state
  const [isAuthenticated, setIsAuthenticated] = useState(false);
  const [currentUser, setCurrentUser] = useState(null);
  const [isCheckingAuth, setIsCheckingAuth] = useState(true);

  // Core Router & Agent State (Real-time live telemetry from HG8145V5 & Pi)
  const [routerData, setRouterData] = useState({
    agent_online: false,
    devices: [],
    blocked_count: 0,
    wifi_2g: null,
    wifi_5g: null,
    isp_mode: 'indihome',
    starlink: null,
    optical_info: null,
    network_health: null,
    speedtest: null,
    lan_ports: [],
    vip_isolation: false,
    boost_mode: { active: false, target_mac: '', remaining_sec: 0 }
  });

  const [isLoading, setIsLoading] = useState(false);
  const [activeModal, setActiveModal] = useState(null);
  const [selectedDevice, setSelectedDevice] = useState(null);
  const [pendingStepUp, setPendingStepUp] = useState(null);
  const [deviceSpeedHistory, setDeviceSpeedHistory] = useState({});

  const recordSpeedSamples = useCallback((devicesList) => {
    if (!Array.isArray(devicesList) || devicesList.length === 0) return;
    setDeviceSpeedHistory((prev) => {
      const next = { ...prev };
      for (const d of devicesList) {
        const mac = String(d.mac || '').toUpperCase();
        if (!mac) continue;
        const val = Number(d.speed_kbps || 0);
        const arr = next[mac] ? [...next[mac], val] : [val];
        next[mac] = arr.slice(-12);
      }
      return next;
    });
  }, []);

  // Global Confirm Dialog
  const [confirmState, setConfirmState] = useState(null);
  const confirmResolverRef = useRef(null);

  const confirmAction = useCallback((options) => {
    return new Promise((resolve) => {
      confirmResolverRef.current = resolve;
      setConfirmState(typeof options === 'string' ? { message: options } : options);
    });
  }, []);

  const resolveConfirm = useCallback((result) => {
    setConfirmState(null);
    if (confirmResolverRef.current) {
      confirmResolverRef.current(result);
      confirmResolverRef.current = null;
    }
  }, []);

  const requireStepUp = useCallback((actionFn) => {
    setPendingStepUp(() => actionFn);
    setActiveModal('stepUp');
  }, []);

  // WebSocket message receiver
  const handleWsMessage = useCallback((msg) => {
    if (msg.type === 'status_update' && msg.data) {
      setRouterData((prev) => ({
        ...prev,
        ...msg.data,
        agent_online: msg.data.agent_online !== undefined ? msg.data.agent_online : prev.agent_online
      }));
      if (Array.isArray(msg.data.devices)) {
        recordSpeedSamples(msg.data.devices);
      }
    } else if (msg.type === 'notification' && msg.text) {
      showToast(msg.text, msg.level || 'info');
    }
  }, [showToast, recordSpeedSamples]);

  const { isConnected: isWsConnected } = useWebSocket(handleWsMessage, null, isAuthenticated);

  // Fetch /api/status from backend
  const refreshData = useCallback(async (silent = false) => {
    if (!silent) setIsLoading(true);
    try {
      const data = await routerApi.getStatus();
      if (data && data.ok !== false) {
        setRouterData((prev) => ({
          ...prev,
          ...data,
          agent_online: data.agent_online !== undefined ? data.agent_online : true
        }));
        if (Array.isArray(data.devices)) {
          recordSpeedSamples(data.devices);
        }
      }
    } catch (err) {
      if (err.status === 401) {
        setIsAuthenticated(false);
      } else {
        console.warn('Status fetch error:', err.message);
      }
    } finally {
      if (!silent) setIsLoading(false);
    }
  }, [recordSpeedSamples]);

  // Automatic HTTP polling fallback when WebSocket is disconnected
  useEffect(() => {
    if (!isAuthenticated || isWsConnected) return undefined;
    const timer = setInterval(() => {
      refreshData(true);
    }, 6000);
    return () => clearInterval(timer);
  }, [isAuthenticated, isWsConnected, refreshData]);

  // Initial check & global auth/step-up listeners
  useEffect(() => {
    const handleUnauthorized = () => {
      setIsAuthenticated(false);
      setCurrentUser(null);
    };
    const handleStepUpRequired = () => {
      setActiveModal('stepUp');
    };
    window.addEventListener('auth_unauthorized', handleUnauthorized);
    window.addEventListener('stepup_required', handleStepUpRequired);

    const initAuth = async () => {
      try {
        const me = await authApi.checkMe();
        if (me && me.authenticated) {
          setIsAuthenticated(true);
          setCurrentUser(me.user || null);
          refreshData();
        } else {
          setIsAuthenticated(false);
        }
      } catch (err) {
        setIsAuthenticated(false);
      } finally {
        setIsCheckingAuth(false);
      }
    };
    initAuth();

    return () => {
      window.removeEventListener('auth_unauthorized', handleUnauthorized);
      window.removeEventListener('stepup_required', handleStepUpRequired);
    };
  }, [refreshData]);

  // Provider switcher
  const changeIspMode = useCallback(async (mode) => {
    try {
      showToast(`Mengalihkan provider ke ${mode.toUpperCase()}...`, 'info');
      const res = await ispApi.setMode(mode);
      showToast(res.message || `Provider diubah ke ${mode.toUpperCase()}`, 'success');
      setRouterData((prev) => ({ ...prev, isp_mode: mode }));
      refreshData();
    } catch (err) {
      showToast(`Gagal ganti mode: ${err.message}`, 'rose');
    }
  }, [showToast, refreshData]);

  // Block/unblock toggle
  const toggleBlockDevice = useCallback(async (mac, currentBlocked) => {
    try {
      if (currentBlocked) {
        showToast(`Membuka blokir ${mac}...`, 'info');
        await routerApi.unblockDevice(mac);
        showToast(`Blokir ${mac} berhasil dibuka!`, 'emerald');
      } else {
        showToast(`Memblokir ${mac}...`, 'warning');
        await routerApi.blockDevice(mac);
        showToast(`Perangkat ${mac} berhasil diblokir!`, 'rose');
      }
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  }, [showToast, refreshData]);

  // Master Wi-Fi toggle (computes real state from wifi_2g & wifi_5g)
  const toggleAllWifi = useCallback(async () => {
    const wifi24Active = routerData?.wifi_2g?.enabled ?? true;
    const wifi5Active = routerData?.wifi_5g?.enabled ?? true;
    const isCurrentlyOn = wifi24Active || wifi5Active;
    const nextState = !isCurrentlyOn;
    const actionLabel = nextState ? 'Menyalakan' : 'Mematikan';

    const ok = await confirmAction({
      title: nextState ? 'Nyalakan Semua Wi-Fi?' : 'Matikan Semua Wi-Fi?',
      message: nextState
        ? 'Seluruh frekuensi Wi-Fi 2.4 GHz & 5 GHz pada modem Huawei akan dinyalakan kembali.'
        : 'Seluruh perangkat nirkabel (2.4 GHz & 5 GHz) akan terputus seketika dari modem.',
      confirmText: nextState ? 'Ya, Nyalakan' : 'Ya, Matikan',
      variant: nextState ? 'success' : 'danger'
    });
    if (!ok) return;

    try {
      showToast(`${actionLabel} semua Wi-Fi modem...`, 'info');
      await routerApi.toggleWifi(nextState);
      showToast(`Semua Wi-Fi berhasil ${nextState ? 'dinyalakan' : 'dimatikan'}!`, nextState ? 'emerald' : 'amber');
      setRouterData((prev) => ({
        ...prev,
        wifi_2g: prev.wifi_2g ? { ...prev.wifi_2g, enabled: nextState } : { enabled: nextState },
        wifi_5g: prev.wifi_5g ? { ...prev.wifi_5g, enabled: nextState } : { enabled: nextState }
      }));
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  }, [routerData?.wifi_2g?.enabled, routerData?.wifi_5g?.enabled, confirmAction, showToast, refreshData]);

  // Individual 2.4G / 5G band toggle
  const toggleWifiBand = useCallback(async (band) => {
    const is2g = band === '2g';
    const current = is2g ? (routerData?.wifi_2g?.enabled ?? true) : (routerData?.wifi_5g?.enabled ?? true);
    const nextState = !current;
    const label = is2g ? 'Wi-Fi 2.4 GHz' : 'Wi-Fi 5 GHz';

    const ok = await confirmAction({
      title: `${nextState ? 'Nyalakan' : 'Matikan'} ${label}?`,
      message: nextState
        ? `Frekuensi ${label} akan diaktifkan kembali.`
        : `Perangkat yang terhubung pada pita ${label} akan terputus.`,
      confirmText: nextState ? 'Nyalakan' : 'Matikan',
      variant: nextState ? 'success' : 'warning'
    });
    if (!ok) return;

    try {
      showToast(`${nextState ? 'Menyalakan' : 'Mematikan'} ${label}...`, 'info');
      await routerApi.toggleWifiBand(band, nextState);
      showToast(`${label} berhasil ${nextState ? 'dinyalakan' : 'dimatikan'}!`, nextState ? 'emerald' : 'amber');
      setRouterData((prev) => ({
        ...prev,
        [is2g ? 'wifi_2g' : 'wifi_5g']: {
          ...(prev[is2g ? 'wifi_2g' : 'wifi_5g'] || {}),
          enabled: nextState
        }
      }));
      refreshData();
    } catch (err) {
      showToast(`Gagal mengubah ${label}: ${err.message}`, 'rose');
    }
  }, [routerData?.wifi_2g?.enabled, routerData?.wifi_5g?.enabled, confirmAction, showToast, refreshData]);

  // VIP Isolation toggle
  const toggleVipIsolation = useCallback(async () => {
    const current = Boolean(routerData?.vip_isolation);
    const next = !current;
    const ok = await confirmAction({
      title: next ? 'Aktifkan Isolasi VIP Keluarga?' : 'Nonaktifkan Isolasi VIP?',
      message: next
        ? 'Perangkat selain grup "Keluarga" akan diblokir sementara agar bandwidth penuh untuk keluarga.'
        : 'Semua perangkat yang terisolasi oleh mode VIP akan dibuka blokirnya kembali.',
      confirmText: next ? 'Aktifkan VIP' : 'Nonaktifkan',
      variant: next ? 'warning' : 'info'
    });
    if (!ok) return;

    try {
      showToast(`${next ? 'Mengaktifkan' : 'Menonaktifkan'} Mode VIP Keluarga...`, 'info');
      const res = await routerApi.toggleVipIsolation(next);
      showToast(res.message || 'Status VIP diperbarui!', 'success');
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  }, [routerData?.vip_isolation, confirmAction, showToast, refreshData]);

  // Boost Mode toggle
  const toggleBoostMode = useCallback(async (enable, mac = '', durationMinutes = 60) => {
    try {
      showToast(enable ? 'Mengaktifkan Gaming / Work Boost Mode...' : 'Menonaktifkan Boost Mode...', 'info');
      await routerApi.toggleBoostMode(enable, mac, durationMinutes);
      showToast(enable ? 'Boost Mode aktif! Latensi diprioritaskan.' : 'Boost Mode dinonaktifkan.', enable ? 'emerald' : 'info');
      refreshData();
    } catch (err) {
      showToast(`Gagal Boost Mode: ${err.message}`, 'rose');
    }
  }, [showToast, refreshData]);

  // Logout handler
  const handleLogout = useCallback(async () => {
    const ok = await confirmAction({
      title: 'Keluar dari Sesi Admin?',
      message: 'Anda akan keluar dari dashboard dan perlu login kembali melalui AuthHub SSO.',
      confirmText: 'Keluar',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      await authApi.logout();
    } finally {
      setIsAuthenticated(false);
      setCurrentUser(null);
      showToast('Berhasil keluar.', 'info');
    }
  }, [confirmAction, showToast]);

  const value = {
    routerData,
    deviceSpeedHistory,
    isLoading,
    isWsConnected,
    toasts,
    showToast,
    removeToast,
    activeModal,
    setActiveModal,
    selectedDevice,
    setSelectedDevice,
    pendingStepUp,
    setPendingStepUp,
    requireStepUp,
    confirmState,
    confirmAction,
    resolveConfirm,
    isAuthenticated,
    setIsAuthenticated,
    currentUser,
    setCurrentUser,
    isCheckingAuth,
    refreshData,
    changeIspMode,
    toggleBlockDevice,
    toggleAllWifi,
    toggleWifiBand,
    toggleVipIsolation,
    toggleBoostMode,
    handleLogout
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
