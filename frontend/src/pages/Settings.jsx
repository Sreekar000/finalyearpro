import React, { useEffect, useState } from 'react';
import { Settings as SettingsIcon, Save, Server, FileText } from 'lucide-react';
import api, { formatTimestamp } from '../api';
import { useAuth } from '../context/AuthContext';

const Settings = () => {
    const { user, setUser } = useAuth();
    const [form, setForm] = useState({
        name: user?.name || '',
        risk_profile: user?.risk_profile || 'moderate',
        conflict_resolution_mode: user?.conflict_resolution_mode || 'conservative',
        user_rule_weight: user?.user_rule_weight ?? 0.45,
        predefined_strategy_weight: user?.predefined_strategy_weight ?? 0.30,
        ml_weight: user?.ml_weight ?? 0.25,
        email_notifications: user?.email_notifications ?? false,
        scan_enabled: user?.scan_enabled ?? true,
    });
    const [sysStatus, setSysStatus] = useState(null);
    const [logs, setLogs] = useState([]);
    const [msg, setMsg] = useState('');

    useEffect(() => {
        api.get('/auth/system-status').then(r => setSysStatus(r.data)).catch(() => {});
        api.get('/system/logs?limit=15').then(r => setLogs(r.data.logs || [])).catch(() => {});
    }, []);

    const handleSave = async (e) => {
        e.preventDefault();
        try {
            const res = await api.put('/auth/me', {
                ...form,
                user_rule_weight: Number(form.user_rule_weight),
                predefined_strategy_weight: Number(form.predefined_strategy_weight),
                ml_weight: Number(form.ml_weight),
            });
            setUser(res.data);
            setMsg('Profile & Decision-Support settings saved.');
        } catch (err) {
            setMsg(err.response?.data?.detail || 'Failed to update settings.');
        }
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <SettingsIcon className="text-primary" /> Profile &amp; System Settings
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Configure Decision-Support conflict resolution rules, indicator weights, automation preferences, and inspect system integrations.
                </p>
            </div>

            {msg && <div className="px-4 py-2.5 rounded-xl bg-emerald-500/10 border border-emerald-500/25 text-emerald-500 text-sm font-medium">{msg}</div>}

            <form onSubmit={handleSave} className="glass-card p-6 space-y-5">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">User Profile &amp; Decision Engine Config</h2>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Full Name</label>
                        <input className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Risk Profile</label>
                        <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.risk_profile} onChange={e => setForm({ ...form, risk_profile: e.target.value })}>
                            <option value="conservative">Conservative</option>
                            <option value="moderate">Moderate</option>
                            <option value="aggressive">Aggressive</option>
                        </select>
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Conflict Resolution Mode</label>
                        <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.conflict_resolution_mode} onChange={e => setForm({ ...form, conflict_resolution_mode: e.target.value })}>
                            <option value="conservative">Conservative (Conflicts → HOLD)</option>
                            <option value="weighted">Weighted Aggregation</option>
                            <option value="rules_first">User Rules First</option>
                            <option value="consensus">Strict Consensus</option>
                        </select>
                    </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">User Rules Weight ({form.user_rule_weight})</label>
                        <input type="range" min="0" max="1" step="0.05" className="w-full mt-2"
                            value={form.user_rule_weight} onChange={e => setForm({ ...form, user_rule_weight: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Predefined Weight ({form.predefined_strategy_weight})</label>
                        <input type="range" min="0" max="1" step="0.05" className="w-full mt-2"
                            value={form.predefined_strategy_weight} onChange={e => setForm({ ...form, predefined_strategy_weight: e.target.value })} />
                    </div>
                    <div>
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">ML Evidence Weight ({form.ml_weight})</label>
                        <input type="range" min="0" max="1" step="0.05" className="w-full mt-2"
                            value={form.ml_weight} onChange={e => setForm({ ...form, ml_weight: e.target.value })} />
                    </div>
                </div>

                <div className="flex flex-wrap gap-6 text-xs font-semibold">
                    <label className="flex items-center gap-2 cursor-pointer">
                        <input type="checkbox" checked={form.scan_enabled} onChange={e => setForm({ ...form, scan_enabled: e.target.checked })} />
                        Enable automated scheduled scanning
                    </label>
                    <label className="flex items-center gap-2 cursor-pointer">
                        <input type="checkbox" checked={form.email_notifications} onChange={e => setForm({ ...form, email_notifications: e.target.checked })} />
                        Enable SMTP email notifications
                    </label>
                </div>

                <button type="submit" className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark">
                    <Save size={15} /> Save Preferences
                </button>
            </form>

            {sysStatus && (
                <div className="glass-card p-6 space-y-3">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 flex items-center gap-2">
                        <Server size={15} className="text-primary" /> Backend Integration Status
                    </h2>
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs">
                        <div className="p-3 rounded-xl bg-foreground/5">
                            <p className="text-foreground/50">Database Engine</p>
                            <p className="font-bold uppercase mt-0.5">{sysStatus.database_dialect}</p>
                        </div>
                        <div className="p-3 rounded-xl bg-foreground/5">
                            <p className="text-foreground/50">LLM Explainer</p>
                            <p className="font-bold mt-0.5">{sysStatus.llm_configured ? `${sysStatus.llm_provider} (Active)` : 'Grounded Local RAG (Set API key for LLM)'}</p>
                        </div>
                        <div className="p-3 rounded-xl bg-foreground/5">
                            <p className="text-foreground/50">Scheduler</p>
                            <p className="font-bold mt-0.5">{sysStatus.scheduler_enabled ? `Enabled (every ${sysStatus.scan_interval_minutes}m)` : 'Disabled'}</p>
                        </div>
                    </div>
                    <div className="flex flex-wrap gap-2 text-xs">
                        {(sysStatus.providers || []).map(p => (
                            <span key={p.name} className={`px-3 py-1 rounded-full font-semibold ${p.configured ? 'bg-emerald-500/15 text-emerald-500' : 'bg-slate-500/15 text-slate-400'}`}>
                                {p.name}{p.is_primary ? ' (primary)' : ''}: {p.configured ? 'ready' : 'API key missing'}
                            </span>
                        ))}
                    </div>
                </div>
            )}

            <div className="glass-card p-5 space-y-3">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 flex items-center gap-2">
                    <FileText size={15} className="text-primary" /> Recent System Logs
                </h2>
                <div className="space-y-2 max-h-64 overflow-y-auto">
                    {logs.length === 0 ? (
                        <p className="text-xs text-foreground/45">No system logs recorded yet.</p>
                    ) : logs.map(l => (
                        <div key={l.id} className="p-2.5 rounded-lg bg-foreground/5 text-[11px] flex flex-wrap justify-between gap-2">
                            <span><strong className="uppercase mr-1.5">{l.level}</strong>[{l.module}] {l.message}</span>
                            <span className="text-foreground/45">{formatTimestamp(l.created_at)}</span>
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
};

export default Settings;
