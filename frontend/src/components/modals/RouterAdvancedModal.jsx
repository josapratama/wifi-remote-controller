// frontend/src/components/modals/RouterAdvancedModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Settings2, Network, Shield, Server, Key, Plus, Trash2, Save } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function RouterAdvancedModal() {
  const { activeModal, setActiveModal, showToast } = useApp();
  const [tab, setTab] = useState('port'); // 'port' | 'dmz' | 'dhcp' | 'ont'

  // Port Mapping state
  const [ports, setPorts] = useState([]);
  const [newPortName, setNewPortName] = useState('');
  const [newInternalIp, setNewInternalIp] = useState('');
  const [newInternalPort, setNewInternalPort] = useState('');
  const [newExternalPort, setNewExternalPort] = useState('');

  // DMZ state
  const [dmzHost, setDmzHost] = useState('');
  const [dmzEnabled, setDmzEnabled] = useState(false);

  // Static DHCP state
  const [dhcpList, setDhcpList] = useState([]);
  const [newDhcpIp, setNewDhcpIp] = useState('');
  const [newDhcpMac, setNewDhcpMac] = useState('');

  // ONT state
  const [loid, setLoid] = useState('');
  const [ontPassword, setOntPassword] = useState('');
  const [confirmationText, setConfirmationText] = useState('');

  useEffect(() => {
    if (activeModal === 'routerAdvanced') {
      advancedApi.getPortMappings().then((d) => { if (Array.isArray(d)) setPorts(d); }).catch(() => {});
      advancedApi.getDmz().then((d) => { if (d) { setDmzHost(d.host_ip || d.host || ''); setDmzEnabled(d.enabled || false); } }).catch(() => {});
      advancedApi.getDhcpStatic().then((d) => { if (Array.isArray(d)) setDhcpList(d); }).catch(() => {});
      advancedApi.getOntAuth().then((d) => { if (d) { setLoid(d.loid || ''); setOntPassword(d.password || ''); } }).catch(() => {});
    }
  }, [activeModal]);

  const handleAddPort = async (e) => {
    e.preventDefault();
    try {
      showToast('Menambahkan Port Forwarding...', 'info');
      await advancedApi.addPortMapping({
        name: newPortName,
        internal_ip: newInternalIp,
        internal_port: Number(newInternalPort),
        external_port: Number(newExternalPort),
        protocol: 'TCP/UDP'
      });
      showToast('Port Forwarding berhasil ditambahkan!', 'success');
      advancedApi.getPortMappings().then((d) => { if (Array.isArray(d)) setPorts(d); });
      setNewPortName(''); setNewInternalIp(''); setNewInternalPort(''); setNewExternalPort('');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleDeletePort = async (domain) => {
    if (!window.confirm(`Hapus aturan port forwarding "${domain}"?`)) return;
    try {
      showToast('Menghapus Port Forwarding...', 'info');
      await advancedApi.deletePortMapping(domain);
      showToast('Port Forwarding berhasil dihapus!', 'success');
      advancedApi.getPortMappings().then((d) => { if (Array.isArray(d)) setPorts(d); });
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleSaveDmz = async () => {
    try {
      showToast('Menyimpan konfigurasi DMZ...', 'info');
      await advancedApi.setDmz({ host_ip: dmzHost, enabled: dmzEnabled });
      showToast('Konfigurasi DMZ berhasil disimpan!', 'success');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleAddDhcp = async (e) => {
    e.preventDefault();
    try {
      showToast('Menyimpan Static DHCP IP...', 'info');
      await advancedApi.addDhcpStatic({ ip: newDhcpIp, mac: newDhcpMac });
      showToast('Static IP binding berhasil!', 'success');
      advancedApi.getDhcpStatic().then((d) => { if (Array.isArray(d)) setDhcpList(d); });
      setNewDhcpIp(''); setNewDhcpMac('');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleDeleteDhcp = async (domain) => {
    if (!window.confirm(`Hapus reservasi DHCP "${domain}"?`)) return;
    try {
      showToast('Menghapus reservasi DHCP...', 'info');
      await advancedApi.deleteDhcpStatic(domain);
      showToast('Reservasi DHCP berhasil dihapus!', 'success');
      advancedApi.getDhcpStatic().then((d) => { if (Array.isArray(d)) setDhcpList(d); });
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleSaveOnt = async () => {
    if (confirmationText.trim() !== 'SAYA PAHAM RESIKO') {
      showToast('Ketik persis "SAYA PAHAM RESIKO" untuk konfirmasi perubahan ONT.', 'rose');
      return;
    }
    if (!window.confirm('Simpan kredensial ONT LOID? Koneksi optik GPON modem akan merestart otentikasi.')) return;
    try {
      showToast('Menyimpan kredensial ONT ke modem...', 'info');
      await advancedApi.setOntAuth({ loid, password: ontPassword, confirmation_text: confirmationText.trim() });
      showToast('Kredensial ONT LOID berhasil diperbarui!', 'success');
      setConfirmationText('');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'routerAdvanced'}
      onClose={() => setActiveModal(null)}
      title="Pengaturan Lanjutan Router HG8145V5"
      subtitle="Port Forwarding, DMZ Host, DHCP Static Binding, dan Kredensial ONT GPON"
      icon={<Settings2 className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-2xl"
    >
      {/* Tab Switcher */}
      <div className="grid grid-cols-4 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-semibold">
        {[
          { id: 'port', label: 'Port Forward', icon: <Network className="w-3.5 h-3.5" /> },
          { id: 'dmz', label: 'DMZ Host', icon: <Shield className="w-3.5 h-3.5" /> },
          { id: 'dhcp', label: 'Static DHCP', icon: <Server className="w-3.5 h-3.5" /> },
          { id: 'ont', label: 'ONT LOID', icon: <Key className="w-3.5 h-3.5" /> }
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`py-2 px-1 rounded-xl transition flex items-center justify-center gap-1.5 ${
              tab === t.id ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30' : 'text-slate-400 hover:text-white'
            }`}
          >
            {t.icon}
            <span className="truncate">{t.label}</span>
          </button>
        ))}
      </div>

      {/* TAB 1: Port Forwarding */}
      {tab === 'port' && (
        <div className="space-y-4">
          <form onSubmit={handleAddPort} className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <input
              type="text"
              placeholder="Nama Aturan"
              value={newPortName}
              onChange={(e) => setNewPortName(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-white"
            />
            <input
              type="text"
              placeholder="IP Lokal (192.168.100.X)"
              value={newInternalIp}
              onChange={(e) => setNewInternalIp(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-white font-mono"
            />
            <input
              type="number"
              placeholder="Port Lokal"
              value={newInternalPort}
              onChange={(e) => setNewInternalPort(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-white font-mono"
            />
            <input
              type="number"
              placeholder="Port Publik"
              value={newExternalPort}
              onChange={(e) => setNewExternalPort(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-white font-mono"
            />
            <button
              type="submit"
              className="col-span-2 sm:col-span-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold transition flex items-center justify-center gap-1.5"
            >
              <Plus className="w-3.5 h-3.5" /> Tambah Port Forwarding
            </button>
          </form>

          <div className="space-y-1.5 max-h-44 overflow-y-auto">
            {ports.length === 0 ? (
              <div className="text-center py-4 text-xs text-slate-500">Belum ada port forwarding yang terdaftar.</div>
            ) : (
              ports.map((p, idx) => (
                <div key={idx} className="p-2.5 rounded-xl bg-slate-950/40 border border-slate-800 flex items-center justify-between text-xs font-mono">
                  <span>{p.name || 'Rule'}: {p.internal_ip}:{p.internal_port} &rarr; Port {p.external_port}</span>
                  <button
                    type="button"
                    onClick={() => handleDeletePort(p.domain || p.name || `${p.external_port}`)}
                    className="p-1 text-slate-400 hover:text-rose-400 transition"
                    title="Hapus Rule"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 2: DMZ Host */}
      {tab === 'dmz' && (
        <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-bold text-white">Aktifkan DMZ Host</span>
            <input
              type="checkbox"
              checked={dmzEnabled}
              onChange={(e) => setDmzEnabled(e.target.checked)}
              className="w-4 h-4 accent-indigo-500 rounded"
            />
          </div>
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">IP Target DMZ</label>
            <input
              type="text"
              value={dmzHost}
              onChange={(e) => setDmzHost(e.target.value)}
              placeholder="192.168.100.184 (Raspberry Pi)"
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2.5 text-white font-mono"
            />
          </div>
          <button onClick={handleSaveDmz} className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold transition flex items-center justify-center gap-1.5">
            <Save className="w-3.5 h-3.5" /> Simpan Konfigurasi DMZ
          </button>
        </div>
      )}

      {/* TAB 3: Static DHCP */}
      {tab === 'dhcp' && (
        <div className="space-y-3">
          <form onSubmit={handleAddDhcp} className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800 grid grid-cols-2 gap-2 text-xs">
            <input
              type="text"
              placeholder="IP Tetap (192.168.100.X)"
              value={newDhcpIp}
              onChange={(e) => setNewDhcpIp(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-white font-mono"
            />
            <input
              type="text"
              placeholder="MAC Address (AA:BB:CC:...)"
              value={newDhcpMac}
              onChange={(e) => setNewDhcpMac(e.target.value)}
              className="bg-slate-900 border border-slate-700/80 rounded-xl px-2.5 py-2 text-white font-mono uppercase"
            />
            <button type="submit" className="col-span-2 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold transition flex items-center justify-center gap-1.5">
              <Plus className="w-3.5 h-3.5" /> Tambah Static IP Binding
            </button>
          </form>

          <div className="space-y-1.5 max-h-44 overflow-y-auto">
            {dhcpList.length === 0 ? (
              <div className="text-center py-4 text-xs text-slate-500">Belum ada binding IP statis.</div>
            ) : (
              dhcpList.map((d, idx) => (
                <div key={idx} className="p-2.5 rounded-xl bg-slate-950/40 border border-slate-800 flex items-center justify-between text-xs font-mono">
                  <span>{d.ip} &larr; {d.mac}</span>
                  <button
                    type="button"
                    onClick={() => handleDeleteDhcp(d.domain || d.mac || d.ip)}
                    className="p-1 text-slate-400 hover:text-rose-400 transition"
                    title="Hapus Binding"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {/* TAB 4: ONT Kredensial LOID */}
      {tab === 'ont' && (
        <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-3 text-xs">
          <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-[11px] text-rose-300">
            <strong>Peringatan Keamanan ISP:</strong> Mengubah LOID atau password ONT tanpa instruksi Telkom dapat memutus koneksi internet serat optik rumah Anda.
            <div className="mt-2">
              <span className="block text-[10px] text-slate-400 mb-1">
                Ketik <code className="text-white bg-slate-900 px-1 py-0.5 rounded font-mono">SAYA PAHAM RESIKO</code> untuk konfirmasi:
              </span>
              <input
                type="text"
                placeholder="SAYA PAHAM RESIKO"
                value={confirmationText}
                onChange={(e) => setConfirmationText(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-1.5 text-white font-mono text-xs"
              />
            </div>
          </div>
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">ONT LOID (Logical ID IndiHome)</label>
            <input
              type="text"
              value={loid}
              onChange={(e) => setLoid(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2.5 text-white font-mono"
            />
          </div>
          <div>
            <label className="text-[10px] font-bold text-slate-400 uppercase block mb-1">Password ONT</label>
            <input
              type="password"
              value={ontPassword}
              onChange={(e) => setOntPassword(e.target.value)}
              className="w-full bg-slate-900 border border-slate-700/80 rounded-xl p-2.5 text-white font-mono"
            />
          </div>
          <button
            onClick={handleSaveOnt}
            disabled={confirmationText.trim() !== 'SAYA PAHAM RESIKO'}
            className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed text-white font-bold transition flex items-center justify-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" /> Simpan Kredensial ONT LOID
          </button>
        </div>
      )}
    </Modal>
  );
}
