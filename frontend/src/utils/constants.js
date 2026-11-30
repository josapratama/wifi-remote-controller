// frontend/src/utils/constants.js

export const ISP_MODES = {
  INDIHOME: 'indihome',
  STARLINK: 'starlink',
  HYBRID: 'hybrid'
};

export const DEVICE_GROUPS = [
  { id: 'all', label: 'Semua', color: 'slate' },
  { id: 'keluarga', label: 'Keluarga', color: 'sky' },
  { id: 'iot', label: 'IoT / Smart Home', color: 'emerald' },
  { id: 'tamu', label: 'Tamu', color: 'amber' },
  { id: 'blocked', label: 'Diblokir', color: 'rose' }
];

export const VOUCHER_DURATIONS = [
  { value: 60, label: '1 Jam' },
  { value: 120, label: '2 Jam (Rekomendasi)' },
  { value: 360, label: '6 Jam' },
  { value: 1440, label: '24 Jam (1 Hari)' }
];
