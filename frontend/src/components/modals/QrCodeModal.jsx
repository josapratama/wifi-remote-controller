// frontend/src/components/modals/QrCodeModal.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { QrCode, Copy, Check, Eye, EyeOff, Wifi } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';

export function QrCodeModal() {
  const { activeModal, setActiveModal, showToast, routerData } = useApp();
  const currentSsid = routerData?.wifi_2g?.ssid || routerData?.wifi_5g?.ssid || 'Huawei-Home-WiFi';
  const [ssid, setSsid] = useState(currentSsid);
  const [password, setPassword] = useState('RumahAman2026!');
  const [showPassword, setShowPassword] = useState(false);

  React.useEffect(() => {
    if (routerData?.wifi_2g?.ssid) setSsid(routerData.wifi_2g.ssid);
    else if (routerData?.wifi_5g?.ssid) setSsid(routerData.wifi_5g.ssid);
  }, [routerData]);

  const qrValue = `WIFI:S:${ssid};T:WPA;P:${password};;`;

  const handleCopy = (text, label) => {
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
      {/* QR Code Container */}
      <div className="flex flex-col items-center justify-center p-6 rounded-3xl bg-white shadow-2xl mx-auto w-fit">
        <QRCodeSVG
          value={qrValue}
          size={200}
          level="H"
          includeMargin={true}
        />
        <div className="flex items-center gap-2 mt-2 text-slate-800 text-xs font-bold font-mono">
          <Wifi className="w-4 h-4 text-sky-600" />
          <span>{ssid}</span>
        </div>
      </div>

      {/* Connection Info Form */}
      <div className="space-y-3 pt-2">
        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Nama Wi-Fi (SSID)
          </label>
          <div className="flex items-center gap-2">
            <input
              type="text"
              value={ssid}
              onChange={(e) => setSsid(e.target.value)}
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
            Password Wi-Fi
          </label>
          <div className="flex items-center gap-2">
            <div className="relative flex-1">
              <input
                type={showPassword ? 'text' : 'password'}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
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
      </div>
    </Modal>
  );
}
