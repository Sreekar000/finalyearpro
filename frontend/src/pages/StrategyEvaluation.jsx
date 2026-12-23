import React, { useState } from 'react';
import { CheckSquare, Play, RefreshCw } from 'lucide-react';
import api, { formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';

const StrategyEvaluation = () => {
    const [symbol, setSymbol] = useState('RELIANCE');
    const [refresh, setRefresh] = useState(false);
    const [loading, setLoading] = useState(false);
    const [result, setResult] = useState(null);
    const [error, setError] = useState('');

    const runEval = async (e) => {
        e.preventDefault();
        if (!symbol.trim()) return;
        setLoading(true);
        setError('');
        try {
            const res = await api.post('/strategies/evaluate', {
                symbol: symbol.trim().toUpperCase(),
                strategy_type: 'all',
                refresh_data: refresh,
            });
            setResult(res.data);
        } catch (err) {
            setError(err.response?.data?.detail || 'Evaluation failed.');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <CheckSquare className="text-primary" /> Rule Evaluation Engine
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Evaluate every active custom and predefined strategy rule against real NSE data. Missing inputs return INSUFFICIENT DATA.
                </p>
            </div>

            <form onSubmit={runEval} className="glass-card p-5 flex flex-wrap items-end gap-4">
                <div className="flex-1 min-w-[200px]">
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">NSE Symbol</label>
                    <input className="w-full mt-1 px-3 py-2.5 rounded-xl bg-background border border-border text-sm font-bold uppercase"
                        placeholder="e.g. RELIANCE, TCS, INFY, POLYCAB" value={symbol} onChange={e => setSymbol(e.target.value)} />
                </div>
                <label className="flex items-center gap-2 text-xs font-semibold pb-2.5 cursor-pointer">
                    <input type="checkbox" checked={refresh} onChange={e => setRefresh(e.target.checked)} />
                    Force live data refresh
                </label>
                <button type="submit" disabled={loading} className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark disabled:opacity-60">
                    {loading ? <RefreshCw size={16} className="animate-spin" /> : <Play size={16} />}
                    {loading ? 'Evaluating...' : 'Evaluate Rules'}
                </button>
            </form>

            {error && <div className="px-4 py-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-500 text-sm">{error}</div>}

            {result && (
                <div className="space-y-4">
                    <div className="text-xs text-foreground/55 px-1">
                        Evaluated <strong>{result.symbol}</strong> • Data Source: <strong>{result.data_source || 'N/A'}</strong> • Timestamp: {formatTimestamp(result.data_timestamp)}
                    </div>

                    {(result.evaluations || []).map((ev, idx) => (
                        <div key={idx} className="glass-card p-5 space-y-3">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                                <div>
                                    <div className="flex items-center gap-2">
                                        <h3 className="font-black text-base">{ev.strategy_name}</h3>
                                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-foreground/10 uppercase font-bold">{ev.strategy_type}</span>
                                    </div>
                                    <p className="text-xs text-foreground/50 mt-0.5">
                                        Passed {ev.conditions_passed} / {ev.conditions_total} conditions ({ev.logical_operator})
                                    </p>
                                </div>
                                <SignalBadge value={ev.signal} size="lg" />
                            </div>

                            <div className="overflow-x-auto">
                                <table className="w-full text-xs">
                                    <thead>
                                        <tr className="text-left uppercase text-foreground/45 border-b border-border/40">
                                            <th className="py-2 pr-3">Condition</th>
                                            <th className="py-2 px-2">Actual Value</th>
                                            <th className="py-2 px-2">Expected Threshold</th>
                                            <th className="py-2 pl-2 text-right">Status</th>
                                        </tr>
                                    </thead>
                                    <tbody>
                                        {(ev.condition_results || []).map((c, ci) => (
                                            <tr key={ci} className="border-b border-border/20">
                                                <td className="py-2 pr-3 font-medium">{c.label}</td>
                                                <td className="py-2 px-2 font-mono">{c.actual !== null && c.actual !== undefined ? c.actual : 'N/A'}</td>
                                                <td className="py-2 px-2 font-mono">{c.operator} {c.expected !== null && c.expected !== undefined ? c.expected : c.compare_to_indicator}</td>
                                                <td className="py-2 pl-2 text-right"><SignalBadge value={c.status} /></td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                        </div>
                    ))}
                </div>
            )}
        </div>
    );
};

export default StrategyEvaluation;
