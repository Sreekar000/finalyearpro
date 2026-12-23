import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { History, Filter } from 'lucide-react';
import api, { formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';

const StrategyHistory = () => {
    const [items, setItems] = useState([]);
    const [symbol, setSymbol] = useState('');
    const [signal, setSignal] = useState('');
    const [stype, setStype] = useState('');

    const load = async () => {
        const params = { limit: 100 };
        if (symbol.trim()) params.symbol = symbol.trim().toUpperCase();
        if (signal) params.signal = signal;
        if (stype) params.strategy_type = stype;
        const res = await api.get('/strategies/history', { params });
        setItems(res.data.items || []);
    };

    useEffect(() => { load().catch(console.error); }, []);

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <History className="text-primary" /> Strategy Evaluation History
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Audit log of every rule-engine evaluation stored with exact timestamps and data sources.
                </p>
            </div>

            <div className="glass-card p-4 flex flex-wrap gap-3 items-center">
                <input className="px-3 py-2 rounded-xl bg-background border border-border text-sm uppercase"
                    placeholder="Filter symbol..." value={symbol} onChange={e => setSymbol(e.target.value)} />
                <select className="px-3 py-2 rounded-xl bg-background border border-border text-sm" value={stype} onChange={e => setStype(e.target.value)}>
                    <option value="">All Types</option>
                    <option value="custom">Custom</option>
                    <option value="predefined">Predefined</option>
                </select>
                <select className="px-3 py-2 rounded-xl bg-background border border-border text-sm" value={signal} onChange={e => setSignal(e.target.value)}>
                    <option value="">All Signals</option>
                    <option value="BUY">BUY</option>
                    <option value="SELL">SELL</option>
                    <option value="HOLD">HOLD</option>
                    <option value="INSUFFICIENT_DATA">INSUFFICIENT DATA</option>
                </select>
                <button onClick={load} className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-primary text-white text-sm font-bold">
                    <Filter size={14} /> Filter
                </button>
            </div>

            <div className="glass-card overflow-x-auto">
                <table className="w-full text-xs">
                    <thead>
                        <tr className="text-left uppercase text-foreground/45 border-b border-border/40">
                            <th className="py-3 px-4">Symbol</th>
                            <th className="py-3 px-3">Strategy</th>
                            <th className="py-3 px-3">Type</th>
                            <th className="py-3 px-3">Passed</th>
                            <th className="py-3 px-3">Signal</th>
                            <th className="py-3 px-3">Source</th>
                            <th className="py-3 px-4 text-right">Evaluated At</th>
                        </tr>
                    </thead>
                    <tbody>
                        {items.length === 0 ? (
                            <tr><td colSpan={7} className="py-10 text-center text-foreground/45">No evaluation logs recorded yet.</td></tr>
                        ) : items.map(r => (
                            <tr key={r.id} className="border-b border-border/20 hover:bg-foreground/5">
                                <td className="py-2.5 px-4"><Link to={`/stocks/${r.symbol}`} className="font-bold text-primary hover:underline">{r.symbol}</Link></td>
                                <td className="py-2.5 px-3 font-medium">{r.strategy_name}</td>
                                <td className="py-2.5 px-3 uppercase text-foreground/55">{r.strategy_type}</td>
                                <td className="py-2.5 px-3 font-mono">{r.conditions_passed}/{r.conditions_total}</td>
                                <td className="py-2.5 px-3"><SignalBadge value={r.signal} /></td>
                                <td className="py-2.5 px-3 text-foreground/55">{r.data_source || '—'}</td>
                                <td className="py-2.5 px-4 text-right text-foreground/45">{formatTimestamp(r.evaluated_at)}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
};

export default StrategyHistory;
