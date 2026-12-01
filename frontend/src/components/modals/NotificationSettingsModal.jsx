// frontend/src/components/modals/NotificationSettingsModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Bell, Send, Save, Webhook, Volume2, Smartphone, FileText } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

function urlBase64ToUint8Array(base64String) {
  const padding = '='.repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
  return outputArray;
}

export function NotificationSettingsModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [botToken, setBotToken] = useState('');
  const [chatId, setChatId] = useState('');
  const [discordWebhook, setDiscordWebhook] = useState('');
  const [pushSubscribed, setPushSubscribed] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => {
    if (activeModal === 'notifications') {
      advancedApi.getTelegramConfig().then((d) => {
        if (d) {
          setBotToken(d.bot_token || '');
          setChatId(d.chat_id || '');
        }
      }).catch(() => {});

      advancedApi.getWebhookConfig().then((d) => {
        if (d && d.discord_webhook_url) {
          setDiscordWebhook(d.discord_webhook_url);
        }
      }).catch(() => {});

      if ('serviceWorker' in navigator && 'PushManager' in window) {
        navigator.serviceWorker.ready.then((reg) => {
          reg.pushManager.getSubscription().then((sub) => setPushSubscribed(Boolean(sub)));
        }).catch(() => {});
      }
    }
  }, [activeModal]);

  const handleSaveTelegram = async () => {
    setIsSaving(true);
    try {
      showToast('Menyimpan konfigurasi Telegram Bot...', 'info');
      await advancedApi.saveTelegramConfig({ bot_token: botToken, chat_id: chatId, enabled: Boolean(botToken && chatId) });
      showToast('Konfigurasi Telegram disimpan!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsSaving(false);
    }
  };

  const handleTestTelegram = async () => {
    try {
      showToast('Mengirim notifikasi tes ke Telegram...', 'info');
      await advancedApi.testTelegram();
      showToast('Pesan tes terkirim ke Telegram Anda!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleSaveDiscord = async () => {
    try {
      showToast('Menyimpan Discord webhook...', 'info');
      await advancedApi.saveWebhookConfig({ discord_webhook_url: discordWebhook, enabled: !!discordWebhook });
      showToast('Discord webhook disimpan!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleTestDiscord = async () => {
    try {
      showToast('Mengirim tes ke Discord Webhook...', 'info');
      await advancedApi.testWebhook();
      showToast('Pesan tes terkirim ke Discord!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleTestVoice = async () => {
    try {
      showToast('Memutar suara tes di speaker Raspberry Pi...', 'info');
      await advancedApi.testVoice();
      showToast('Speaker suara Raspberry Pi berhasil dites!', 'success');
    } catch (err) {
      showToast(`Gagal tes suara: ${err.message}`, 'rose');
    }
  };

  const handleTestDigest = async () => {
    try {
      showToast('Mengirim rekap mingguan ke Telegram...', 'info');
      await advancedApi.testWeeklyDigest();
      showToast('Rekap mingguan terkirim!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleToggleWebPush = async () => {
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
      showToast('Browser Anda tidak mendukung Web Push Notification.', 'amber');
      return;
    }
    try {
      const reg = await navigator.serviceWorker.ready;
      const existing = await reg.pushManager.getSubscription();
      if (existing) {
        await advancedApi.unsubscribePush(existing.endpoint);
        await existing.unsubscribe();
        setPushSubscribed(false);
        showToast('Notifikasi Web Push dinonaktifkan.', 'info');
      } else {
        const perm = await Notification.requestPermission();
        if (perm !== 'granted') {
          showToast('Izin notifikasi browser ditolak.', 'rose');
          return;
        }
        const keyRes = await advancedApi.getPushPublicKey();
        const sub = await reg.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: urlBase64ToUint8Array(keyRes.publicKey)
        });
        await advancedApi.subscribePush(sub.toJSON());
        setPushSubscribed(true);
        showToast('Web Push PWA berhasil diaktifkan di perangkat ini!', 'success');
      }
    } catch (err) {
      showToast(`Web Push: ${err.message}`, 'rose');
    }
  };

  const handleTestPush = async () => {
    try {
      await advancedApi.testPush();
      showToast('Notifikasi tes Web Push dikirim!', 'success');
    } catch (err) {
      showToast(`Gagal tes Push: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'notifications'}
      onClose={() => setActiveModal(null)}
      title="Pusat Notifikasi (Telegram, Discord & Web Push)"
      subtitle="Terima pemberitahuan real-time saat perangkat baru masuk, ancaman terdeteksi, atau ISP failover"
      icon={<Bell className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      {/* 1. Web Push PWA + Speaker + Digest Quick Row */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Smartphone className="w-4 h-4 text-emerald-400" />
            <div>
              <span className="text-xs font-bold text-white block">Notifikasi Web Push (HP / Browser)</span>
              <span className="text-[10px] text-slate-400">
                {pushSubscribed ? 'Aktif pada perangkat ini' : 'Belum terdaftar'}
              </span>
            </div>
          </div>
          <div className="flex items-center gap-1.5">
            {pushSubscribed && (
              <button
                type="button"
                onClick={handleTestPush}
                className="px-2.5 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sky-400 text-[10px] font-bold"
              >
                Tes
              </button>
            )}
            <button
              type="button"
              onClick={handleToggleWebPush}
              className={`px-3 py-1.5 rounded-xl text-[11px] font-bold transition ${
                pushSubscribed
                  ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                  : 'bg-emerald-600 hover:bg-emerald-500 text-white'
              }`}
            >
              {pushSubscribed ? 'Nonaktifkan' : 'Aktifkan Push'}
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 pt-2 border-t border-slate-800/80">
          <button
            type="button"
            onClick={handleTestVoice}
            className="py-2 rounded-xl bg-purple-500/15 hover:bg-purple-500/25 border border-purple-500/30 text-purple-300 text-xs font-bold flex items-center justify-center gap-1.5"
          >
            <Volume2 className="w-3.5 h-3.5" /> Tes Speaker Pi
          </button>
          <button
            type="button"
            onClick={handleTestDigest}
            className="py-2 rounded-xl bg-sky-500/15 hover:bg-sky-500/25 border border-sky-500/30 text-sky-300 text-xs font-bold flex items-center justify-center gap-1.5"
          >
            <FileText className="w-3.5 h-3.5" /> Kirim Rekap Mingguan
          </button>
        </div>
      </div>

      {/* 2. Telegram Section */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-sky-400 flex items-center gap-1.5">
            <Send className="w-3.5 h-3.5" /> Telegram Bot Alerts
          </span>
          <button
            type="button"
            onClick={handleTestTelegram}
            className="text-[10px] text-sky-400 hover:text-sky-300 font-semibold underline"
          >
            Kirim Pesan Tes
          </button>
        </div>

        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Bot Token (Dari @BotFather)
          </label>
          <input
            type="password"
            value={botToken}
            onChange={(e) => setBotToken(e.target.value)}
            placeholder="123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
            className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500 font-mono"
          />
        </div>

        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Chat ID / User ID
          </label>
          <input
            type="text"
            value={chatId}
            onChange={(e) => setChatId(e.target.value)}
            placeholder="Contoh: 12345678"
            className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-500 font-mono"
          />
        </div>

        <button
          onClick={handleSaveTelegram}
          disabled={isSaving}
          className="w-full py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold text-xs transition flex items-center justify-center gap-1.5 shadow-md shadow-sky-600/20"
        >
          <Save className="w-3.5 h-3.5" />
          <span>Simpan Telegram</span>
        </button>
      </div>

      {/* 3. Discord Section */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-xs font-bold text-indigo-400 flex items-center gap-1.5">
            <Webhook className="w-3.5 h-3.5" /> Discord Webhook
          </span>
          <button
            type="button"
            onClick={handleTestDiscord}
            className="text-[10px] text-indigo-400 hover:text-indigo-300 font-semibold underline"
          >
            Kirim Tes Webhook
          </button>
        </div>

        <div>
          <label className="text-[10px] font-bold text-slate-400 uppercase tracking-wider block mb-1">
            Discord Webhook URL
          </label>
          <input
            type="password"
            value={discordWebhook}
            onChange={(e) => setDiscordWebhook(e.target.value)}
            placeholder="https://discord.com/api/webhooks/..."
            className="w-full bg-slate-900 border border-slate-700/80 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-indigo-500 font-mono"
          />
        </div>

        <button
          onClick={handleSaveDiscord}
          className="w-full py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold text-xs transition flex items-center justify-center gap-1.5 shadow-md shadow-indigo-600/20"
        >
          <Save className="w-3.5 h-3.5" />
          <span>Simpan Discord</span>
        </button>
      </div>
    </Modal>
  );
}
