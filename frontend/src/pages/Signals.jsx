import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Radio, RefreshCw, Play, Sparkles, AlertTriangle } from 'lucide-react';
import api, { formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';

const Signals = () => {
    const [signals, setSignals] = useState([]);
    const [filter, setFilter] = useState('');
    const [scanInput, setScanInput] = useState('RELIANCE, TCS, HDFCBANK, INFY, ITC, POLYCAB');
    const [scanning, setScanning] = useState(false);
    const [expanded, setExpanded] = useState(null);
    const [msg, setMsg] = useState('');

    const loadSignals = async (dec = filter) => {
        const params = { latest_per_symbol: true };
        if (dec) params.decision = dec;
        const res = await api.get('/decisions/signals', { params });
        setSignals(res.data.items || []);
    };

    useEffect(() => { loadSignals().catch(console.error); }, [filter]);

    const handleBatchScan = async (e) => {
        e.preventDefault();
        const symbols = scanInput.split(',').map(s => s.trim().toUpperCase()).filter(Boolean);
        if (!symbols.length) return;
        setScanning(true);
        setMsg(`Scanning ${symbols.length} NSE stocks through Rules, Predefined Strategies, ML & Decision Engine...`);
        try {
            const res = await api.post('/decisions/batch-scan', {
                symbols,
                include_ml: true,
                generate_explanations: true,
            });
            setMsg(`Scan complete for ${res.data.scanned} stocks. Results saved with AI explanations.`);
            await loadSignals();
        } catch (err) {
            setMsg(err.response?.data?.detail || 'Batch scan failed.');
        } finally {
            setScanning(false);
        }
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <Radio className="text-primary" /> BUY / SELL / HOLD Signals
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Transparent decisions aggregating User Rules, Predefined Strategies, and ML Supporting Evidence.
                </p>
            </div>

            <form onSubmit={handleBatchScan} className="glass-card p-5 space-y-3">
                <label className="text-[11px] font-semibold uppercase text-foreground/50">Batch Scan NSE Symbols (comma-separated, max 25)</label>
                <div className="flex flex-col sm:flex-row gap-3">
                    <input className="flex-1 px-3 py-2.5 rounded-xl bg-background border border-border text-sm font-mono uppercase"
                        value={scanInput} onChange={e => setScanInput(e.target.value)} />
                    <button type="submit" disabled={scanning} className="flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark disabled:opacity-60">
                        {scanning ? <RefreshCw size={15} className="animate-spin" /> : <Play size={15} />}
                        {scanning ? 'Scanning...' : 'Scan & Decide'}
                    </button>
                </div>
            </form>

            {msg && <div className="px-4 py-2.5 rounded-xl bg-primary/10 border border-primary/25 text-primary text-sm font-medium">{msg}</div>}

            <div className="flex gap-2 flex-wrap">
                {['', 'BUY', 'SELL', 'HOLD', 'INSUFFICIENT_DATA'].map(f => (
                    <button key={f || 'ALL'} onClick={() => setFilter(f)}
                        className={`px-3.5 py-1.5 rounded-xl text-xs font-bold border transition-all ${filter === f ? 'bg-primary text-white border-primary' : 'bg-card border-border hover:bg-foreground/5'}`}>
                        {f ? f.replace('_', ' ') : 'ALL SIGNALS'}
                    </button>
                ))}
            </div>

            <div className="space-y-4">
                {signals.length === 0 ? (
                    <div className="glass-card p-10 text-center text-sm text-foreground/45">
                        No decision signals recorded yet. Run a batch scan above to generate signals.
                    </div>
                ) : signals.map(sig => (
                    <div key={sig.id} className="glass-card p-5 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                            <div className="flex items-center gap-3 flex-wrap">
                                <Link to={`/stocks/${sig.symbol}`} className="text-lg font-black text-primary hover:underline">{sig.symbol}</Link>
                                <SignalBadge value={sig.final_decision} size="lg" />
                                <span className="text-xs px-2.5 py-1 rounded-full bg-foreground/5 font-semibold">{sig.agreement_level}</span>
                                <span className="text-xs text-foreground/50">Confidence: <strong>{sig.confidence_score}%</strong></span>
                            </div>
                            <div className="flex items-center gap-3 text-xs text-foreground/50">
                                <span>User: <strong>{sig.user_rules_signal || 'N/A'}</strong></span>
                                <span>Predefined: <strong>{sig.predefined_signal || 'N/A'}</strong></span>
                                <span>ML: <strong>{sig.ml_signal || 'N/A'}</strong></span>
                                <button onClick={() => setExpanded(expanded === sig.id ? null : sig.id)} className="text-primary font-bold hover:underline">
                                    {expanded === sig.id ? 'Hide' : 'Breakdown'}
                                </button>
                            </div>
                        </div>

                        <div className="space-y-1 text-xs text-foreground/70">
                            {(sig.reasons || []).map((r, i) => <p key={i}>• {r}</p>)}
                        </div>

                        {(sig.warnings || []).length > 0 && (
                            <div className="flex items-start gap-2 text-[11px] text-amber-500 bg-amber-500/10 px-3 py-2 rounded-lg">
                                <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                                <span>{sig.warnings.slice(0, 3).join(' | ')}</span>
                            </div>
                        )}

                        {expanded === sig.id && (
                            <div className="pt-3 border-t border-border/30 grid grid-cols-1 md:grid-cols-3 gap-2 text-xs">
                                {(sig.strategy_breakdown || []).map((st, idx) => (
                                    <div key={idx} className="p-3 rounded-xl bg-foreground/5 flex items-center justify-between gap-2">
                                        <div className="min-w-0">
                                            <p className="font-bold truncate">{st.strategy_name}</p>
                                            <p className="text-[10px] text-foreground/45">{st.conditions_passed}/{st.conditions_total} passed</p>
                                        </div>
                                        <SignalBadge value={st.signal} />
                                    </div>
                                ))}
                            </div>
                        )}

                        <div className="flex items-center justify-between text-[11px] text-foreground/45 pt-1">
                            <span>Source: {sig.data_source || 'N/A'} • Mode: {sig.conflict_rule_applied} • {formatTimestamp(sig.generated_at)}</span>
                            <Link to={`/explanations?symbol=${sig.symbol}`} className="inline-flex items-center gap-1 text-primary font-semibold hover:underline">
                                <Sparkles size={12} /> View AI Explanation
                            </Link>
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default Signals;
