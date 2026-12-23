import React, { useEffect, useState } from 'react';
import { SlidersHorizontal, Plus, Trash2, Edit3, Save, X } from 'lucide-react';
import api from '../api';
import SignalBadge from '../components/SignalBadge';

const OPERATORS = ['>', '<', '==', '>=', '<='];
const emptyCond = (connector = 'AND') => ({
    indicator: 'roe',
    operator: '>',
    value: 15,
    compare_to_indicator: '',
    connector,
    label: '',
});

const StrategyBuilder = () => {
    const [strategies, setStrategies] = useState([]);
    const [indicators, setIndicators] = useState([]);
    const [editingId, setEditingId] = useState(null);
    const [form, setForm] = useState({
        name: '',
        description: '',
        signal_type: 'BUY',
        logical_operator: 'AND',
        is_active: true,
        apply_to_all: true,
        target_symbols_text: '',
        conditions: [emptyCond('AND')],
    });
    const [msg, setMsg] = useState('');

    const load = async () => {
        const [sRes, iRes] = await Promise.all([api.get('/strategies/custom'), api.get('/stocks/indicators')]);
        setStrategies(sRes.data.strategies || []);
        setIndicators(iRes.data.indicators || []);
    };

    useEffect(() => { load().catch(console.error); }, []);

    const resetForm = () => {
        setEditingId(null);
        setForm({
            name: '', description: '', signal_type: 'BUY', logical_operator: 'AND',
            is_active: true, apply_to_all: true, target_symbols_text: '', conditions: [emptyCond('AND')],
        });
    };

    const handleSubmit = async (e) => {
        e.preventDefault();
        setMsg('');
        const payload = {
            name: form.name,
            description: form.description,
            signal_type: form.signal_type,
            logical_operator: form.logical_operator,
            is_active: form.is_active,
            apply_to_all: form.apply_to_all,
            target_symbols: form.apply_to_all ? [] : form.target_symbols_text.split(',').map(s => s.trim().toUpperCase()).filter(Boolean),
            conditions: form.conditions.map((c, idx) => ({
                indicator: c.indicator,
                operator: c.operator,
                value: Number(c.value) || 0,
                compare_to_indicator: c.compare_to_indicator || null,
                connector: c.connector || form.logical_operator,
                order_index: idx,
                label: c.label || `${c.indicator} ${c.operator} ${c.compare_to_indicator || c.value}`,
            })),
        };
        try {
            if (editingId) {
                await api.put(`/strategies/custom/${editingId}`, payload);
                setMsg('Strategy updated successfully.');
            } else {
                await api.post('/strategies/custom', payload);
                setMsg('Custom strategy created and saved.');
            }
            resetForm();
            await load();
        } catch (err) {
            setMsg(err.response?.data?.detail || 'Failed to save strategy.');
        }
    };

    const handleEdit = (s) => {
        setEditingId(s.id);
        setForm({
            name: s.name,
            description: s.description || '',
            signal_type: s.signal_type,
            logical_operator: s.logical_operator,
            is_active: s.is_active,
            apply_to_all: s.apply_to_all,
            target_symbols_text: (s.target_symbols || []).join(', '),
            conditions: s.conditions.map(c => ({
                indicator: c.indicator,
                operator: c.operator,
                value: c.value,
                compare_to_indicator: c.compare_to_indicator || '',
                connector: c.connector || 'AND',
                label: c.label || '',
            })),
        });
    };

    const handleDelete = async (id) => {
        await api.delete(`/strategies/custom/${id}`);
        await load();
    };

    const updateCond = (idx, key, val) => {
        setForm(prev => ({
            ...prev,
            conditions: prev.conditions.map((c, i) => i === idx ? { ...c, [key]: val } : c),
        }));
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <SlidersHorizontal className="text-primary" /> Custom Strategy Builder
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Build dynamic AND/OR investment rules using real financial and technical indicators across any NSE stock.
                </p>
            </div>

            {msg && <div className="px-4 py-2.5 rounded-xl bg-primary/10 border border-primary/25 text-primary text-sm font-medium">{msg}</div>}

            <form onSubmit={handleSubmit} className="glass-card p-6 space-y-5">
                <div className="flex items-center justify-between">
                    <h2 className="font-bold text-base">{editingId ? 'Edit Strategy' : 'Create New Strategy'}</h2>
                    {editingId && (
                        <button type="button" onClick={resetForm} className="flex items-center gap-1 text-xs font-semibold text-foreground/55 hover:text-foreground">
                            <X size={14} /> Cancel Edit
                        </button>
                    )}
                </div>

                <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
                    <div className="md:col-span-2">
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Strategy Name</label>
                        <input required className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            placeholder="e.g. High ROI Reasonable P/E" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Signal When Matched</label>
                        <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.signal_type} onChange={e => setForm({ ...form, signal_type: e.target.value })}>
                            <option value="BUY">BUY</option>
                            <option value="SELL">SELL</option>
                            <option value="HOLD">HOLD</option>
                        </select>
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Default Logic</label>
                        <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.logical_operator} onChange={e => setForm({ ...form, logical_operator: e.target.value })}>
                            <option value="AND">AND (All Must Pass)</option>
                            <option value="OR">OR (Any Can Pass)</option>
                        </select>
                    </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Description / Purpose</label>
                        <input className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            placeholder="Explain what this rule captures..." value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />
                    </div>
                    <div className="flex flex-col justify-end gap-2">
                        <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
                            <input type="checkbox" checked={form.apply_to_all} onChange={e => setForm({ ...form, apply_to_all: e.target.checked })} />
                            Apply to ALL NSE-listed stocks
                        </label>
                        {!form.apply_to_all && (
                            <input className="w-full px-3 py-2 rounded-xl bg-background border border-border text-sm"
                                placeholder="RELIANCE, TCS, INFY, POLYCAB" value={form.target_symbols_text}
                                onChange={e => setForm({ ...form, target_symbols_text: e.target.value })} />
                        )}
                    </div>
                </div>

                {/* Conditions */}
                <div className="space-y-3">
                    <div className="flex items-center justify-between">
                        <label className="text-xs font-bold uppercase tracking-wider text-foreground/60">Rule Conditions</label>
                        <button type="button" onClick={() => setForm(prev => ({ ...prev, conditions: [...prev.conditions, emptyCond(prev.logical_operator)] }))}
                            className="flex items-center gap-1 px-3 py-1.5 rounded-lg bg-primary/10 text-primary text-xs font-bold hover:bg-primary/20">
                            <Plus size={14} /> Add Condition
                        </button>
                    </div>
                    {form.conditions.map((c, idx) => (
                        <div key={idx} className="grid grid-cols-1 md:grid-cols-12 gap-2 items-center p-3 rounded-xl bg-foreground/5">
                            <div className="md:col-span-2">
                                {idx === 0 ? (
                                    <span className="text-xs font-bold text-foreground/45 px-2">IF</span>
                                ) : (
                                    <select className="w-full px-2 py-1.5 rounded-lg bg-background border border-border text-xs font-bold"
                                        value={c.connector} onChange={e => updateCond(idx, 'connector', e.target.value)}>
                                        <option value="AND">AND</option>
                                        <option value="OR">OR</option>
                                    </select>
                                )}
                            </div>
                            <select className="md:col-span-3 px-2 py-1.5 rounded-lg bg-background border border-border text-xs"
                                value={c.indicator} onChange={e => updateCond(idx, 'indicator', e.target.value)}>
                                {indicators.map(ind => <option key={ind.key} value={ind.key}>{ind.label}</option>)}
                            </select>
                            <select className="md:col-span-1 px-2 py-1.5 rounded-lg bg-background border border-border text-xs font-bold"
                                value={c.operator} onChange={e => updateCond(idx, 'operator', e.target.value)}>
                                {OPERATORS.map(op => <option key={op} value={op}>{op}</option>)}
                            </select>
                            <input type="number" step="any" disabled={Boolean(c.compare_to_indicator)}
                                className="md:col-span-2 px-2 py-1.5 rounded-lg bg-background border border-border text-xs disabled:opacity-40"
                                placeholder="Value" value={c.value} onChange={e => updateCond(idx, 'value', e.target.value)} />
                            <select className="md:col-span-3 px-2 py-1.5 rounded-lg bg-background border border-border text-xs"
                                value={c.compare_to_indicator} onChange={e => updateCond(idx, 'compare_to_indicator', e.target.value)}>
                                <option value="">(or compare to threshold)</option>
                                {indicators.map(ind => <option key={ind.key} value={ind.key}>vs {ind.label}</option>)}
                            </select>
                            <div className="md:col-span-1 flex justify-end">
                                <button type="button" disabled={form.conditions.length <= 1}
                                    onClick={() => setForm(prev => ({ ...prev, conditions: prev.conditions.filter((_, i) => i !== idx) }))}
                                    className="p-1.5 rounded-lg text-red-500/70 hover:bg-red-500/10 disabled:opacity-30">
                                    <Trash2 size={15} />
                                </button>
                            </div>
                        </div>
                    ))}
                </div>

                <button type="submit" className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark shadow-lg shadow-primary/20">
                    <Save size={16} /> {editingId ? 'Update Strategy' : 'Save Custom Strategy'}
                </button>
            </form>

            {/* Saved strategies */}
            <div className="space-y-3">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">Your Saved Strategies ({strategies.length})</h2>
                {strategies.length === 0 ? (
                    <div className="glass-card p-8 text-center text-sm text-foreground/45">No custom strategies yet. Create one above!</div>
                ) : (
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                        {strategies.map(s => (
                            <div key={s.id} className="glass-card p-5 space-y-3">
                                <div className="flex items-start justify-between gap-2">
                                    <div>
                                        <div className="flex items-center gap-2 flex-wrap">
                                            <h3 className="font-black">{s.name}</h3>
                                            <SignalBadge value={s.signal_type} />
                                            {!s.is_active && <span className="text-[10px] px-2 py-0.5 rounded-full bg-slate-500/15 text-slate-400 font-bold">DISABLED</span>}
                                        </div>
                                        {s.description && <p className="text-xs text-foreground/55 mt-1">{s.description}</p>}
                                    </div>
                                    <div className="flex gap-1">
                                        <button onClick={() => handleEdit(s)} className="p-2 rounded-lg hover:bg-primary/10 text-primary"><Edit3 size={15} /></button>
                                        <button onClick={() => handleDelete(s.id)} className="p-2 rounded-lg hover:bg-red-500/10 text-red-500"><Trash2 size={15} /></button>
                                    </div>
                                </div>
                                <div className="flex flex-wrap gap-1.5">
                                    {s.conditions.map((c, idx) => (
                                        <span key={idx} className="px-2.5 py-1 rounded-lg bg-foreground/5 text-[11px] font-mono">
                                            {idx > 0 ? `${c.connector} ` : ''}{c.indicator} {c.operator} {c.compare_to_indicator || c.value}
                                        </span>
                                    ))}
                                </div>
                                <p className="text-[11px] text-foreground/45">
                                    Scope: {s.apply_to_all ? 'All NSE-listed stocks' : (s.target_symbols || []).join(', ')}
                                </p>
                            </div>
                        ))}
                    </div>
                )}
            </div>
        </div>
    );
};

export default StrategyBuilder;
