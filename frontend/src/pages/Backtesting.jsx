import React, { useEffect, useState } from 'react';
import { LineChart as LineChartIcon, Play, RefreshCw, Trash2 } from 'lucide-react';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts';
import api, { formatINR, formatNum, formatPct } from '../api';
import { StatCard } from '../components/SignalBadge';

const Backtesting = () => {
    const [predefined, setPredefined] = useState([]);
    const [custom, setCustom] = useState([]);
    const [history, setHistory] = useState([]);
    const [activeBt, setActiveBt] = useState(null);
    const [running, setRunning] = useState(false);
    const [error, setError] = useState('');
    const [form, setForm] = useState({
        symbol: 'RELIANCE',
        strategy_type: 'predefined',
        predefined_code: 'ma_crossover',
        strategy_id: '',
        initial_capital: 100000,
        brokerage_pct: 0.05,
        tax_pct: 0.10,
        slippage_pct: 0.05,
        start_date: '',
        end_date: '',
    });

    const loadMeta = async () => {
        const [pRes, cRes, hRes] = await Promise.all([
            api.get('/strategies/predefined'),
            api.get('/strategies/custom'),
            api.get('/backtest/results'),
        ]);
        setPredefined(pRes.data.strategies || []);
        setCustom(cRes.data.strategies || []);
        setHistory(hRes.data.items || []);
    };

    useEffect(() => { loadMeta().catch(console.error); }, []);

    const handleRun = async (e) => {
        e.preventDefault();
        setRunning(true);
        setError('');
        try {
            const payload = {
                symbol: form.symbol.trim().toUpperCase(),
                strategy_type: form.strategy_type,
                predefined_code: form.strategy_type === 'predefined' ? form.predefined_code : null,
                strategy_id: form.strategy_type === 'custom' ? Number(form.strategy_id) : null,
                initial_capital: Number(form.initial_capital),
                brokerage_pct: Number(form.brokerage_pct),
                tax_pct: Number(form.tax_pct),
                slippage_pct: Number(form.slippage_pct),
                benchmark_symbol: '^NSEI',
            };
            if (form.start_date) payload.start_date = form.start_date;
            if (form.end_date) payload.end_date = form.end_date;
            const res = await api.post('/backtest/run', payload);
            setActiveBt(res.data);
            await loadMeta();
        } catch (err) {
            setError(err.response?.data?.detail || 'Backtest failed.');
        } finally {
            setRunning(false);
        }
    };

    const viewSaved = async (id) => {
        const res = await api.get(`/backtest/results/${id}`);
        setActiveBt(res.data);
    };

    const deleteSaved = async (id) => {
        await api.delete(`/backtest/results/${id}`);
        if (activeBt?.id === id) setActiveBt(null);
        await loadMeta();
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <LineChartIcon className="text-primary" /> Historical Backtesting
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Causal next-open execution with brokerage, taxes, slippage, and NIFTY 50 benchmark comparison.
                </p>
            </div>

            <form onSubmit={handleRun} className="glass-card p-5 space-y-4">
                <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">NSE Symbol</label>
                        <input required className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm font-bold uppercase"
                            value={form.symbol} onChange={e => setForm({ ...form, symbol: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Strategy Type</label>
                        <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.strategy_type} onChange={e => setForm({ ...form, strategy_type: e.target.value })}>
                            <option value="predefined">Predefined Strategy</option>
                            <option value="custom">Custom User Strategy</option>
                        </select>
                    </div>
                    <div className="md:col-span-2">
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Strategy</label>
                        {form.strategy_type === 'predefined' ? (
                            <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                                value={form.predefined_code} onChange={e => setForm({ ...form, predefined_code: e.target.value })}>
                                {predefined.map(s => <option key={s.code} value={s.code}>{s.name}</option>)}
                            </select>
                        ) : (
                            <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                                value={form.strategy_id} onChange={e => setForm({ ...form, strategy_id: e.target.value })}>
                                <option value="">Select custom strategy...</option>
                                {custom.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                            </select>
                        )}
                    </div>
                </div>

                <div className="grid grid-cols-2 md:grid-cols-6 gap-3 items-end">
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Capital (₹)</label>
                        <input type="number" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.initial_capital} onChange={e => setForm({ ...form, initial_capital: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Brokerage %</label>
                        <input type="number" step="0.01" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.brokerage_pct} onChange={e => setForm({ ...form, brokerage_pct: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Tax %</label>
                        <input type="number" step="0.01" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.tax_pct} onChange={e => setForm({ ...form, tax_pct: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Slippage %</label>
                        <input type="number" step="0.01" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.slippage_pct} onChange={e => setForm({ ...form, slippage_pct: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Start Date</label>
                        <input type="date" className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.start_date} onChange={e => setForm({ ...form, start_date: e.target.value })} />
                    </div>
                    <button type="submit" disabled={running} className="flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark disabled:opacity-60">
                        {running ? <RefreshCw size={15} className="animate-spin" /> : <Play size={15} />}
                        {running ? 'Running...' : 'Run Backtest'}
                    </button>
                </div>
            </form>

            {error && <div className="px-4 py-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-500 text-sm">{error}</div>}

            {activeBt && (
                <div className="space-y-5">
                    <div className="grid grid-cols-2 lg:grid-cols-6 gap-4">
                        <StatCard title="Total Return" value={formatPct(activeBt.total_return_pct)} subtitle={`Final ${formatINR(activeBt.final_capital, 0)}`} accent={activeBt.total_return_pct >= 0 ? 'emerald' : 'red'} />
                        <StatCard title="NIFTY 50" value={formatPct(activeBt.benchmark_return_pct)} subtitle={`Alpha ${formatPct(activeBt.alpha_pct)}`} accent="primary" />
                        <StatCard title="CAGR" value={formatPct(activeBt.cagr_pct)} accent="indigo" />
                        <StatCard title="Max Drawdown" value={formatPct(activeBt.max_drawdown_pct)} accent="red" />
                        <StatCard title="Win Rate" value={formatNum(activeBt.win_rate_pct, 1, '%')} subtitle={`${activeBt.winning_trades}/${activeBt.total_trades} trades`} accent="emerald" />
                        <StatCard title="Sharpe / PF" value={formatNum(activeBt.sharpe_ratio, 2)} subtitle={`Profit Factor ${formatNum(activeBt.profit_factor, 2)}`} accent="amber" />
                    </div>

                    <div className="glass-card p-5 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">
                                Equity Curve: {activeBt.symbol} — {activeBt.strategy_name}
                            </h2>
                            <span className="text-xs text-foreground/50">{activeBt.start_date} to {activeBt.end_date}</span>
                        </div>
                        <div className="h-72">
                            <ResponsiveContainer width="100%" height="100%">
                                <LineChart data={activeBt.equity_curve || []}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                                    <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={25} />
                                    <YAxis tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                                    <Tooltip />
                                    <Legend />
                                    <Line type="monotone" dataKey="equity" stroke="#10b981" dot={false} strokeWidth={2} name="Strategy Equity (₹)" />
                                    <Line type="monotone" dataKey="benchmark" stroke="#3b82f6" dot={false} strokeWidth={1.6} strokeDasharray="4 4" name="NIFTY 50 Equivalent (₹)" />
                                </LineChart>
                            </ResponsiveContainer>
                        </div>
                        {activeBt.notes && <p className="text-[11px] text-amber-500/90 bg-amber-500/10 px-3 py-2 rounded-lg">{activeBt.notes}</p>}
                    </div>

                    {(activeBt.trades || []).length > 0 && (
                        <div className="glass-card p-5 overflow-x-auto">
                            <h3 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">Executed Trade Ledger ({activeBt.trades.length})</h3>
                            <table className="w-full text-xs">
                                <thead>
                                    <tr className="text-left text-foreground/45 border-b border-border/40">
                                        <th className="py-2 pr-3">Entry</th>
                                        <th className="py-2 px-2">Exit</th>
                                        <th className="py-2 px-2">Entry ₹</th>
                                        <th className="py-2 px-2">Exit ₹</th>
                                        <th className="py-2 px-2">Fees ₹</th>
                                        <th className="py-2 px-2">P&amp;L ₹</th>
                                        <th className="py-2 pl-2 text-right">Return %</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    {activeBt.trades.map((t, i) => (
                                        <tr key={i} className="border-b border-border/20">
                                            <td className="py-2 pr-3">{t.entry_date}</td>
                                            <td className="py-2 px-2">{t.exit_date}</td>
                                            <td className="py-2 px-2">{t.entry_price}</td>
                                            <td className="py-2 px-2">{t.exit_price}</td>
                                            <td className="py-2 px-2">{t.fees}</td>
                                            <td className={`py-2 px-2 font-bold ${t.pnl >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatINR(t.pnl)}</td>
                                            <td className={`py-2 pl-2 text-right font-bold ${t.pnl_pct >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatPct(t.pnl_pct)}</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </div>
            )}

            {/* Stored Backtest History */}
            <div className="glass-card p-5 overflow-x-auto">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">Saved Backtest Runs ({history.length})</h2>
                <table className="w-full text-xs">
                    <thead>
                        <tr className="text-left text-foreground/45 border-b border-border/40">
                            <th className="py-2 pr-3">Symbol</th>
                            <th className="py-2 px-2">Strategy</th>
                            <th className="py-2 px-2">Period</th>
                            <th className="py-2 px-2">Return</th>
                            <th className="py-2 px-2">Sharpe</th>
                            <th className="py-2 px-2">Max DD</th>
                            <th className="py-2 pl-2 text-right">Actions</th>
                        </tr>
                    </thead>
                    <tbody>
                        {history.length === 0 ? (
                            <tr><td colSpan={7} className="py-6 text-center text-foreground/45">No backtests saved yet.</td></tr>
                        ) : history.map(b => (
                            <tr key={b.id} className="border-b border-border/20 hover:bg-foreground/5">
                                <td className="py-2.5 pr-3 font-bold">{b.symbol}</td>
                                <td className="py-2.5 px-2">{b.strategy_name}</td>
                                <td className="py-2.5 px-2">{b.start_date} → {b.end_date}</td>
                                <td className={`py-2.5 px-2 font-bold ${b.total_return_pct >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatPct(b.total_return_pct)}</td>
                                <td className="py-2.5 px-2">{formatNum(b.sharpe_ratio, 2)}</td>
                                <td className="py-2.5 px-2 text-red-500">{formatPct(b.max_drawdown_pct)}</td>
                                <td className="py-2.5 pl-2 text-right space-x-2">
                                    <button onClick={() => viewSaved(b.id)} className="text-primary font-bold hover:underline">View</button>
                                    <button onClick={() => deleteSaved(b.id)} className="text-red-500/70 hover:text-red-500"><Trash2 size={13} className="inline" /></button>
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
};

export default Backtesting;
