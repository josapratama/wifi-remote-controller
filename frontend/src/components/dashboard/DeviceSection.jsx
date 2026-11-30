// frontend/src/components/dashboard/DeviceSection.jsx
import React, { useState, useMemo } from 'react';
import { useApp } from '../../context/AppContext';
import { DeviceCard } from '../devices/DeviceCard';
import { Search, Filter, Laptop, Users, ShieldAlert } from 'lucide-react';
import { DEVICE_GROUPS } from '../../utils/constants';

export function DeviceSection() {
  const { routerData } = useApp();
  const [searchQuery, setSearchQuery] = useState('');
  const [activeGroup, setActiveGroup] = useState('all');

  const devices = routerData?.devices || [];

  // Filtered devices
  const filteredDevices = useMemo(() => {
    return devices.filter((d) => {
      const name = (d.name || d.hostname || '').toLowerCase();
      const ip = (d.ip || '').toLowerCase();
      const mac = (d.mac || '').toLowerCase();
      const query = searchQuery.toLowerCase().trim();

      const matchesSearch = !query || name.includes(query) || ip.includes(query) || mac.includes(query);

      if (!matchesSearch) return false;

      if (activeGroup === 'all') return true;
      if (activeGroup === 'blocked') return d.is_blocked;
      if (activeGroup === 'keluarga') return d.group === 'keluarga';
      if (activeGroup === 'iot') return d.group === 'iot';
      if (activeGroup === 'tamu') return d.group === 'tamu';

      return true;
    });
  }, [devices, searchQuery, activeGroup]);

  return (
    <div className="space-y-4">
      {/* Search Bar & Group Filter Tabs */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-slate-900/50 p-3 sm:p-4 rounded-3xl border border-slate-800/80">
        {/* Search */}
        <div className="relative flex-1 max-w-md">
          <Search className="w-4 h-4 absolute left-3.5 top-3 text-slate-500" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Cari nama perangkat, IP, atau MAC..."
            className="w-full bg-slate-950/80 border border-slate-800 rounded-2xl pl-10 pr-4 py-2 text-xs sm:text-sm text-white placeholder-slate-500 focus:outline-none focus:border-sky-500 transition"
          />
        </div>

        {/* Filter Tabs */}
        <div className="flex items-center gap-1 overflow-x-auto pb-1 sm:pb-0 scrollbar-none">
          {DEVICE_GROUPS.map((g) => {
            const count = g.id === 'all'
              ? devices.length
              : g.id === 'blocked'
              ? devices.filter((d) => d.is_blocked).length
              : devices.filter((d) => d.group === g.id).length;

            return (
              <button
                key={g.id}
                onClick={() => setActiveGroup(g.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition flex items-center gap-1.5 ${
                  activeGroup === g.id
                    ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30'
                    : 'text-slate-400 hover:text-white bg-slate-950/40 hover:bg-slate-900'
                }`}
              >
                <span>{g.label}</span>
                <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-slate-800 text-slate-300">
                  {count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Device Grid */}
      {filteredDevices.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredDevices.map((device) => (
            <DeviceCard key={device.mac} device={device} />
          ))}
        </div>
      ) : (
        <div className="text-center py-12 px-4 rounded-3xl bg-slate-900/40 border border-slate-800/60">
          <Users className="w-8 h-8 text-slate-600 mx-auto mb-2" />
          <h4 className="text-sm font-bold text-slate-300">Tidak ada perangkat ditemukan</h4>
          <p className="text-xs text-slate-500 mt-0.5">
            Coba ubah kata kunci pencarian atau pilih tab filter lain.
          </p>
        </div>
      )}
    </div>
  );
}
