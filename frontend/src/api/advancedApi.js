// frontend/src/api/advancedApi.js
import { apiClient } from './client';

export const advancedApi = {
  // Wi-Fi Configuration (SSID, Password & TX Power)
  setWifiConfig: (config) => apiClient('/api/wifi/config', {
    method: 'POST',
    body: JSON.stringify(config)
  }),
  getTxPower: () => apiClient('/api/wifi/tx-power'),
  setTxPower: (band, power) => apiClient('/api/wifi/tx-power', {
    method: 'POST',
    body: JSON.stringify({ band, power: Number(power) })
  }),

  // Channel Analysis & Scan
  getChannelAnalysis: () => apiClient('/api/wifi/channel-analysis'),
  scanChannels: () => apiClient('/api/wifi/channel-scan', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  // Rogue AP & Security Threats
  scanRogueAps: () => apiClient('/api/security/scan-rogue', {
    method: 'POST',
    body: JSON.stringify({})
  }),
  getThreatLogs: () => apiClient('/api/security/threats'),
  dismissThreat: (id) => apiClient('/api/security/threats/dismiss', {
    method: 'POST',
    body: JSON.stringify({ id })
  }),

  // Bedtime Parental Schedules (Per-Device)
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

  // Notifications (Telegram, Discord, Voice, Digest & Web Push)
  getTelegramConfig: () => apiClient('/api/telegram/config'),
  saveTelegramConfig: (cfg) => apiClient('/api/telegram/save', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),
  testTelegram: () => apiClient('/api/telegram/test-alert', {
    method: 'POST',
    body: JSON.stringify({})
  }),
  testVoice: () => apiClient('/api/telegram/test-voice', {
    method: 'POST',
    body: JSON.stringify({})
  }),
  testWeeklyDigest: () => apiClient('/api/reports/weekly-digest/test', {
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

  getPushPublicKey: () => apiClient('/api/push/public-key'),
  subscribePush: (subscription) => apiClient('/api/push/subscribe', {
    method: 'POST',
    body: JSON.stringify({ subscription })
  }),
  unsubscribePush: (endpoint) => apiClient('/api/push/unsubscribe', {
    method: 'POST',
    body: JSON.stringify({ endpoint })
  }),
  testPush: () => apiClient('/api/push/test', {
    method: 'POST',
    body: JSON.stringify({})
  }),

  // Eco Night Mode & LED Indicator
  getEcoMode: () => apiClient('/api/eco-mode'),
  saveEcoMode: (cfg) => apiClient('/api/eco-mode/save', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),
  getLedStatus: () => apiClient('/api/router/led-indicator'),
  setLedStatus: (enable) => apiClient('/api/router/led-indicator', {
    method: 'POST',
    body: JSON.stringify({ enabled: Boolean(enable) })
  }),

  // DNS Filter (AdBlock) & Local DNS (.home)
  getDnsFilter: () => apiClient('/api/dns-filter'),
  saveDnsFilter: (cfg) => apiClient('/api/dns-filter/save', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),
  getLocalDnsRecords: () => apiClient('/api/dns/local-records'),
  saveLocalDnsRecord: (record) => apiClient('/api/dns/local-records/save', {
    method: 'POST',
    body: JSON.stringify(record)
  }),
  deleteLocalDnsRecord: (recordId) => apiClient(`/api/dns/local-records/${encodeURIComponent(recordId)}`, {
    method: 'DELETE'
  }),

  // Advanced Router Features (WAN, Port Mapping, DMZ, Static DHCP, Auto-DNS, ONT)
  getWanInfo: () => apiClient('/api/router/wan-info'),
  setDhcpAutoDns: () => apiClient('/api/router/dhcp-dns/auto-route', {
    method: 'POST',
    body: JSON.stringify({})
  }),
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
  }),

  // Topology & AI Copilot
  getTopology: () => apiClient('/api/network/topology'),
  chatCopilot: (message) => apiClient('/api/copilot/chat', {
    method: 'POST',
    body: JSON.stringify({ message })
  }),

  // System Backup & Restore
  getBackupFull: () => apiClient('/api/system/backup-full'),
  restoreBackupFull: (backupPayload) => apiClient('/api/system/restore-full', {
    method: 'POST',
    body: JSON.stringify(backupPayload)
  }),

  // Smart Auto-Quarantine, Hybrid Auto-Failover & Uptime Incidents
  getQuarantine: () => apiClient('/api/security/quarantine'),
  setQuarantine: (enabled) => apiClient('/api/security/quarantine', {
    method: 'POST',
    body: JSON.stringify({ enabled: Boolean(enabled) })
  }),
  approveQuarantine: (mac) => apiClient('/api/security/quarantine/approve', {
    method: 'POST',
    body: JSON.stringify({ mac })
  }),
  getIncidents: () => apiClient('/api/incidents'),
  clearIncidents: () => apiClient('/api/incidents/clear', {
    method: 'POST',
    body: JSON.stringify({})
  }),
  getFailoverConfig: () => apiClient('/api/isp/failover-config'),
  setFailoverConfig: (cfg) => apiClient('/api/isp/failover-config', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),

  // Scheduled Speedtest, System Metrics & Admin IP Allowlist
  getSpeedtestSchedule: () => apiClient('/api/speedtest/schedule'),
  setSpeedtestSchedule: (cfg) => apiClient('/api/speedtest/schedule', {
    method: 'POST',
    body: JSON.stringify(cfg)
  }),
  getSystemMetrics: () => apiClient('/api/system/metrics'),
  runSystemHealthCheck: () => apiClient('/api/system/health-check', {
    method: 'POST',
    body: JSON.stringify({})
  }),
  getIpAllowlist: () => apiClient('/api/security/ip-allowlist'),
  setIpAllowlist: (cfg) => apiClient('/api/security/ip-allowlist', {
    method: 'POST',
    body: JSON.stringify(cfg)
  })
};
