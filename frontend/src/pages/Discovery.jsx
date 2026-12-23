import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Compass, Filter, GitCompare } from 'lucide-react';
import api, { formatINR, formatMarketCap, formatNum, formatPct } from '../api';
import SignalBadge from '../components/SignalBadge';

const Discovery = () => {
    const [items, setItems] = useState([]);
    const [sectors, setSectors] = useState([]);
    const [loading, setLoading] = useState(true);
    const [filters, setFilters] = useState({ min_roe: '', max_pe: '', min_div_yield: '', signal: '', sector: '' });
    const [compareList, setCompareList] = useState([]);
    const [compared, setCompared] = useState([]);

    const fetchDiscovery = async () => {
        setLoading(true);
        try {
            const params = {};
            Object.entries(filters).forEach(([k, v]) => { if (v !== '') params[k] = v; });
            const res = await api.get('/stocks/discovery', { params });
            setItems(res.data.items || []);
        } catch (err) {
            console.error(err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        api.get('/stocks/sectors').then(r => setSectors(r.data.sectors || [])).catch(() => {});
        fetchDiscovery();
    }, []);

    const toggleCompare = (sym) => {
        setCompareList(prev => prev.includes(sym) ? prev.filter(s => s !== sym) : prev.length < 4 ? [...prev, sym] : prev);
    };

    const runCompare = async () => {
        if (compareList.length < 2) return;
        const res = await api.get('/stocks/compare', { params: { symbols: compareList.join(',') } });
        setCompared(res.data.stocks || []);
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <Compass className="text-primary" /> Stock Discovery
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Screen NSE equities with real fundamentals, valuation metrics, returns, and decision signals.
                </p>
            </div>

            <div className="glass-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 items-end">
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Min ROE (%)</label>
                    <input type="number" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm" placeholder="e.g. 15"
                        value={filters.min_roe} onChange={e => setFilters({ ...filters, min_roe: e.target.value })} />
                </div>
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Max P/E</label>
                    <input type="number" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm" placeholder="e.g. 25"
                        value={filters.max_pe} onChange={e => setFilters({ ...filters, max_pe: e.target.value })} />
                </div>
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Min Div Yield (%)</label>
                    <input type="number" step="0.1" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm" placeholder="e.g. 1.5"
                        value={filters.min_div_yield} onChange={e => setFilters({ ...filters, min_div_yield: e.target.value })} />
                </div>
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Signal</label>
                    <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                        value={filters.signal} onChange={e => setFilters({ ...filters, signal: e.target.value })}>
                        <option value="">All Signals</option>
                        <option value="BUY">BUY</option>
                        <option value="HOLD">HOLD</option>
                        <option value="SELL">SELL</option>
                    </select>
                </div>
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Sector</label>
                    <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                        value={filters.sector} onChange={e => setFilters({ ...filters, sector: e.target.value })}>
                        <option value="">All Sectors</option>
                        {sectors.map(s => <option key={s} value={s}>{s}</option>)}
                    </select>
                </div>
                <button onClick={fetchDiscovery} className="flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-primary text-white font-semibold text-sm hover:bg-primary-dark">
                    <Filter size={15} /> Apply Screener
                </button>
            </div>

            {compareList.length > 0 && (
                <div className="glass-card p-4 flex flex-wrap items-center justify-between gap-3 border-primary/30">
                    <div className="flex items-center gap-2 text-sm flex-wrap">
                        <GitCompare size={16} className="text-primary" />
                        <span className="font-semibold">Selected to compare ({compareList.length}/4):</span>
                        {compareList.map(s => (
                            <span key={s} className="px-2.5 py-1 rounded-full bg-primary/10 text-primary text-xs font-bold">{s}</span>
                        ))}
                    </div>
                    <div className="flex gap-2">
                        <button onClick={runCompare} disabled={compareList.length < 2} className="px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-bold disabled:opacity-50">
                            Compare Stocks
                        </button>
                        <button onClick={() => { setCompareList([]); setCompared([]); }} className="px-3 py-1.5 rounded-lg border border-border text-xs font-semibold">
                            Clear
                        </button>
                    </div>
                </div>
            )}

            {compared.length > 0 && (
                <div className="glass-card p-5 overflow-x-auto">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">Stock Comparison Matrix</h2>
                    <table className="w-full text-sm">
                        <thead>
                            <tr className="border-b border-border/40 text-left text-xs text-foreground/50">
                                <th className="py-2 pr-4">Metric</th>
                                {compared.map(s => <th key={s.symbol} className="py-2 px-3 font-black text-primary">{s.symbol}</th>)}
                            </tr>
                        </thead>
                        <tbody>
                            {[
                                ['Price', s => formatINR(s.current_price)],
                                ['Market Cap', s => formatMarketCap(s.market_cap)],
                                ['P/E Ratio', s => formatNum(s.pe_ratio, 2)],
                                ['P/B Ratio', s => formatNum(s.pb_ratio, 2)],
                                ['ROE', s => formatNum(s.roe, 2, '%')],
                                ['EPS', s => formatINR(s.eps)],
                                ['Dividend Yield', s => formatNum(s.dividend_yield, 2, '%')],
                                ['1M Return', s => formatPct(s.return_1m)],
                                ['1Y Return', s => formatPct(s.return_1y)],
                                ['RSI (14)', s => formatNum(s.rsi_14, 1)],
                                ['Signal', s => s.latest_signal ? <SignalBadge value={s.latest_signal} /> : '—'],
                            ].map(([label, fn]) => (
                                <tr key={label} className="border-b border-border/20">
                                    <td className="py-2 pr-4 font-semibold text-foreground/65">{label}</td>
                                    {compared.map(s => <td key={s.symbol} className="py-2 px-3">{fn(s)}</td>)}
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            )}

            <div className="glass-card overflow-x-auto">
                <table className="w-full text-sm">
                    <thead>
                        <tr className="text-left text-[11px] uppercase tracking-wider text-foreground/45 border-b border-border/40">
                            <th className="py-3 px-4">Compare</th>
                            <th className="py-3 px-3">Stock</th>
                            <th className="py-3 px-3">Sector</th>
                            <th className="py-3 px-3">Price</th>
                            <th className="py-3 px-3">Market Cap</th>
                            <th className="py-3 px-3">P/E</th>
                            <th className="py-3 px-3">P/B</th>
                            <th className="py-3 px-3">ROE</th>
                            <th className="py-3 px-3">Div Yield</th>
                            <th className="py-3 px-3">1Y Return</th>
                            <th className="py-3 px-4">Signal</th>
                        </tr>
                    </thead>
                    <tbody>
                        {loading ? (
                            <tr><td colSpan={11} className="py-10 text-center text-foreground/45">Loading screener...</td></tr>
                        ) : items.length === 0 ? (
                            <tr><td colSpan={11} className="py-10 text-center text-foreground/45">No matching stocks. Sync live data from Dashboard first.</td></tr>
                        ) : items.map(row => (
                            <tr key={row.symbol} className="border-b border-border/20 hover:bg-foreground/5">
                                <td className="py-3 px-4">
                                    <input type="checkbox" checked={compareList.includes(row.symbol)} onChange={() => toggleCompare(row.symbol)} className="rounded" />
                                </td>
                                <td className="py-3 px-3">
                                    <Link to={`/stocks/${row.symbol}`} className="font-bold text-primary hover:underline">{row.symbol}</Link>
                                    <p className="text-[11px] text-foreground/45 truncate max-w-[180px]">{row.company_name}</p>
                                </td>
                                <td className="py-3 px-3 text-xs text-foreground/65">{row.sector || '—'}</td>
                                <td className="py-3 px-3 font-semibold">{formatINR(row.current_price)}</td>
                                <td className="py-3 px-3">{formatMarketCap(row.market_cap)}</td>
                                <td className="py-3 px-3">{formatNum(row.pe_ratio, 1)}</td>
                                <td className="py-3 px-3">{formatNum(row.pb_ratio, 2)}</td>
                                <td className="py-3 px-3">{formatNum(row.roe, 1, '%')}</td>
                                <td className="py-3 px-3">{formatNum(row.dividend_yield, 2, '%')}</td>
                                <td className={`py-3 px-3 font-semibold ${(row.return_1y || 0) >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatPct(row.return_1y)}</td>
                                <td className="py-3 px-4">{row.latest_signal ? <SignalBadge value={row.latest_signal} /> : '—'}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
};

export default Discovery;
