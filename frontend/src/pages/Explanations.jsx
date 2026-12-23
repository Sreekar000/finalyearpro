import React, { useEffect, useState } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import { Sparkles, RefreshCw, Lightbulb, CheckCircle2, XCircle, AlertCircle } from 'lucide-react';
import api, { formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';

const Explanations = () => {
    const [searchParams] = useSearchParams();
    const [symbol, setSymbol] = useState(searchParams.get('symbol') || 'RELIANCE');
    const [history, setHistory] = useState([]);
    const [loading, setLoading] = useState(false);
    const [error, setError] = useState('');

    const loadHistory = async () => {
        const res = await api.get('/explanations/history?limit=40');
        setHistory(res.data.items || []);
    };

    useEffect(() => { loadHistory().catch(console.error); }, []);

    const handleGenerate = async (e) => {
        e.preventDefault();
        setLoading(true);
        setError('');
        try {
            await api.post('/explanations/generate', {
                symbol: symbol.trim().toUpperCase(),
                use_llm: true,
            });
            await loadHistory();
        } catch (err) {
            setError(err.response?.data?.detail || 'Failed to generate explanation.');
        } finally {
            setLoading(false);
        }
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <Sparkles className="text-primary" /> AI Explanations
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Grounded explanations built strictly from actual rule evaluations, strategy signals, ML outputs, and backtest metrics. The LLM cannot alter trading signals.
                </p>
            </div>

            <form onSubmit={handleGenerate} className="glass-card p-5 flex flex-wrap items-end gap-3">
                <div className="flex-1 min-w-[200px]">
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">NSE Symbol</label>
                    <input className="w-full mt-1 px-3 py-2.5 rounded-xl bg-background border border-border text-sm font-bold uppercase"
                        value={symbol} onChange={e => setSymbol(e.target.value)} placeholder="RELIANCE" />
                </div>
                <button type="submit" disabled={loading} className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark disabled:opacity-60">
                    {loading ? <RefreshCw size={15} className="animate-spin" /> : <Sparkles size={15} />}
                    {loading ? 'Generating...' : 'Generate Explanation'}
                </button>
            </form>

            {error && <div className="px-4 py-3 rounded-xl bg-red-500/10 border border-red-500/30 text-red-500 text-sm">{error}</div>}

            <div className="space-y-5">
                {history.length === 0 ? (
                    <div className="glass-card p-10 text-center text-sm text-foreground/45">
                        No AI explanations stored yet. Generate one above for any NSE symbol.
                    </div>
                ) : history.map(exp => (
                    <div key={exp.id} className="glass-card p-6 space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-3">
                                <Link to={`/stocks/${exp.symbol}`} className="text-lg font-black text-primary hover:underline">{exp.symbol}</Link>
                                <SignalBadge value={exp.decision} size="lg" />
                                <span className="text-[10px] px-2.5 py-1 rounded-full bg-indigo-500/10 text-indigo-400 font-bold uppercase">
                                    {exp.is_llm_generated ? `LLM: ${exp.provider}/${exp.model_name}` : `Grounded Local RAG (${exp.model_name})`}
                                </span>
                            </div>
                            <span className="text-xs text-foreground/45">{formatTimestamp(exp.created_at)}</span>
                        </div>

                        <p className="text-sm leading-relaxed whitespace-pre-line">{exp.explanation_text}</p>

                        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                            <div className="p-3 rounded-xl bg-emerald-500/5 border border-emerald-500/20">
                                <p className="font-bold text-emerald-500 flex items-center gap-1.5 mb-2">
                                    <CheckCircle2 size={14} /> Satisfied Conditions ({exp.satisfied_conditions?.length || 0})
                                </p>
                                <ul className="space-y-1 text-foreground/70">
                                    {(exp.satisfied_conditions || []).slice(0, 5).map((c, i) => (
                                        <li key={i}>• {c.label} ({c.actual})</li>
                                    ))}
                                </ul>
                            </div>
                            <div className="p-3 rounded-xl bg-red-500/5 border border-red-500/20">
                                <p className="font-bold text-red-500 flex items-center gap-1.5 mb-2">
                                    <XCircle size={14} /> Failed Conditions ({exp.failed_conditions?.length || 0})
                                </p>
                                <ul className="space-y-1 text-foreground/70">
                                    {(exp.failed_conditions || []).slice(0, 5).map((c, i) => (
                                        <li key={i}>• {c.label} ({c.actual} vs {c.expected})</li>
                                    ))}
                                </ul>
                            </div>
                            <div className="p-3 rounded-xl bg-amber-500/5 border border-amber-500/20">
                                <p className="font-bold text-amber-500 flex items-center gap-1.5 mb-2">
                                    <AlertCircle size={14} /> Weak / Borderline ({exp.weak_conditions?.length || 0})
                                </p>
                                <ul className="space-y-1 text-foreground/70">
                                    {(exp.weak_conditions || []).slice(0, 5).map((c, i) => (
                                        <li key={i}>• {c.label} ({c.margin_pct}% margin)</li>
                                    ))}
                                </ul>
                            </div>
                        </div>

                        {(exp.improvement_suggestions || []).length > 0 && (
                            <div className="p-3 rounded-xl bg-primary/5 border border-primary/15 text-xs space-y-1">
                                <p className="font-bold text-primary flex items-center gap-1.5"><Lightbulb size={14} /> Suggested Improvements</p>
                                {exp.improvement_suggestions.map((s, i) => <p key={i} className="text-foreground/70">• {s}</p>)}
                            </div>
                        )}
                    </div>
                ))}
            </div>
        </div>
    );
};

export default Explanations;
