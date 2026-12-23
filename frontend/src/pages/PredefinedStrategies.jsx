import React, { useEffect, useState } from 'react';
import { BookOpen, RotateCcw, Power, Edit3, Check } from 'lucide-react';
import api from '../api';
import SignalBadge from '../components/SignalBadge';

const PredefinedStrategies = () => {
    const [strategies, setStrategies] = useState([]);
    const [editingCode, setEditingCode] = useState(null);
    const [condJson, setCondJson] = useState('');
    const [msg, setMsg] = useState('');

    const load = async () => {
        const res = await api.get('/strategies/predefined');
        setStrategies(res.data.strategies || []);
    };

    useEffect(() => { load().catch(console.error); }, []);

    const toggleEnable = async (s) => {
        await api.put(`/strategies/predefined/${s.code}`, { is_enabled: !s.is_enabled });
        setMsg(`${s.name} ${!s.is_enabled ? 'enabled' : 'disabled'}.`);
        await load();
    };

    const startEdit = (s) => {
        setEditingCode(s.code);
        setCondJson(JSON.stringify(s.conditions_json, null, 2));
    };

    const saveEdit = async (code) => {
        try {
            const parsed = JSON.parse(condJson);
            await api.put(`/strategies/predefined/${code}`, { conditions_json: parsed });
            setEditingCode(null);
            setMsg('Strategy conditions updated.');
            await load();
        } catch (err) {
            setMsg(err.message || 'Invalid JSON conditions.');
        }
    };

    const resetStrategy = async (code) => {
        await api.post(`/strategies/predefined/${code}/reset`);
        setMsg('Restored default conditions.');
        await load();
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <BookOpen className="text-primary" /> Predefined Investment Strategies
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Enable, disable, inspect, or customize thresholds for built-in quantitative and fundamental strategies.
                </p>
            </div>

            {msg && <div className="px-4 py-2.5 rounded-xl bg-primary/10 border border-primary/25 text-primary text-sm font-medium">{msg}</div>}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                {strategies.map(s => (
                    <div key={s.code} className={`glass-card p-5 space-y-3 ${!s.is_enabled ? 'opacity-65' : ''}`}>
                        <div className="flex items-start justify-between gap-3">
                            <div>
                                <div className="flex items-center gap-2 flex-wrap">
                                    <h3 className="font-black text-base">{s.name}</h3>
                                    <span className="px-2 py-0.5 rounded-full bg-primary/10 text-primary text-[10px] font-bold uppercase">{s.category}</span>
                                    <SignalBadge value={s.default_signal} />
                                    {s.is_customized && <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-500 text-[10px] font-bold">CUSTOMIZED</span>}
                                </div>
                                <p className="text-xs text-foreground/60 mt-1.5">{s.description}</p>
                            </div>
                            <button
                                onClick={() => toggleEnable(s)}
                                className={`p-2 rounded-xl border transition-all ${s.is_enabled ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-500' : 'bg-foreground/5 border-border text-foreground/45'}`}
                                title={s.is_enabled ? 'Disable strategy' : 'Enable strategy'}
                            >
                                <Power size={16} />
                            </button>
                        </div>

                        <div className="p-3 rounded-xl bg-foreground/5 text-xs text-foreground/70">
                            <strong>Purpose:</strong> {s.purpose}
                        </div>

                        {editingCode === s.code ? (
                            <div className="space-y-2">
                                <textarea rows={7} className="w-full p-3 rounded-xl bg-background border border-border font-mono text-xs"
                                    value={condJson} onChange={e => setCondJson(e.target.value)} />
                                <div className="flex gap-2">
                                    <button onClick={() => saveEdit(s.code)} className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-primary text-white text-xs font-bold">
                                        <Check size={14} /> Save Conditions
                                    </button>
                                    <button onClick={() => setEditingCode(null)} className="px-3 py-1.5 rounded-lg border border-border text-xs font-semibold">Cancel</button>
                                </div>
                            </div>
                        ) : (
                            <div className="flex flex-wrap gap-1.5">
                                {(s.conditions_json || []).map((c, idx) => (
                                    <span key={idx} className="px-2.5 py-1 rounded-lg bg-background/70 border border-border/40 text-[11px] font-mono">
                                        {idx > 0 ? `${c.connector || s.logical_operator} ` : ''}
                                        {c.label || `${c.indicator} ${c.operator} ${c.compare_to_indicator || c.value}`}
                                    </span>
                                ))}
                            </div>
                        )}

                        <div className="flex items-center justify-end gap-2 pt-2 border-t border-border/30">
                            <button onClick={() => startEdit(s)} className="flex items-center gap-1 px-3 py-1.5 rounded-lg hover:bg-primary/10 text-primary text-xs font-semibold">
                                <Edit3 size={13} /> Modify Conditions
                            </button>
                            {s.is_customized && (
                                <button onClick={() => resetStrategy(s.code)} className="flex items-center gap-1 px-3 py-1.5 rounded-lg hover:bg-foreground/10 text-foreground/60 text-xs font-semibold">
                                    <RotateCcw size={13} /> Reset Default
                                </button>
                            )}
                        </div>
                    </div>
                ))}
            </div>
        </div>
    );
};

export default PredefinedStrategies;
