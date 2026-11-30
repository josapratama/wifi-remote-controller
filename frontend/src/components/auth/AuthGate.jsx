// frontend/src/components/auth/AuthGate.jsx
import React, { useState } from 'react';
import { useApp } from '../../context/AppContext';
import { Wifi, ShieldCheck, KeyRound, Ticket, Lock, ArrowRight, UserCheck } from 'lucide-react';
import { authApi } from '../../api/client';
import { voucherApi } from '../../api/voucherApi';

export function AuthGate() {
  const { setIsAuthenticated, showToast, refreshData } = useApp();
  const [tab, setTab] = useState('sso'); // 'sso' | 'direct' | 'voucher'
  const [identifier, setIdentifier] = useState('josapratama');
  const [password, setPassword] = useState('');
  const [totpCode, setTotpCode] = useState('');
  const [voucherCode, setVoucherCode] = useState('');
  const [isLoading, setIsLoading] = useState(false);

  // 1-Click SSO Redirect
  const handleSsoRedirect = async () => {
    setIsLoading(true);
    try {
      const data = await authApi.getSsoUrl();
      if (data && data.url) {
        window.location.href = data.url;
      } else {
        window.location.href = 'https://auth.josapratama.com/oauth/authorize?client_id=ah_client_wificontroller_8f1a2b&redirect_uri=https://wifi-controller.josapratama.com/auth/callback&response_type=code&state=wifictrl_' + Date.now();
      }
    } catch (e) {
      // Fallback direct URL
      window.location.href = 'https://auth.josapratama.com/oauth/authorize?client_id=ah_client_wificontroller_8f1a2b&redirect_uri=https://wifi-controller.josapratama.com/auth/callback&response_type=code&state=wifictrl_' + Date.now();
    }
  };

  // Direct Password Login
  const handleDirectLogin = async (e) => {
    e.preventDefault();
    if (!identifier.trim() || !password) {
      showToast('Masukkan username dan password admin!', 'amber');
      return;
    }

    setIsLoading(true);
    try {
      showToast('Memverifikasi kredensial admin...', 'info');
      const res = await authApi.directLogin(identifier.trim(), password, totpCode.trim());
      if (res && res.token) {
        localStorage.setItem('sso_token', res.token);
        if (res.user) localStorage.setItem('sso_user', JSON.stringify(res.user));
        showToast(res.message || 'Login berhasil!', 'success');
        setIsAuthenticated(true);
        refreshData();
      }
    } catch (err) {
      showToast(err.message || 'Login gagal. Periksa username dan password.', 'rose');
    } finally {
      setIsLoading(false);
    }
  };

  // Guest Voucher Redemption
  const handleRedeemVoucher = async (e) => {
    e.preventDefault();
    if (!voucherCode.trim()) {
      showToast('Masukkan kode voucher tamu!', 'amber');
      return;
    }

    setIsLoading(true);
    try {
      showToast('Memvalidasi kode voucher...', 'info');
      const res = await voucherApi.redeemVoucher(voucherCode.trim().toUpperCase());
      showToast(res.message || 'Voucher berhasil aktif!', 'success');
      setVoucherCode('');
    } catch (err) {
      showToast(err.message || 'Kode voucher tidak valid atau kadaluarsa.', 'rose');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-950 flex flex-col justify-center items-center p-4 relative overflow-hidden">
      {/* Background ambient lighting */}
      <div className="absolute top-1/4 -left-20 w-96 h-96 bg-sky-600/15 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-1/4 -right-20 w-96 h-96 bg-indigo-600/15 rounded-full blur-3xl pointer-events-none" />

      <div className="max-w-md w-full relative z-10 space-y-6">
        {/* Brand Header */}
        <div className="text-center space-y-2">
          <div className="w-14 h-14 rounded-3xl bg-gradient-to-tr from-sky-600 to-indigo-500 mx-auto flex items-center justify-center shadow-xl shadow-sky-500/20 text-white mb-3">
            <Wifi className="w-7 h-7" />
          </div>
          <h1 className="text-2xl font-black text-white tracking-tight">
            Huawei Cloud Wi-Fi & Starlink
          </h1>
          <p className="text-xs text-slate-400">
            Enterprise Cloud Network Management & Security Hub
          </p>
        </div>

        {/* Auth Card */}
        <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 sm:p-7 shadow-2xl backdrop-blur-xl space-y-5">
          {/* Navigation Tabs */}
          <div className="grid grid-cols-3 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800/80 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setTab('sso')}
              className={`py-2 px-1 rounded-xl transition flex items-center justify-center gap-1 ${
                tab === 'sso' ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30' : 'text-slate-400 hover:text-white'
              }`}
            >
              <ShieldCheck className="w-3.5 h-3.5" />
              <span>1-Click SSO</span>
            </button>

            <button
              type="button"
              onClick={() => setTab('direct')}
              className={`py-2 px-1 rounded-xl transition flex items-center justify-center gap-1 ${
                tab === 'direct' ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30' : 'text-slate-400 hover:text-white'
              }`}
            >
              <KeyRound className="w-3.5 h-3.5" />
              <span>Password</span>
            </button>

            <button
              type="button"
              onClick={() => setTab('voucher')}
              className={`py-2 px-1 rounded-xl transition flex items-center justify-center gap-1 ${
                tab === 'voucher' ? 'bg-amber-600 text-white shadow-md shadow-amber-600/30' : 'text-slate-400 hover:text-white'
              }`}
            >
              <Ticket className="w-3.5 h-3.5" />
              <span>Voucher</span>
            </button>
          </div>

          {/* TAB 1: 1-Click SSO */}
          {tab === 'sso' && (
            <div className="space-y-4 animate-in fade-in duration-200">
              <div className="p-4 rounded-2xl bg-sky-500/10 border border-sky-500/20 text-xs text-slate-300 leading-relaxed">
                <span className="font-bold text-sky-400 block mb-1">Otorisasi Terpusat AuthHub</span>
                Masuk instan menggunakan akun administrator <b>Josa Pratama</b> yang terdaftar pada AuthHub SSO.
              </div>

              <button
                onClick={handleSsoRedirect}
                disabled={isLoading}
                className="w-full py-3.5 rounded-2xl bg-gradient-to-r from-sky-600 to-indigo-600 hover:from-sky-500 hover:to-indigo-500 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-xl shadow-sky-600/25 active:scale-98"
              >
                <UserCheck className="w-4 h-4" />
                <span>Masuk Akun Josa Pratama (1-Click SSO)</span>
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* TAB 2: Direct Password Login */}
          {tab === 'direct' && (
            <form onSubmit={handleDirectLogin} className="space-y-3.5 animate-in fade-in duration-200">
              <div>
                <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase tracking-wider">
                  Username / Email Admin
                </label>
                <input
                  type="text"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="josapratama"
                  className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono"
                />
              </div>

              <div>
                <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase tracking-wider">
                  Password Admin
                </label>
                <input
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-indigo-500"
                />
              </div>

              <div>
                <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase tracking-wider">
                  Kode 2FA / TOTP (Opsional)
                </label>
                <input
                  type="text"
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="6 digit angka (bila aktif)"
                  className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono text-center"
                />
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className="w-full py-3 rounded-2xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-indigo-600/30 active:scale-98"
              >
                <Lock className="w-4 h-4" />
                <span>{isLoading ? 'Memverifikasi...' : 'Masuk ke Dashboard'}</span>
              </button>
            </form>
          )}

          {/* TAB 3: Guest Voucher Redemption */}
          {tab === 'voucher' && (
            <form onSubmit={handleRedeemVoucher} className="space-y-4 animate-in fade-in duration-200">
              <div className="p-3.5 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-xs text-slate-300 leading-relaxed">
                <span className="font-bold text-amber-400 block mb-1">Aktivasi Wi-Fi Tamu Berdurasi</span>
                Punya kode voucher dari pemilik rumah? Masukkan kode di bawah untuk langsung mengaktifkan koneksi HP Anda.
              </div>

              <div>
                <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase tracking-wider">
                  Kode Voucher Tamu
                </label>
                <input
                  type="text"
                  value={voucherCode}
                  onChange={(e) => setVoucherCode(e.target.value.toUpperCase())}
                  placeholder="VC-XXXXXX"
                  maxLength={12}
                  className="w-full bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-sm font-mono font-black text-amber-300 uppercase focus:outline-none focus:border-amber-500 text-center tracking-widest"
                />
              </div>

              <button
                type="submit"
                disabled={isLoading}
                className="w-full py-3 rounded-2xl bg-amber-600 hover:bg-amber-500 text-white font-bold text-xs sm:text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-amber-600/30 active:scale-98"
              >
                <Ticket className="w-4 h-4" />
                <span>{isLoading ? 'Memvalidasi...' : 'Aktifkan Akses Tamu Sekarang'}</span>
              </button>
            </form>
          )}
        </div>

        {/* Footer info */}
        <p className="text-center text-[11px] text-slate-600 font-mono">
          Protected with SHA-256 HMAC & AuthHub Zero-Trust Policy
        </p>
      </div>
    </div>
  );
}
