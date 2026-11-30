// frontend/src/context/AppContext.jsx
import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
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
    lan_ports: []
  });

  const [isLoading, setIsLoading] = useState(false);
  const [activeModal, setActiveModal] = useState(null);
  const [selectedDevice, setSelectedDevice] = useState(null);
  const [pendingStepUp, setPendingStepUp] = useState(null);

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
    } else if (msg.type === 'notification' && msg.text) {
      showToast(msg.text, msg.level || 'info');
    }
  }, [showToast]);

  const { isConnected: isWsConnected } = useWebSocket(handleWsMessage, null, isAuthenticated);

  // Fetch /api/status from backend
  const refreshData = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await routerApi.getStatus();
      if (data && data.ok !== false) {
        setRouterData((prev) => ({
          ...prev,
          ...data,
          agent_online: data.agent_online !== undefined ? data.agent_online : true
        }));
      }
    } catch (err) {
      if (err.status === 401) {
        setIsAuthenticated(false);
      } else {
        console.warn('Status fetch error:', err.message);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  // Initial check on mount
  useEffect(() => {
    const handleUnauthorized = () => {
      setIsAuthenticated(false);
      setCurrentUser(null);
    };
    window.addEventListener('auth_unauthorized', handleUnauthorized);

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

  // Master Wi-Fi toggle
  const toggleAllWifi = useCallback(async () => {
    const nextState = !routerData.wifi_enabled;
    const actionLabel = nextState ? 'Mengaktifkan' : 'Mematikan';
    if (!window.confirm(`${actionLabel} semua Wi-Fi rumah sekarang?`)) return;

    try {
      showToast(`${actionLabel} Wi-Fi modem...`, 'info');
      await routerApi.toggleWifi(nextState);
      showToast(`Semua Wi-Fi berhasil ${nextState ? 'diaktifkan' : 'dimatikan'}!`, nextState ? 'emerald' : 'amber');
      setRouterData((prev) => ({ ...prev, wifi_enabled: nextState }));
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  }, [routerData.wifi_enabled, showToast, refreshData]);

  // Logout handler
  const handleLogout = useCallback(async () => {
    if (!window.confirm('Keluar dari sesi administrator?')) return;
    try {
      await authApi.logout();
    } finally {
      setIsAuthenticated(false);
      setCurrentUser(null);
      showToast('Berhasil keluar.', 'info');
    }
  }, [showToast]);

  const value = {
    routerData,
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
    isAuthenticated,
    setIsAuthenticated,
    currentUser,
    isCheckingAuth,
    refreshData,
    changeIspMode,
    toggleBlockDevice,
    toggleAllWifi,
    handleLogout
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within an AppProvider');
  return context;
};
