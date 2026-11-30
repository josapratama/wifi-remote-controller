// frontend/src/api/ispApi.js
import { apiClient } from './client';

export const ispApi = {
  getStatus: () => apiClient('/api/isp/status'),

  setMode: (mode) => apiClient('/api/isp/mode', {
    method: 'POST',
    body: JSON.stringify({ mode })
  }),

  starlinkStow: () => apiClient('/api/starlink/stow', {
    method: 'POST'
  }),

  starlinkUnstow: () => apiClient('/api/starlink/unstow', {
    method: 'POST'
  }),

  starlinkReboot: () => apiClient('/api/starlink/reboot', {
    method: 'POST'
  })
};
