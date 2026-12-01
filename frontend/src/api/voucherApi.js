// frontend/src/api/voucherApi.js
import { apiClient } from './client';

export const voucherApi = {
  getVouchers: () => apiClient('/api/vouchers'),

  generateVouchers: (duration_minutes, count = 1) => apiClient('/api/vouchers/create', {
    method: 'POST',
    body: JSON.stringify({ duration_minutes: Number(duration_minutes), count: Number(count) })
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
