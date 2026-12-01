// frontend/src/api/routerApi.js
import { apiClient } from './client';

export const routerApi = {
  getStatus: () => apiClient('/api/status'),

  toggleWifi: (enable) => apiClient('/api/wifi/master-toggle', {
    method: 'POST',
    body: JSON.stringify({ enable: Boolean(enable) })
  }),

  toggleWifiBand: (band, enable) => apiClient('/api/wifi/toggle', {
    method: 'POST',
    body: JSON.stringify({ band, enable: Boolean(enable) })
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

  setSpeedLimit: (mac, speed_limit_mbps) => apiClient(`/api/devices/${encodeURIComponent(mac)}/speed-limit`, {
    method: 'POST',
    body: JSON.stringify({ speed_limit_mbps: Number(speed_limit_mbps) || 0 })
  }),

  wakeDevice: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/wake`, {
    method: 'POST',
    body: JSON.stringify({})
  }),

  getDeviceLimits: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/limits`),
  getDeviceRssiHistory: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/rssi-history`),

  setDeviceLimits: (mac, limits) => apiClient(`/api/devices/${encodeURIComponent(mac)}/limits`, {
    method: 'POST',
    body: JSON.stringify(limits)
  }),

  startGuestTimer: (mac, duration_minutes) => apiClient('/api/guest-timer/start', {
    method: 'POST',
    body: JSON.stringify({ mac, duration_minutes: Number(duration_minutes) })
  }),

  cancelGuestTimer: (mac) => apiClient('/api/guest-timer/cancel', {
    method: 'POST',
    body: JSON.stringify({ mac })
  }),

  toggleVipIsolation: (enable) => apiClient('/api/vip-isolation/toggle', {
    method: 'POST',
    body: JSON.stringify(enable !== undefined ? { enable: Boolean(enable) } : {})
  }),

  toggleBoostMode: (enable, mac = '', duration_minutes = 60) => apiClient('/api/mode/boost', {
    method: 'POST',
    body: JSON.stringify({ enable: Boolean(enable), mac, duration_minutes })
  }),

  runSpeedtest: () => apiClient('/api/speedtest/run', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  getSpeedtestHistory: () => apiClient('/api/speedtest/history'),

  getTelemetryHistory: () => apiClient('/api/telemetry/history'),

  steerTo5g: (mac) => apiClient(`/api/devices/${encodeURIComponent(mac)}/steer-5g`, {
    method: 'POST',
    body: JSON.stringify({})
  }),

  getAppActivity: (mac = '') => mac
    ? apiClient(`/api/devices/${encodeURIComponent(mac)}/activity`)
    : apiClient('/api/activity/overview'),

  getLogs: () => apiClient('/api/logs'),

  clearLogs: () => apiClient('/api/logs/clear', {
    method: 'POST',
    body: JSON.stringify({})
  })
};
