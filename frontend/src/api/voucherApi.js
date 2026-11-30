// frontend/src/api/voucherApi.js
import { apiClient } from './client';

export const voucherApi = {
  getVouchers: () => apiClient('/api/vouchers'),

  generateVouchers: (duration_minutes, count = 1) => apiClient('/api/vouchers/generate', {
    method: 'POST',
    body: JSON.stringify({ duration_minutes, count })
  }),

  redeemVoucher: (code, mac = '', ip = '') => apiClient('/api/vouchers/redeem', {
    method: 'POST',
    body: JSON.stringify({ code, mac, ip })
  }),

  deleteVoucher: (code) => apiClient(`/api/vouchers/${encodeURIComponent(code)}`, {
    method: 'DELETE'
  }),

  getPublicDevices: () => apiClient('/api/public/connected-devices')
};
