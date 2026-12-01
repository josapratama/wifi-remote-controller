// frontend/src/components/dashboard/DeviceSection.jsx
import React, { useState, useMemo } from 'react';
import { useApp } from '../../context/AppContext';
import { DeviceCard } from '../devices/DeviceCard';
import { Search, Laptop, ArrowUpDown } from 'lucide-react';
import { DEVICE_GROUPS } from '../../utils/constants';

export function DeviceSection() {
  const { routerData } = useApp();
  const [searchQuery, setSearchQuery] = useState('');
  const [activeGroup, setActiveGroup] = useState('all');
  const [sortBy, setSortBy] = useState('status'); // 'status' | 'name' | 'rssi' | 'band'

  const devices = routerData?.devices || [];

  const filteredDevices = useMemo(() => {
    const list = devices.filter((d) => {
      const name = (d.custom_name || d.name || d.hostname || '').toLowerCase();
      const ip = (d.ip || '').toLowerCase();
      const mac = (d.mac || '').toLowerCase();
      const vendor = (d.vendor || '').toLowerCase();
      const query = searchQuery.toLowerCase().trim();

      const matchesSearch = !query || name.includes(query) || ip.includes(query) || mac.includes(query) || vendor.includes(query);
      if (!matchesSearch) return false;

      if (activeGroup === 'all') return true;
      if (activeGroup === 'blocked') return Boolean(d.is_blocked);
      return d.group === activeGroup;
    });

    return [...list].sort((a, b) => {
      if (sortBy === 'name') {
        const na = (a.custom_name || a.name || a.hostname || '').toLowerCase();
        const nb = (b.custom_name || b.name || b.hostname || '').toLowerCase();
        return na.localeCompare(nb);
      }
      if (sortBy === 'rssi') {
        return (b.rssi ?? -100) - (a.rssi ?? -100);
      }
      if (sortBy === 'band') {
        return String(b.band || '').localeCompare(String(a.band || ''));
      }
      // Default 'status': Active first, VIP first, then by name
      if (Boolean(a.is_blocked) !== Boolean(b.is_blocked)) {
        return a.is_blocked ? 1 : -1;
      }
      if (Boolean(a.is_vip) !== Boolean(b.is_vip)) {
        return a.is_vip ? -1 : 1;
      }
      const na = (a.custom_name || a.name || a.hostname || '').toLowerCase();
      const nb = (b.custom_name || b.name || b.hostname || '').toLowerCase();
      return na.localeCompare(nb);
    });
  }, [devices, searchQuery, activeGroup, sortBy]);

  return (
    <div className="space-y-4">
      {/* Search Bar, Sort & Group Filter Tabs */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-3 bg-slate-900/50 p-3 sm:p-4 rounded-3xl border border-slate-800/80">
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 flex-1">
          {/* Search */}
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 absolute left-3.5 top-2.5 text-slate-500" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Cari nama perangkat, IP, MAC, atau vendor..."
              className="w-full bg-slate-950/80 border border-slate-800 rounded-2xl pl-10 pr-4 py-2 text-xs sm:text-sm text-white placeholder-slate-500 focus:outline-none focus:border-sky-500 transition"
            />
          </div>

          {/* Sort Dropdown */}
          <div className="flex items-center gap-1.5 bg-slate-950/80 border border-slate-800 rounded-2xl px-3 py-1.5 shrink-0">
            <ArrowUpDown className="w-3.5 h-3.5 text-slate-400" />
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="bg-transparent text-xs font-semibold text-slate-300 focus:outline-none cursor-pointer"
            >
              <option value="status" className="bg-slate-900">Urut: Status & VIP</option>
              <option value="rssi" className="bg-slate-900">Urut: Sinyal Terkuat</option>
              <option value="name" className="bg-slate-900">Urut: Nama (A-Z)</option>
              <option value="band" className="bg-slate-900">Urut: Frekuensi Band</option>
            </select>
          </div>
        </div>

        {/* Filter Tabs */}
        <div className="flex items-center gap-1 overflow-x-auto pb-1 lg:pb-0 scrollbar-none">
          {DEVICE_GROUPS.map((g) => {
            const count = g.id === 'all'
              ? devices.length
              : g.id === 'blocked'
              ? devices.filter((d) => d.is_blocked).length
              : devices.filter((d) => d.group === g.id).length;

            const isActive = activeGroup === g.id;

            return (
              <button
                key={g.id}
                onClick={() => setActiveGroup(g.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap transition flex items-center gap-1.5 ${
                  isActive
                    ? 'bg-sky-600 text-white shadow-md shadow-sky-600/30'
                    : 'bg-slate-950/60 text-slate-400 hover:text-white border border-slate-800'
                }`}
              >
                <span>{g.label}</span>
                <span className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                  isActive ? 'bg-white/20 text-white' : 'bg-slate-800 text-slate-400'
                }`}>
                  {count}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Devices Grid */}
      {filteredDevices.length > 0 ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredDevices.map((device) => (
            <DeviceCard key={device.mac || device.ip} device={device} />
          ))}
        </div>
      ) : (
        <div className="p-12 text-center rounded-3xl bg-slate-900/40 border border-slate-800/80 space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-slate-800/80 mx-auto flex items-center justify-center text-slate-500">
            <Laptop className="w-6 h-6" />
          </div>
          <h4 className="text-sm font-bold text-slate-300">Tidak ada perangkat ditemukan</h4>
          <p className="text-xs text-slate-500 max-w-sm mx-auto">
            {searchQuery
              ? `Tidak ada hasil pencarian untuk "${searchQuery}".`
              : 'Belum ada perangkat dalam kategori ini.'}
          </p>
        </div>
      )}
    </div>
  );
}
