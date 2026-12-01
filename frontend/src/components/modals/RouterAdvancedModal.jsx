// frontend/src/components/modals/RouterAdvancedModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Settings2, Network, Shield, Server, Key, Trash2, Save, Globe, RefreshCw, AlertTriangle } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function RouterAdvancedModal() {
  const { activeModal, setActiveModal, showToast, confirmAction } = useApp();
  const [tab, setTab] = useState('wan'); // 'wan' | 'port' | 'dmz' | 'dhcp' | 'ont'
  const [tabLoading, setTabLoading] = useState(false);
  const [tabError, setTabError] = useState('');

  // WAN info state
  const [wanInfo, setWanInfo] = useState(null);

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
  const [ontInfo, setOntInfo] = useState(null);
  const [loid, setLoid] = useState('');
  const [ontPassword, setOntPassword] = useState('');
  const [confirmationText, setConfirmationText] = useState('');

  const loadTabData = async (activeTab) => {
    setTabLoading(true);
    setTabError('');
    try {
      if (activeTab === 'wan') {
        const d = await advancedApi.getWanInfo();
        setWanInfo(d);
      } else if (activeTab === 'port') {
        const d = await advancedApi.getPortMappings();
        const arr = Array.isArray(d) ? d : (d?.rules || d?.mappings || []);
        setPorts(arr);
      } else if (activeTab === 'dmz') {
        const d = await advancedApi.getDmz();
        if (d) {
          setDmzHost(d.host_ip || d.host || '');
          setDmzEnabled(Boolean(d.enabled));
        }
      } else if (activeTab === 'dhcp') {
        const d = await advancedApi.getDhcpStatic();
        const arr = Array.isArray(d) ? d : (d?.leases || d?.entries || []);
        setDhcpList(arr);
      } else if (activeTab === 'ont') {
        const d = await advancedApi.getOntAuth();
        if (d) {
          setOntInfo(d);
          setLoid(d.loid || '');
          setOntPassword(d.password || '');
        }
      }
    } catch (err) {
      setTabError(err.message || 'Gagal memuat data dari modem.');
    } finally {
      setTabLoading(false);
    }
  };

  useEffect(() => {
    if (activeModal === 'routerAdvanced') {
      loadTabData(tab);
    }
  }, [activeModal, tab]);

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
      loadTabData('port');
      setNewPortName(''); setNewInternalIp(''); setNewInternalPort(''); setNewExternalPort('');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleDeletePort = async (domain) => {
    const ok = await confirmAction({
      title: 'Hapus Port Forwarding?',
      message: `Aturan port forwarding "${domain}" akan dihapus dari modem Huawei.`,
      confirmText: 'Hapus',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      showToast('Menghapus Port Forwarding...', 'info');
      await advancedApi.deletePortMapping(domain);
      showToast('Port Forwarding berhasil dihapus!', 'success');
      loadTabData('port');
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
      loadTabData('dhcp');
      setNewDhcpIp(''); setNewDhcpMac('');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleDeleteDhcp = async (domain) => {
    const ok = await confirmAction({
      title: 'Hapus Reservasi DHCP?',
      message: `Reservasi IP statis "${domain}" akan dihapus dari modem.`,
      confirmText: 'Hapus',
      variant: 'danger'
    });
    if (!ok) return;
    try {
      showToast('Menghapus reservasi DHCP...', 'info');
      await advancedApi.deleteDhcpStatic(domain);
      showToast('Reservasi DHCP berhasil dihapus!', 'success');
      loadTabData('dhcp');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  const handleSaveOnt = async (e) => {
    e.preventDefault();
    if (confirmationText.trim() !== 'SAYA PAHAM RESIKO') {
      showToast('Ketik tepat "SAYA PAHAM RESIKO" untuk melanjutkan!', 'rose');
      return;
    }
    try {
      showToast('Memperbarui kredensial ONT GPON...', 'warning');
      await advancedApi.setOntAuth({
        loid,
        password: ontPassword,
        confirmation_text: confirmationText.trim()
      });
      showToast('Kredensial ONT berhasil diperbarui!', 'success');
      setConfirmationText('');
    } catch (err) {
      showToast(`Gagal: ${err.message}`, 'rose');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'routerAdvanced'}
      onClose={() => setActiveModal(null)}
      title="Konfigurasi Router Lanjutan (HG8145V5)"
      subtitle="Diagnostik WAN PPPoE, Port Forwarding, DMZ Host, Static DHCP & ONT LOID"
      icon={<Settings2 className="w-5 h-5 text-indigo-400" />}
      maxWidth="max-w-2xl"
    >
      {/* Navigation Tabs */}
      <div className="grid grid-cols-3 sm:grid-cols-5 gap-1 p-1 rounded-2xl bg-slate-950/80 border border-slate-800 text-xs font-semibold">
        {[
          { id: 'wan', label: 'WAN PPPoE', icon: <Globe className="w-3.5 h-3.5" /> },
          { id: 'port', label: 'Port Fwd', icon: <Network className="w-3.5 h-3.5" /> },
          { id: 'dmz', label: 'DMZ Host', icon: <Shield className="w-3.5 h-3.5" /> },
          { id: 'dhcp', label: 'Static IP', icon: <Server className="w-3.5 h-3.5" /> },
          { id: 'ont', label: 'ONT LOID', icon: <Key className="w-3.5 h-3.5" /> }
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setTab(t.id)}
            className={`py-2 px-2 rounded-xl transition flex items-center justify-center gap-1.5 ${
              tab === t.id
                ? 'bg-indigo-600 text-white shadow-md shadow-indigo-600/30'
                : 'text-slate-400 hover:text-white'
            }`}
          >
            {t.icon}
            <span>{t.label}</span>
          </button>
        ))}
      </div>

      {/* Error & Retry Banner */}
      {tabError && (
        <div className="p-3 rounded-2xl bg-rose-500/10 border border-rose-500/30 flex items-center justify-between gap-2 text-xs text-rose-300">
          <span className="flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4 shrink-0" /> {tabError}
          </span>
          <button
            type="button"
            onClick={() => loadTabData(tab)}
            className="px-2.5 py-1 rounded-xl bg-rose-500/20 hover:bg-rose-500/30 text-white font-bold flex items-center gap-1 shrink-0"
          >
            <RefreshCw className={`w-3 h-3 ${tabLoading ? 'animate-spin' : ''}`} /> Coba Lagi
          </button>
        </div>
      )}

      {/* TAB 0: WAN PPPoE Diagnostics */}
      {tab === 'wan' && (
        <div className="space-y-3">
          {wanInfo ? (
            <div className="grid grid-cols-2 gap-3 text-xs font-mono">
              {[
                { label: 'Status WAN', val: wanInfo.status || wanInfo.connection_status || 'Connected' },
                { label: 'IP Publik / WAN', val: wanInfo.ip || wanInfo.external_ip || '-' },
                { label: 'Gateway ISP', val: wanInfo.gateway || '-' },
                { label: 'DNS Server', val: wanInfo.dns || wanInfo.dns_servers || '-' },
                { label: 'Subnet Mask', val: wanInfo.subnet || wanInfo.mask || '-' },
                { label: 'Mode Koneksi', val: wanInfo.mode || wanInfo.type || 'PPPoE' }
              ].map((item, idx) => (
                <div key={idx} className="p-3.5 rounded-2xl bg-slate-950/80 border border-slate-800">
                  <span className="text-[9px] text-slate-500 uppercase block mb-0.5">{item.label}</span>
                  <span className="font-bold text-white break-all">{String(item.val)}</span>
                </div>
              ))}
            </div>
          ) : (
            <div className="p-6 text-center rounded-2xl bg-slate-950/60 border border-slate-800 text-xs text-slate-400">
              Memuat informasi sesi WAN PPPoE dari modem Huawei...
            </div>
          )}
        </div>
      )}

      {/* TAB 1: Port Mapping */}
      {tab === 'port' && (
        <div className="space-y-4">
          <form onSubmit={handleAddPort} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <input
              type="text"
              placeholder="Nama (mis: SSH)"
              value={newPortName}
              onChange={(e) => setNewPortName(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-white"
              required
            />
            <input
              type="text"
              placeholder="IP LAN (192.168...)"
              value={newInternalIp}
              onChange={(e) => setNewInternalIp(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-white font-mono"
              required
            />
            <input
              type="number"
              placeholder="Port Ext"
              value={newExternalPort}
              onChange={(e) => setNewExternalPort(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-white font-mono"
              required
            />
            <input
              type="number"
              placeholder="Port Int"
              value={newInternalPort}
              onChange={(e) => setNewInternalPort(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-2.5 py-2 text-white font-mono"
              required
            />
            <button
              type="submit"
              className="col-span-2 sm:col-span-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold transition mt-1"
            >
              + Tambah Aturan Port Forwarding
            </button>
          </form>

          <div className="space-y-2 max-h-48 overflow-y-auto">
            {ports.length > 0 ? ports.map((p, idx) => (
              <div key={idx} className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between text-xs font-mono">
                <div>
                  <span className="font-bold text-white block">{p.name || p.description || 'Rule'}</span>
                  <span className="text-[10px] text-slate-400">
                    {p.protocol || 'TCP/UDP'} {p.external_port || p.ext_port} &rarr; {p.internal_ip || p.ip}:{p.internal_port || p.int_port}
                  </span>
                </div>
                <button
                  onClick={() => handleDeletePort(p.domain || p.name)}
                  className="p-1.5 text-rose-400 hover:bg-rose-500/10 rounded-lg transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            )) : (
              <div className="text-center py-6 text-xs text-slate-500">Belum ada aturan Port Forwarding.</div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: DMZ Host */}
      {tab === 'dmz' && (
        <div className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <span className="font-bold text-white">Aktifkan DMZ Host</span>
            <input
              type="checkbox"
              checked={dmzEnabled}
              onChange={(e) => setDmzEnabled(e.target.checked)}
              className="w-4 h-4 accent-indigo-500"
            />
          </div>
          <div>
            <label className="text-[10px] font-bold text-slate-400 block mb-1 uppercase">IP Host DMZ</label>
            <input
              type="text"
              value={dmzHost}
              onChange={(e) => setDmzHost(e.target.value)}
              placeholder="Contoh: 192.168.100.184"
              className="w-full bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
            />
          </div>
          <button
            onClick={handleSaveDmz}
            className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white font-bold flex items-center justify-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" /> Simpan Pengaturan DMZ
          </button>
        </div>
      )}

      {/* TAB 3: Static DHCP */}
      {tab === 'dhcp' && (
        <div className="space-y-4">
          <form onSubmit={handleAddDhcp} className="p-4 rounded-2xl bg-slate-950/80 border border-slate-800 grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
            <input
              type="text"
              placeholder="IP Statis (mis: 192.168.100.50)"
              value={newDhcpIp}
              onChange={(e) => setNewDhcpIp(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
              required
            />
            <input
              type="text"
              placeholder="MAC (AA:BB:CC:DD:EE:FF)"
              value={newDhcpMac}
              onChange={(e) => setNewDhcpMac(e.target.value.toUpperCase())}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
              required
            />
            <button
              type="submit"
              className="sm:col-span-2 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white font-bold"
            >
              + Tambah Reservasi IP Statis
            </button>
          </form>

          <div className="space-y-2 max-h-48 overflow-y-auto">
            {dhcpList.length > 0 ? dhcpList.map((d, idx) => (
              <div key={idx} className="p-3 rounded-2xl bg-slate-950/60 border border-slate-800 flex items-center justify-between text-xs font-mono">
                <div>
                  <span className="font-bold text-white">{d.ip}</span>
                  <span className="text-[10px] text-slate-400 block">{d.mac}</span>
                </div>
                <button
                  onClick={() => handleDeleteDhcp(d.domain || d.mac)}
                  className="p-1.5 text-rose-400 hover:bg-rose-500/10 rounded-lg transition"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            )) : (
              <div className="text-center py-6 text-xs text-slate-500">Belum ada reservasi DHCP IP statis.</div>
            )}
          </div>
        </div>
      )}

      {/* TAB 4: ONT LOID */}
      {tab === 'ont' && (
        <form onSubmit={handleSaveOnt} className="p-4 rounded-2xl bg-rose-950/15 border border-rose-500/30 space-y-3 text-xs">
          {ontInfo && (
            <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 grid grid-cols-2 gap-2 font-mono text-[11px]">
              <div><span className="text-slate-500 block text-[9px]">GPON SN</span><b className="text-white">{ontInfo.sn || ontInfo.ascii_sn || '-'}</b></div>
              <div><span className="text-slate-500 block text-[9px]">Status OLT</span><b className="text-emerald-400">{ontInfo.state || ontInfo.status || 'O5'}</b></div>
            </div>
          )}
          <div className="text-[11px] text-rose-300 leading-relaxed font-semibold">
            ⚠️ PERINGATAN KRITIS: Mengubah LOID/Password ONT yang salah dapat memutus sinyal GPON Fiber optik dari OLT Telkom!
          </div>
          <div className="grid grid-cols-2 gap-2">
            <input
              type="text"
              placeholder="GPON LOID"
              value={loid}
              onChange={(e) => setLoid(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
            />
            <input
              type="password"
              placeholder="ONT Password"
              value={ontPassword}
              onChange={(e) => setOntPassword(e.target.value)}
              className="bg-slate-900 border border-slate-700 rounded-xl px-3 py-2 text-white font-mono"
            />
          </div>
          <input
            type="text"
            placeholder="Ketik tepat: SAYA PAHAM RESIKO"
            value={confirmationText}
            onChange={(e) => setConfirmationText(e.target.value)}
            className="w-full bg-slate-950 border border-rose-500/40 rounded-xl px-3 py-2 text-white font-mono"
          />
          <button
            type="submit"
            className="w-full py-2.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white font-bold"
          >
            Simpan Kredensial ONT LOID
          </button>
        </form>
      )}
    </Modal>
  );
}
