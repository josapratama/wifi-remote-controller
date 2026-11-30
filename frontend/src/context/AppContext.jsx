// frontend/src/context/AppContext.jsx
import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';
import { useWebSocket } from '../hooks/useWebSocket';
import { useToast } from '../hooks/useToast';
import { routerApi } from '../api/routerApi';
import { ispApi } from '../api/ispApi';
import { getAuthTokens, setSsoToken } from '../api/client';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const { toasts, showToast, removeToast } = useToast();
  
  // Core Router & Agent State
  const [routerData, setRouterData] = useState({
    agent_online: false,
    wifi_enabled: true,
    devices: [],
    isp_mode: 'indihome',
    starlink: null,
    gpon: null,
    latency: null,
    speedtest: null,
    lan_ports: [],
    stats: {
      connected_count: 0,
      blocked_count: 0,
      wifi_24g_active: true,
      wifi_5g_active: true
    }
  });

  const [isLoading, setIsLoading] = useState(true);
  const [activeModal, setActiveModal] = useState(null); // 'starlink' | 'voucher' | 'deviceDetail' | 'speedtest' | 'tracker' | 'stepup'
  const [selectedDevice, setSelectedDevice] = useState(null);
  const [isAuthenticated, setIsAuthenticated] = useState(true);
  const [stepUpAction, setStepUpAction] = useState(null);

  // Parse WebSocket messages from /ws/browser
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

  const { isConnected: isWsConnected, send: sendWs } = useWebSocket(handleWsMessage);

  // Fetch initial data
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
        console.warn('Initial fetch error:', err.message);
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshData();
  }, [refreshData]);

  // Provider mode switcher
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

  // Device blocking & unblocking
  const toggleBlockDevice = useCallback(async (mac, currentBlocked) => {
    try {
      if (currentBlocked) {
        showToast(`Membuka blokir perangkat ${mac}...`, 'info');
        await routerApi.unblockDevice(mac);
        showToast(`Blokir perangkat ${mac} berhasil dibuka!`, 'emerald');
      } else {
        showToast(`Memblokir perangkat ${mac}...`, 'warning');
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
    isAuthenticated,
    setIsAuthenticated,
    stepUpAction,
    setStepUpAction,
    refreshData,
    changeIspMode,
    toggleBlockDevice,
    toggleAllWifi
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export const useApp = () => {
  const context = useContext(AppContext);
  if (!context) throw new Error('useApp must be used within an AppProvider');
  return context;
};
