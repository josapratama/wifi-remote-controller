// frontend/src/components/modals/CopilotModal.jsx
import React, { useState, useRef, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Bot, Send, Sparkles, User } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

const DEFAULT_PROMPTS = [
  'Siapa paling boros kuota saat ini?',
  'Bagaimana kondisi redaman optik fiber?',
  'Berapa sisa kuota FUP bulan ini?',
  'Cek perangkat yang aktif'
];

export function CopilotModal() {
  const { activeModal, setActiveModal, refreshData } = useApp();
  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      text: 'Halo! Saya AI Network Copilot untuk Huawei HG8145V5 & Starlink Anda. Tanyakan kondisi sinyal optik, perangkat boros bandwidth, FUP, atau minta saya menjalankan perintah jaringan.',
      followups: DEFAULT_PROMPTS
    }
  ]);
  const [input, setInput] = useState('');
  const [isSending, setIsSending] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, activeModal]);

  const sendMessage = async (textToSend) => {
    const msg = (textToSend ?? input).trim();
    if (!msg || isSending) return;

    setMessages((prev) => [...prev, { role: 'user', text: msg }]);
    setInput('');
    setIsSending(true);

    try {
      const res = await advancedApi.chatCopilot(msg);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          text: res?.reply || 'Tidak ada respons dari Copilot.',
          action: res?.action_taken,
          followups: Array.isArray(res?.suggested_followups) ? res.suggested_followups : []
        }
      ]);
      if (res?.action_taken) {
        refreshData();
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: `⚠️ Gagal menghubungi Copilot: ${err.message}` }
      ]);
    } finally {
      setIsSending(false);
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'copilot'}
      onClose={() => setActiveModal(null)}
      title="AI Network Copilot"
      subtitle="Asisten diagnosa & kontrol jaringan real-time berbasis perintah bahasa alami"
      icon={<Bot className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-xl"
    >
      {/* Chat Transcript */}
      <div className="space-y-3 max-h-80 overflow-y-auto pr-1">
        {messages.map((m, idx) => (
          <div key={idx} className={`flex flex-col gap-1.5 ${m.role === 'user' ? 'items-end' : 'items-start'}`}>
            <div className={`max-w-[88%] rounded-2xl px-3.5 py-2.5 text-xs leading-relaxed whitespace-pre-wrap ${
              m.role === 'user'
                ? 'bg-sky-600 text-white rounded-br-sm'
                : 'bg-slate-950/90 border border-slate-800 text-slate-200 rounded-bl-sm'
            }`}>
              <div className="flex items-center gap-1.5 text-[10px] font-bold opacity-75 mb-1">
                {m.role === 'user' ? <User className="w-3 h-3" /> : <Sparkles className="w-3 h-3 text-sky-400" />}
                <span>{m.role === 'user' ? 'Anda' : 'Network Copilot'}</span>
              </div>
              <div>{m.text}</div>
              {m.action && (
                <div className="mt-2 px-2 py-1 rounded-lg bg-emerald-500/15 border border-emerald-500/30 text-[10px] text-emerald-300 font-mono">
                  ✓ Aksi dijalankan: {String(m.action)}
                </div>
              )}
            </div>

            {m.followups && m.followups.length > 0 && idx === messages.length - 1 && (
              <div className="flex flex-wrap gap-1.5 mt-1">
                {m.followups.map((q, qIdx) => (
                  <button
                    key={qIdx}
                    type="button"
                    disabled={isSending}
                    onClick={() => sendMessage(q)}
                    className="px-2.5 py-1 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700/80 text-[11px] text-sky-300 transition"
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        {isSending && (
          <div className="text-xs text-slate-400 italic px-2">Copilot sedang menganalisis jaringan...</div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          sendMessage();
        }}
        className="flex items-center gap-2 pt-2 border-t border-slate-800"
      >
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Tanya kondisi jaringan atau beri perintah..."
          maxLength={500}
          className="flex-1 bg-slate-950/80 border border-slate-800 rounded-xl px-3.5 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-sky-500"
        />
        <button
          type="submit"
          disabled={isSending || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-sky-600 hover:bg-sky-500 disabled:opacity-50 text-white text-xs font-bold flex items-center gap-1.5 transition"
        >
          <Send className="w-3.5 h-3.5" />
          <span>Kirim</span>
        </button>
      </form>
    </Modal>
  );
}
