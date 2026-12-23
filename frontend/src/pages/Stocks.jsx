import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Database, Search, RefreshCw, ChevronLeft, ChevronRight, ArrowUpDown } from 'lucide-react';
import api, { formatINR, formatMarketCap, formatNum, formatPct, formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';

const Stocks = () => {
    const [data, setData] = useState({ items: [], total: 0, page: 1, total_pages: 1 });
    const [sectors, setSectors] = useState([]);
    const [q, setQ] = useState('');
    const [sector, setSector] = useState('');
    const [minPrice, setMinPrice] = useState('');
    const [maxPe, setMaxPe] = useState('');
    const [onlyData, setOnlyData] = useState(false);
    const [sortBy, setSortBy] = useState('symbol');
    const [sortDir, setSortDir] = useState('asc');
    const [page, setPage] = useState(1);
    const [loading, setLoading] = useState(true);
    const [syncing, setSyncing] = useState(false);

    const loadStocks = async (p = page) => {
        setLoading(true);
        try {
            const params = { page: p, page_size: 25, sort_by: sortBy, sort_dir: sortDir, only_with_data: onlyData };
            if (q.trim()) params.q = q.trim();
            if (sector) params.sector = sector;
            if (minPrice !== '') params.min_price = minPrice;
            if (maxPe !== '') params.max_pe = maxPe;
            const res = await api.get('/stocks/universe', { params });
            setData(res.data);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        api.get('/stocks/sectors').then(r => setSectors(r.data.sectors || [])).catch(() => {});
    }, []);

    useEffect(() => {
        const timer = setTimeout(() => loadStocks(page), 200);
        return () => clearTimeout(timer);
    }, [q, sector, minPrice, maxPe, onlyData, sortBy, sortDir, page]);

    const toggleSort = (field) => {
        if (sortBy === field) {
            setSortDir(d => d === 'asc' ? 'desc' : 'asc');
        } else {
            setSortBy(field);
            setSortDir(field === 'symbol' ? 'asc' : 'desc');
        }
        setPage(1);
    };

    const handleSync = async () => {
        setSyncing(true);
        try {
            await api.post('/stocks/universe/sync');
            await loadStocks(1);
            setPage(1);
        } finally {
            setSyncing(false);
        }
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-black flex items-center gap-2.5">
                        <Database className="text-primary" /> All NSE Listed Stocks
                    </h1>
                    <p className="text-sm text-foreground/55 mt-1">
                        {data.total.toLocaleString('en-IN')} equities synced dynamically from official NSE EQUITY_L.csv
                    </p>
                </div>
                <button
                    onClick={handleSync}
                    disabled={syncing}
                    className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary text-white text-sm font-semibold hover:bg-primary-dark disabled:opacity-60"
                >
                    <RefreshCw size={15} className={syncing ? 'animate-spin' : ''} />
                    <span>{syncing ? 'Refreshing NSE List...' : 'Refresh NSE Master'}</span>
                </button>
            </div>

            <div className="glass-card p-4 grid grid-cols-1 md:grid-cols-6 gap-3 items-center">
                <div className="relative md:col-span-2">
                    <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-foreground/40" />
                    <input
                        type="text"
                        placeholder="Search NSE symbol or company name..."
                        className="w-full pl-9 pr-3 py-2 rounded-xl bg-background border border-border text-sm"
                        value={q}
                        onChange={e => { setQ(e.target.value); setPage(1); }}
                    />
                </div>
                <select className="px-3 py-2 rounded-xl bg-background border border-border text-sm" value={sector} onChange={e => { setSector(e.target.value); setPage(1); }}>
                    <option value="">All Sectors</option>
                    {sectors.map(s => <option key={s} value={s}>{s}</option>)}
                </select>
                <input type="number" placeholder="Min Price (₹)" className="px-3 py-2 rounded-xl bg-background border border-border text-sm" value={minPrice} onChange={e => { setMinPrice(e.target.value); setPage(1); }} />
                <input type="number" placeholder="Max P/E" className="px-3 py-2 rounded-xl bg-background border border-border text-sm" value={maxPe} onChange={e => { setMaxPe(e.target.value); setPage(1); }} />
                <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
                    <input type="checkbox" checked={onlyData} onChange={e => { setOnlyData(e.target.checked); setPage(1); }} />
                    <span>With live data only</span>
                </label>
            </div>

            <div className="glass-card overflow-x-auto">
                <table className="w-full text-sm">
                    <thead>
                        <tr className="text-left text-[11px] uppercase tracking-wider text-foreground/45 border-b border-border/40">
                            {[
                                ['symbol', 'Symbol / Company'],
                                ['current_price', 'Price'],
                                ['return_1d', '1D %'],
                                ['return_1m', '1M %'],
                                ['market_cap', 'Market Cap'],
                                ['pe_ratio', 'P/E'],
                                ['roe', 'ROE'],
                                ['rsi_14', 'RSI'],
                            ].map(([field, label]) => (
                                <th key={field} className="py-3 px-3 cursor-pointer hover:text-foreground select-none" onClick={() => toggleSort(field)}>
                                    <span className="inline-flex items-center gap-1">{label} <ArrowUpDown size={11} /></span>
                                </th>
                            ))}
                            <th className="py-3 px-3">Signal</th>
                            <th className="py-3 px-3 text-right">Source / Updated</th>
                        </tr>
                    </thead>
                    <tbody>
                        {loading ? (
                            <tr><td colSpan={10} className="py-10 text-center text-foreground/45">Loading NSE equities...</td></tr>
                        ) : data.items.length === 0 ? (
                            <tr><td colSpan={10} className="py-10 text-center text-foreground/45">No NSE stocks found. Click "Refresh NSE Master" to sync dynamically.</td></tr>
                        ) : data.items.map(s => (
                            <tr key={s.symbol} className="border-b border-border/20 hover:bg-foreground/5">
                                <td className="py-3 px-3">
                                    <Link to={`/stocks/${s.symbol}`} className="font-bold text-primary hover:underline">{s.symbol}</Link>
                                    <p className="text-[11px] text-foreground/45 truncate max-w-[220px]">{s.company_name}</p>
                                </td>
                                <td className="py-3 px-3 font-semibold">{formatINR(s.current_price)}</td>
                                <td className={`py-3 px-3 font-semibold ${(s.return_1d || 0) >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatPct(s.return_1d)}</td>
                                <td className={`py-3 px-3 ${(s.return_1m || 0) >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatPct(s.return_1m)}</td>
                                <td className="py-3 px-3">{formatMarketCap(s.market_cap)}</td>
                                <td className="py-3 px-3">{formatNum(s.pe_ratio, 1)}</td>
                                <td className="py-3 px-3">{formatNum(s.roe, 1, '%')}</td>
                                <td className="py-3 px-3">{formatNum(s.rsi_14, 1)}</td>
                                <td className="py-3 px-3">{s.latest_signal ? <SignalBadge value={s.latest_signal} /> : '—'}</td>
                                <td className="py-3 px-3 text-right text-[11px] text-foreground/45">
                                    <div>{s.data_source}</div>
                                    <div>{formatTimestamp(s.last_updated)}</div>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {/* Pagination */}
            <div className="flex items-center justify-between text-sm">
                <span className="text-foreground/55">
                    Page <strong>{data.page}</strong> of <strong>{data.total_pages}</strong> ({data.total.toLocaleString('en-IN')} stocks)
                </span>
                <div className="flex gap-2">
                    <button disabled={page <= 1} onClick={() => setPage(p => Math.max(1, p - 1))}
                        className="flex items-center gap-1 px-3 py-1.5 rounded-xl border border-border bg-card disabled:opacity-40">
                        <ChevronLeft size={16} /> Prev
                    </button>
                    <button disabled={page >= data.total_pages} onClick={() => setPage(p => p + 1)}
                        className="flex items-center gap-1 px-3 py-1.5 rounded-xl border border-border bg-card disabled:opacity-40">
                        Next <ChevronRight size={16} />
                    </button>
                </div>
            </div>
        </div>
    );
};

export default Stocks;
