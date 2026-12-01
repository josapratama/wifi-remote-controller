// frontend/src/components/modals/QrCodeModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { QrCode, Copy, Eye, EyeOff, Wifi, Printer } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';

export function QrCodeModal() {
  const { activeModal, setActiveModal, showToast, routerData } = useApp();
  const [band, setBand] = useState('2g'); // '2g' | '5g'
  const [ssid, setSsid] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  useEffect(() => {
    if (activeModal === 'qrTamu') {
      const target = band === '5g' ? routerData?.wifi_5g : routerData?.wifi_2g;
      setSsid(target?.ssid || routerData?.wifi_2g?.ssid || routerData?.wifi_5g?.ssid || '');
      const rawPass = target?.password || '';
      setPassword(rawPass && !rawPass.includes('•') ? rawPass : '');
    }
  }, [activeModal, band, routerData]);

  const escapedSsid = ssid.replace(/([\\;,:"])/g, '\\$1');
  const escapedPass = password.replace(/([\\;,:"])/g, '\\$1');
  const qrValue = password
    ? `WIFI:S:${escapedSsid};T:WPA;P:${escapedPass};;`
    : `WIFI:S:${escapedSsid};T:nopass;;`;

  const handleCopy = (text, label) => {
    if (!text) return;
    navigator.clipboard.writeText(text);
    showToast(`${label} disalin!`, 'success');
  };

  return (
    <Modal
      isOpen={activeModal === 'qrTamu'}
      onClose={() => setActiveModal(null)}
      title="QR Code Sambung Wi-Fi"
      subtitle="Scan barcode menggunakan kamera HP untuk langsung terhubung tanpa ketik password"
      icon={<QrCode className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-md"
    >
      {/* Band Selector */}
      <div className="grid grid-cols-2 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-bold">
        <button
          type="button"
          onClick={() => setBand('2g')}
          className={`py-2 rounded-xl transition ${band === '2g' ? 'bg-sky-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          Wi-Fi 2.4 GHz
        </button>
        <button
          type="button"
          onClick={() => setBand('5g')}
          className={`py-2 rounded-xl transition ${band === '5g' ? 'bg-indigo-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          Wi-Fi 5 GHz
        </button>
      </div>

      {/* QR Code Container */}
      <div className="flex flex-col items-center justify-center p-6 rounded-3xl bg-white shadow-2xl mx-auto w-fit">
        <QRCodeSVG
          value={qrValue}
          size={196}
          level="H"
          includeMargin={true}
        />
        <div className="flex items-center gap-2 mt-2 text-slate-800 text-xs font-bold font-mono">
          <Wifi className="w-4 h-4 text-sky-600" />
          <span>{ssid || 'Belum diisi'}</span>
        </div>
      </div>

      {/* Connection Info Form */}
      <div className="space-y-3 pt-1">
        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Nama Wi-Fi (SSID)
          </label>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={ssid}
              onChange={(e) => setSsid(e.target.value)}
              placeholder="Nama SSID Wi-Fi"
              className="flex-1 bg-slate-950/80 border border-slate-800 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500 font-mono"
            />
            <button
              onClick={() => handleCopy(ssid, 'Nama Wi-Fi')}
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition"
              title="Salin SSID"
            >
              <Copy className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Password Wi-Fi {password ? '' : '(Masukkan password Wi-Fi Anda)'}
          </label>
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Ketik password Wi-Fi..."
                className="w-full bg-slate-950/80 border border-slate-800 rounded-xl pl-3 pr-9 py-2 text-xs text-white focus:outline-none focus:border-sky-500 font-mono"
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                className="absolute right-2.5 top-2 text-slate-500 hover:text-slate-300 transition"
              >
                {showPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
              </button>
            </div>
            <button
              onClick={() => handleCopy(password, 'Password Wi-Fi')}
              className="p-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition"
              title="Salin Password"
            >
              <Copy className="w-4 h-4" />
            </button>
          </div>
        </div>

        <a
          href="/api/reports/wifi-qr-card"
          target="_blank"
          rel="noreferrer"
          className="w-full py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 font-bold text-xs transition flex items-center justify-center gap-2 border border-slate-700"
        >
          <Printer className="w-3.5 h-3.5 text-sky-400" />
          <span>Cetak Kartu Meja Wi-Fi Tamu (PDF/Print)</span>
        </a>
      </div>
    </Modal>
  );
}
