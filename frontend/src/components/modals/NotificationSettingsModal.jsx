// frontend/src/components/modals/NotificationSettingsModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Bell, Send, CheckCircle2, MessageSquare, Save, Webhook } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function NotificationSettingsModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [botToken, setBotToken] = useState('');
  const [chatId, setChatId] = useState('');
  const [discordWebhook, setDiscordWebhook] = useState('');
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
    }
  }, [activeModal]);

  const handleSaveTelegram = async () => {
    setIsSaving(true);
    try {
      showToast('Menyimpan konfigurasi Telegram Bot...', 'info');
      await advancedApi.saveTelegramConfig({ bot_token: botToken, chat_id: chatId, enabled: true });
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

  return (
    <Modal
      isOpen={activeModal === 'notifications'}
      onClose={() => setActiveModal(null)}
      title="Notifikasi Telegram & Discord"
      subtitle="Terima pemberitahuan saat ada perangkat baru tersambung atau ancaman terdeteksi"
      icon={<Bell className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-lg"
    >
      {/* Telegram Section */}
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

      {/* Discord Section */}
      <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3">
        <span className="text-xs font-bold text-indigo-400 flex items-center gap-1.5">
          <Webhook className="w-3.5 h-3.5" /> Discord Webhook
        </span>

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
