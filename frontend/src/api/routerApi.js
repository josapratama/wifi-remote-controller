// frontend/src/api/routerApi.js
import { apiClient } from './client';

export const routerApi = {
  getStatus: () => apiClient('/api/status'),
  
  toggleWifi: (enable) => apiClient('/api/wifi/master-toggle', {
    method: 'POST',
    body: JSON.stringify({ enabled: enable })
  }),
  
  blockDevice: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/block`, {
    method: 'POST',
    body: JSON.stringify({})
  }),
  
  unblockDevice: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/unblock`, {
    method: 'POST',
    body: JSON.stringify({})
  }),
  
  rebootRouter: () => apiClient('/api/router/reboot', {
    method: 'POST',
    body: JSON.stringify({})
  }),
  
  updateDeviceMeta: (mac, metadata) => apiClient(`/api/devices/${encodeURIComponent(mac)}/edit`, {
    method: 'POST',
    body: JSON.stringify(metadata)
  }),
  
  setSpeedLimit: (mac, limit_kbps) => apiClient(`/api/devices/${encodeURIComponent(mac)}/speed-limit`, {
    method: 'POST',
    body: JSON.stringify({ speed_limit_kbps: limit_kbps, limit_kbps })
  }),

  runSpeedtest: () => apiClient('/api/speedtest/run', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  getSpeedtestHistory: () => apiClient('/api/speedtest/history'),

  steerTo5g: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/steer-5g`, {
    method: 'POST',
    body: JSON.stringify({})
  }),

  getAppActivity: (mac = '') => mac
    ? apiClient(`/api/devices/${encodeURIComponent(mac)}/activity`)
    : apiClient('/api/activity/overview')
};
