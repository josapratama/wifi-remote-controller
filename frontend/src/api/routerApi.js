// frontend/src/api/routerApi.js
import { apiClient } from './client';

export const routerApi = {
  getStatus: () => apiClient('/api/router/status'),
  
  toggleWifi: (enable) => apiClient('/api/router/wifi', {
    method: 'POST',
    body: JSON.stringify({ enable })
  }),
  
  blockDevice: (mac) => apiClient('/api/router/devices/block', {
    method: 'POST',
    body: JSON.stringify({ mac })
  }),
  
  unblockDevice: (mac) => apiClient('/api/router/devices/unblock', {
    method: 'POST',
    body: JSON.stringify({ mac })
  }),
  
  rebootRouter: () => apiClient('/api/router/reboot', {
    method: 'POST'
  }),
  
  updateDeviceMeta: (mac, metadata) => apiClient(`/api/devices/${encodeURIComponent(mac)}/metadata`, {
    method: 'POST',
    body: JSON.stringify(metadata)
  }),
  
  setSpeedLimit: (mac, limit_kbps) => apiClient('/api/router/devices/limit', {
    method: 'POST',
    body: JSON.stringify({ mac, limit_kbps })
  }),

  runSpeedtest: () => apiClient('/api/router/speedtest/run', {
    method: 'POST'
  }),

  getAppActivity: (mac = '') => apiClient(`/api/agent/app-activity?mac=${encodeURIComponent(mac)}`)
};
