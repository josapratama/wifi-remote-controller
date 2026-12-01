// frontend/src/components/modals/DnsFilterModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { ShieldCheck, Globe, Plus, Trash2, Save } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function DnsFilterModal() {
  const { activeModal, setActiveModal, showToast, refreshData } = useApp();
  const [tab, setTab] = useState('filter'); // 'filter' | 'local'

  // DNS Filter state
  const [adblock, setAdblock] = useState(true);
  const [gamblingMalware, setGamblingMalware] = useState(true);
  const [socialMedia, setSocialMedia] = useState(false);
  const [customDomainsText, setCustomDomainsText] = useState('');

  // Local DNS state
  const [records, setRecords] = useState([]);
  const [hostname, setHostname] = useState('');
  const [ipAddr, setIpAddr] = useState('');
  const [desc, setDesc] = useState('');
  const [isBusy, setIsBusy] = useState(false);

  const loadData = () => {
    advancedApi.getDnsFilter().then((d) => {
      if (d) {
        setAdblock(Boolean(d.adblock_enabled));
        setGamblingMalware(Boolean(d.block_gambling_malware));
        setSocialMedia(Boolean(d.block_social_media));
        setCustomDomainsText(Array.isArray(d.custom_domains) ? d.custom_domains.join('\n') : '');
      }
    }).catch(() => {});

    advancedApi.getLocalDnsRecords().then((list) => {
      if (Array.isArray(list)) setRecords(list);
    }).catch(() => {});
  };

  useEffect(() => {
    if (activeModal === 'dnsFilter') {
      loadData();
    }
  }, [activeModal]);

  const handleSaveFilter = async () => {
    setIsBusy(true);
    try {
      const custom_domains = customDomainsText
        .split(/[\n,]+/)
        .map((s) => s.trim().toLowerCase())
        .filter(Boolean);
      showToast('Menyimpan aturan DNS Filter & AdBlock...', 'info');
      await advancedApi.saveDnsFilter({
        adblock_enabled: adblock,
        block_gambling_malware: gamblingMalware,
        block_social_media: socialMedia,
        custom_domains
      });
      showToast('Konfigurasi DNS AdBlock berhasil disimpan!', 'success');
      refreshData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleAddRecord = async (e) => {
    e.preventDefault();
    setIsBusy(true);
    try {
      await advancedApi.saveLocalDnsRecord({ hostname: hostname.trim(), ip: ipAddr.trim(), desc: desc.trim() });
      showToast(`Domain lokal ${hostname} berhasil ditambahkan!`, 'success');
      setHostname(''); setIpAddr(''); setDesc('');
      loadData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    } finally {
      setIsBusy(false);
    }
  };

  const handleDeleteRecord = async (id) => {
    try {
      await advancedApi.deleteLocalDnsRecord(id);
      showToast('Record DNS lokal dihapus.', 'info');
      loadData();
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'dnsFilter'}
      onClose={() => setActiveModal(null)}
      title="DNS AdBlocker & Local DNS (.home)"
      subtitle="Blokir iklan, malware, judi online, serta atur nama domain lokal rumah"
      icon={<ShieldCheck className="w-5 h-5 text-emerald-400" />}
      maxWidth="max-w-xl"
    >
      {/* Tabs */}
      <div className="grid grid-cols-2 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-bold">
        <button
          onClick={() => setTab('filter')}
          className={`py-2 rounded-xl transition ${tab === 'filter' ? 'bg-emerald-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          AdBlock & Filter Konten
        </button>
        <button
          onClick={() => setTab('local')}
          className={`py-2 rounded-xl transition ${tab === 'local' ? 'bg-sky-600 text-white' : 'text-slate-400 hover:text-white'}`}
        >
          Local DNS (.home / .lan)
        </button>
      </div>

      {tab === 'filter' && (
        <div className="space-y-3">
          {[
            { label: 'AdBlocker Rumah (Blokir Iklan & Tracker)', desc: 'Hapus iklan banner dan pelacak di semua HP/TV', val: adblock, set: setAdblock },
            { label: 'Blokir Judi Online, Malware & Phishing', desc: 'Proteksi DNS otomatis dari situs berbahaya', val: gamblingMalware, set: setGamblingMalware },
            { label: 'Blokir Media Sosial (Mode Fokus)', desc: 'Batasi akses media sosial di seluruh jaringan rumah', val: socialMedia, set: setSocialMedia }
          ].map((item, idx) => (
            <label key={idx} className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800 flex items-center justify-between gap-3 cursor-pointer">
              <div>
                <span className="text-xs font-bold text-white block">{item.label}</span>
                <span className="text-[10px] text-slate-400">{item.desc}</span>
              </div>
              <input
                type="checkbox"
                checked={item.val}
                onChange={(e) => item.set(e.target.checked)}
                className="w-4 h-4 accent-emerald-500 rounded shrink-0"
              />
            </label>
          ))}

          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">
              Blacklist Domain Tambahan (Satu domain per baris)
            </label>
            <textarea
              rows={3}
              value={customDomainsText}
              onChange={(e) => setCustomDomainsText(e.target.value)}
              placeholder="contoh-iklan.com&#10;situs-terlarang.net"
              className="w-full bg-slate-950/80 border border-slate-800 rounded-xl p-3 text-xs font-mono text-white focus:outline-none focus:border-emerald-500"
            />
          </div>

          <button
            onClick={handleSaveFilter}
            disabled={isBusy}
            className="w-full py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-bold text-xs flex items-center justify-center gap-1.5 shadow-md shadow-emerald-600/20"
          >
            <Save className="w-3.5 h-3.5" /> Simpan Aturan DNS Filter
          </button>
        </div>
      )}

      {tab === 'local' && (
        <div className="space-y-4">
          <form onSubmit={handleAddRecord} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 grid grid-cols-1 sm:grid-cols-3 gap-2 text-xs">
            <input
              type="text"
              placeholder="nas.home"
              value={hostname}
              onChange={(e) => setHostname(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
              required
            />
            <input
              type="text"
              placeholder="192.168.100.50"
              value={ipAddr}
              onChange={(e) => setIpAddr(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
              required
            />
            <input
              type="text"
              placeholder="Deskripsi singkat"
              value={desc}
              onChange={(e) => setDesc(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white"
            />
            <button
              type="submit"
              disabled={isBusy}
              className="sm:col-span-3 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold flex items-center justify-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> Tambah Local DNS Record
            </button>
          </form>

          <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
            {records.map((r) => (
              <div key={r.id} className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between text-xs">
                <div className="flex items-center gap-2.5">
                  <Globe className="w-4 h-4 text-sky-400 shrink-0" />
                  <div>
                    <span className="font-mono font-bold text-white">{r.hostname} &rarr; <span className="text-sky-400">{r.ip}</span></span>
                    {r.desc && <span className="text-[10px] text-slate-400 block">{r.desc}</span>}
                  </div>
                </div>
                <button
                  onClick={() => handleDeleteRecord(r.id)}
                  className="p-1.5 text-rose-400 hover:bg-rose-500/10 rounded-lg transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </Modal>
  );
}
