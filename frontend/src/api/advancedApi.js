// frontend/src/api/advancedApi.js
import { apiClient } from './client';

export const advancedApi = {
  // Wi-Fi Configuration (SSID & Password)
  setWifiConfig: (config) => apiClient('/api/wifi/config', {
    method: 'POST',
    body: JSON.stringify(config)
  }),

  // Channel Analysis & Scan
  getChannelAnalysis: () => apiClient('/api/wifi/channel-analysis'),
  scanChannels: () => apiClient('/api/wifi/channel-scan', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  // Rogue AP & Threats
  scanRogueAps: () => apiClient('/api/security/scan-rogue', {
    method: 'POST',
    body: JSON.stringify({})
  }).catch(() => ({ aps: [] })),

  // Schedules (Auto On/Off Wi-Fi)
  getSchedules: () => apiClient('/api/schedules'),
  addSchedule: (schedule) => apiClient('/api/schedules/add', {
    method: 'POST',
    body: JSON.stringify(schedule)
  }),
  deleteSchedule: (scheduleId) => apiClient(`/api/schedules/${encodeURIComponent(scheduleId)}`, {
    method: 'DELETE'
  }),
  toggleSchedule: (scheduleId, enabled) => apiClient(`/api/schedules/${encodeURIComponent(scheduleId)}/toggle`, {
    method: 'POST',
    body: JSON.stringify({ enabled })
  }),

  // Notifications (Telegram & Webhook)
  getTelegramConfig: () => apiClient('/api/telegram/config'),
  saveTelegramConfig: (cfg) => apiClient('/api/telegram/save', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),
  testTelegram: () => apiClient('/api/telegram/test-alert', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  getWebhookConfig: () => apiClient('/api/settings/webhooks'),
  saveWebhookConfig: (cfg) => apiClient('/api/settings/webhooks/save', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),
  testWebhook: () => apiClient('/api/settings/webhooks/test', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  // Eco Mode & LED Indicator
  getLedStatus: () => apiClient('/api/router/led-indicator'),
  setLedStatus: (enable) => apiClient('/api/router/led-indicator', {
    method: 'POST',
    body: JSON.stringify({ enabled: Boolean(enable) })
  }),

  // Advanced Router Features
  getPortMappings: () => apiClient('/api/router/port-mappings'),
  addPortMapping: (mapping) => apiClient('/api/router/port-mappings', {
    method: 'POST',
    body: JSON.stringify(mapping)
  }),
  deletePortMapping: (domain) => apiClient(`/api/router/port-mappings?domain=${encodeURIComponent(domain)}`, {
    method: 'DELETE'
  }),

  getDmz: () => apiClient('/api/router/dmz'),
  setDmz: (dmz) => apiClient('/api/router/dmz', {
    method: 'POST',
    body: JSON.stringify(dmz)
  }),

  getDhcpStatic: () => apiClient('/api/router/dhcp-static'),
  addDhcpStatic: (entry) => apiClient('/api/router/dhcp-static', {
    method: 'POST',
    body: JSON.stringify(entry)
  }),
  deleteDhcpStatic: (domain) => apiClient(`/api/router/dhcp-static?domain=${encodeURIComponent(domain)}`, {
    method: 'DELETE'
  }),

  getOntAuth: () => apiClient('/api/router/ont-auth'),
  setOntAuth: (payload) => apiClient('/api/router/ont-auth', {
    method: 'POST',
    body: JSON.stringify(payload)
  }),

  // FUP Management
  getFupStatus: () => apiClient('/api/fup/status'),
  setFupLimit: (limitGb) => apiClient('/api/fup/config', {
    method: 'POST',
    body: JSON.stringify({ monthly_limit_gb: Number(limitGb) })
  })
};
