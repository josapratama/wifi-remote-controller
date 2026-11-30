// frontend/src/utils/formatters.js

export function formatMac(mac) {
  if (!mac) return '--:--:--:--:--:--';
  return String(mac).toUpperCase().trim();
}

export function formatBytes(bytes, decimals = 1) {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024;
  const dm = decimals < 0 ? 0 : decimals;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(dm))} ${sizes[i]}`;
}

export function formatSpeed(mbps) {
  if (mbps === undefined || mbps === null) return '0 Mbps';
  return `${Number(mbps).toFixed(1)} Mbps`;
}

export function formatDuration(minutes) {
  if (!minutes) return '0m';
  if (minutes < 60) return `${minutes} Menit`;
  const hours = Math.floor(minutes / 60);
  const remainingMins = minutes % 60;
  return remainingMins > 0 ? `${hours}j ${remainingMins}m` : `${hours} Jam`;
}

export function getSignalStrength(rssi) {
  const val = parseInt(rssi, 10);
  if (isNaN(val) || val === 0) return { label: 'Bagus', bars: 3, color: 'text-emerald-400' };
  if (val >= -50) return { label: 'Sangat Kuat', bars: 4, color: 'text-emerald-400' };
  if (val >= -65) return { label: 'Kuat', bars: 3, color: 'text-sky-400' };
  if (val >= -75) return { label: 'Cukup', bars: 2, color: 'text-amber-400' };
  return { label: 'Lemah', bars: 1, color: 'text-rose-400' };
}
