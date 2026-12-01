// frontend/src/components/modals/TopologyModal.jsx
import React, { useState, useEffect } from 'react';
import { useApp } from '../../context/AppContext';
import { Modal } from '../common/Modal';
import { Share2, Globe, Activity, Server, Wifi, Cable, RefreshCw, AlertTriangle } from 'lucide-react';
import { advancedApi } from '../../api/advancedApi';

export function TopologyModal() {
  const { activeModal, setActiveModal, routerData, setSelectedDevice } = useApp();
  const [topology, setTopology] = useState(null);
  const [isLoading, setIsLoading] = useState(false);

  const fetchTopology = async () => {
    setIsLoading(true);
    try {
      const data = await advancedApi.getTopology();
      setTopology(data);
    } catch (e) {
      console.warn('Topology error:', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (activeModal === 'topology') {
      fetchTopology();
    }
  }, [activeModal]);

  const nodes = topology?.nodes || [];
  const edges = topology?.edges || [];
  const devices = nodes.filter((n) => n.type === 'device');

  const getDevicesUnder = (parentId) => {
    const childIds = new Set(edges.filter((e) => e.from === parentId).map((e) => e.to));
    return devices.filter((d) => childIds.has(d.id));
  };

  const gponNode = nodes.find((n) => n.id === 'gpon');
  const routerNode = nodes.find((n) => n.id === 'router');
  const agentNode = nodes.find((n) => n.id === 'agent');
  const radioGroups = [
    { id: 'radio_5g', title: 'Wi-Fi 5 GHz (Ultra-Fast)', color: 'border-indigo-500/30 bg-indigo-950/20', accent: 'text-indigo-400', icon: <Wifi className="w-4 h-4 text-indigo-400" /> },
    { id: 'radio_2g', title: 'Wi-Fi 2.4 GHz (Jangkauan Luas)', color: 'border-amber-500/30 bg-amber-950/15', accent: 'text-amber-400', icon: <Wifi className="w-4 h-4 text-amber-400" /> },
    { id: 'radio_eth', title: 'Gigabit Ethernet (LAN)', color: 'border-cyan-500/30 bg-cyan-950/20', accent: 'text-cyan-400', icon: <Cable className="w-4 h-4 text-cyan-400" /> }
  ];

  const handleOpenDevice = (mac) => {
    const found = (routerData?.devices || []).find((d) => String(d.mac || '').toUpperCase() === String(mac || '').toUpperCase());
    if (found) {
      setSelectedDevice(found);
      setActiveModal('deviceDetail');
    }
  };

  return (
    <Modal
      isOpen={activeModal === 'topology'}
      onClose={() => setActiveModal(null)}
      title="Peta Topologi Jaringan & Signal Heatmap"
      subtitle="Visualisasi jalur koneksi Internet, GPON Fiber, Gateway Huawei, dan kualitas sinyal perangkat"
      icon={<Share2 className="w-5 h-5 text-sky-400" />}
      maxWidth="max-w-3xl"
    >
      <div className="flex items-center justify-between text-xs">
        <span className="text-slate-400">
          Total Perangkat Terpetakan: <b className="text-white">{topology?.total_devices ?? devices.length} Unit</b>
        </span>
        <button
          onClick={fetchTopology}
          disabled={isLoading}
          className="px-3 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-sky-400 font-bold flex items-center gap-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} /> Segarkan Peta
        </button>
      </div>

      {/* Backbone Chain: Cloud -> Fiber -> Huawei -> Pi Agent */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
        <div className="p-3 rounded-2xl bg-sky-950/30 border border-sky-500/30 text-xs">
          <div className="flex items-center gap-1.5 text-sky-400 font-bold mb-1">
            <Globe className="w-4 h-4" /> Internet Cloud
          </div>
          <span className="text-[10px] text-emerald-400 font-mono">Dual-ISP Gateway</span>
        </div>

        <div className="p-3 rounded-2xl bg-emerald-950/25 border border-emerald-500/30 text-xs">
          <div className="flex items-center gap-1.5 text-emerald-400 font-bold mb-1">
            <Activity className="w-4 h-4" /> Fiber GPON
          </div>
          <span className="text-[10px] text-slate-300 font-mono">{gponNode?.rx_power || '-- dBm'}</span>
        </div>

        <div className="p-3 rounded-2xl bg-indigo-950/30 border border-indigo-500/30 text-xs">
          <div className="flex items-center gap-1.5 text-indigo-400 font-bold mb-1">
            <Server className="w-4 h-4" /> Huawei ONT
          </div>
          <span className="text-[10px] text-slate-300 font-mono">{routerNode?.ip || '192.168.100.1'}</span>
        </div>

        <div className="p-3 rounded-2xl bg-pink-950/25 border border-pink-500/30 text-xs">
          <div className="flex items-center gap-1.5 text-pink-400 font-bold mb-1">
            <Server className="w-4 h-4" /> Raspberry Pi
          </div>
          <span className="text-[10px] text-slate-300 font-mono">{agentNode?.status || 'Online'}</span>
        </div>
      </div>

      {/* Radio & LAN Branches with RSSI Signal Heatmap */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        {radioGroups.map((grp) => {
          const children = getDevicesUnder(grp.id);
          return (
            <div key={grp.id} className={`p-3.5 rounded-2xl border space-y-2.5 ${grp.color}`}>
              <div className="flex items-center justify-between border-b border-slate-800/80 pb-2">
                <span className="text-xs font-bold text-white flex items-center gap-1.5">
                  {grp.icon} {grp.title}
                </span>
                <span className={`text-[10px] font-mono font-bold ${grp.accent}`}>{children.length}</span>
              </div>

              <div className="space-y-1.5 max-h-60 overflow-y-auto pr-1">
                {children.length > 0 ? children.map((dev) => {
                  const weak = dev.rssi !== undefined && dev.rssi < -78;
                  const rssiColor = dev.is_blocked
                    ? 'text-rose-400'
                    : weak
                    ? 'text-amber-400'
                    : 'text-emerald-400';

                  return (
                    <button
                      key={dev.id}
                      type="button"
                      onClick={() => handleOpenDevice(dev.mac)}
                      className="w-full text-left p-2.5 rounded-xl bg-slate-950/80 hover:bg-slate-900 border border-slate-800 transition"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white truncate">{dev.label}</span>
                        <span className={`text-[10px] font-mono font-bold shrink-0 ${rssiColor}`}>
                          {dev.is_blocked ? 'BLOKIR' : `${dev.rssi ?? '-'} dBm`}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-[10px] text-slate-400 font-mono mt-0.5">
                        <span>{dev.ip}</span>
                        {weak && !dev.is_blocked ? (
                          <span className="text-amber-400 flex items-center gap-0.5"><AlertTriangle className="w-2.5 h-2.5" /> Lemah</span>
                        ) : (
                          <span>{dev.signal_quality || 'Stabil'}</span>
                        )}
                      </div>
                    </button>
                  );
                }) : (
                  <div className="text-center py-6 text-[11px] text-slate-500">Tidak ada perangkat</div>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Modal>
  );
}
