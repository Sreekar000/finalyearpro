import React, { useEffect, useState } from 'react';
import { Bell, Plus, Trash2, CheckCheck, RefreshCw } from 'lucide-react';
import api, { formatTimestamp } from '../api';

const Alerts = () => {
    const [alerts, setAlerts] = useState([]);
    const [notifications, setNotifications] = useState([]);
    const [unreadCount, setUnreadCount] = useState(0);
    const [scanning, setScanning] = useState(false);
    const [msg, setMsg] = useState('');
    const [form, setForm] = useState({
        symbol: 'RELIANCE',
        alert_type: 'price',
        condition_operator: '>',
        threshold_value: 3000,
        target_signal: 'BUY',
        indicator: 'rsi_14',
    });

    const load = async () => {
        const [aRes, nRes] = await Promise.all([api.get('/alerts'), api.get('/notifications')]);
        setAlerts(aRes.data.alerts || []);
        setNotifications(nRes.data.notifications || []);
        setUnreadCount(nRes.data.unread_count || 0);
    };

    useEffect(() => { load().catch(console.error); }, []);

    const handleCreate = async (e) => {
        e.preventDefault();
        await api.post('/alerts', {
            symbol: form.symbol.trim().toUpperCase(),
            alert_type: form.alert_type,
            condition_operator: form.alert_type !== 'signal' ? form.condition_operator : null,
            threshold_value: form.alert_type !== 'signal' ? Number(form.threshold_value) : null,
            target_signal: form.alert_type === 'signal' ? form.target_signal : null,
            indicator: form.alert_type === 'indicator' ? form.indicator : null,
        });
        setMsg('Alert rule created.');
        await load();
    };

    const deleteAlert = async (id) => {
        await api.delete(`/alerts/${id}`);
        await load();
    };

    const markAllRead = async () => {
        await api.post('/notifications/read-all');
        await load();
    };

    const runScanNow = async () => {
        setScanning(true);
        setMsg('Running background market scan and alert evaluation...');
        try {
            await api.post('/system/scan-now');
            setMsg('Scan finished and notifications refreshed.');
            await load();
        } finally {
            setScanning(false);
        }
    };

    return (
        <div className="space-y-6 animate-fade-in">
            <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl font-black flex items-center gap-2.5">
                        <Bell className="text-primary" /> Alerts &amp; Notifications
                    </h1>
                    <p className="text-sm text-foreground/55 mt-1">
                        Configure price, indicator, and BUY/SELL signal alerts evaluated automatically by the scheduler.
                    </p>
                </div>
                <button onClick={runScanNow} disabled={scanning} className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary text-white text-sm font-bold disabled:opacity-60">
                    <RefreshCw size={15} className={scanning ? 'animate-spin' : ''} />
                    {scanning ? 'Scanning...' : 'Run Alert Scan Now'}
                </button>
            </div>

            {msg && <div className="px-4 py-2.5 rounded-xl bg-primary/10 border border-primary/25 text-primary text-sm">{msg}</div>}

            <form onSubmit={handleCreate} className="glass-card p-5 grid grid-cols-1 md:grid-cols-6 gap-3 items-end">
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Symbol</label>
                    <input required className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm font-bold uppercase"
                        value={form.symbol} onChange={e => setForm({ ...form, symbol: e.target.value })} />
                </div>
                <div>
                    <label className="text-[11px] font-semibold uppercase text-foreground/50">Alert Type</label>
                    <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                        value={form.alert_type} onChange={e => setForm({ ...form, alert_type: e.target.value })}>
                        <option value="price">Price Alert</option>
                        <option value="signal">Signal Alert</option>
                        <option value="indicator">Indicator Alert</option>
                    </select>
                </div>
                {form.alert_type === 'signal' ? (
                    <div className="md:col-span-3">
                        <label className="text-[11px] font-semibold uppercase text-foreground/50">Target Signal</label>
                        <select className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.target_signal} onChange={e => setForm({ ...form, target_signal: e.target.value })}>
                            <option value="BUY">BUY</option>
                            <option value="SELL">SELL</option>
                            <option value="HOLD">HOLD</option>
                        </select>
                    </div>
                ) : (
                    <>
                        {form.alert_type === 'indicator' && (
                            <select className="px-3 py-2 rounded-xl bg-background border border-border text-sm"
                                value={form.indicator} onChange={e => setForm({ ...form, indicator: e.target.value })}>
                                <option value="rsi_14">RSI (14)</option>
                                <option value="pe_ratio">P/E Ratio</option>
                                <option value="roe">ROE (%)</option>
                                <option value="return_1d">1D Return (%)</option>
                            </select>
                        )}
                        <select className="px-3 py-2 rounded-xl bg-background border border-border text-sm font-bold"
                            value={form.condition_operator} onChange={e => setForm({ ...form, condition_operator: e.target.value })}>
                            <option value=">">&gt;</option>
                            <option value="<">&lt;</option>
                            <option value=">=">&gt;=</option>
                            <option value="<=">&lt;=</option>
                        </select>
                        <input type="number" step="any" className="px-3 py-2 rounded-xl bg-background border border-border text-sm"
                            value={form.threshold_value} onChange={e => setForm({ ...form, threshold_value: e.target.value })} />
                    </>
                )}
                <button type="submit" className="flex items-center justify-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700">
                    <Plus size={15} /> Create Alert
                </button>
            </form>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="glass-card p-5 space-y-3">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">Active Alert Rules ({alerts.length})</h2>
                    {alerts.length === 0 ? (
                        <p className="text-xs text-foreground/45 py-6 text-center">No alert rules configured.</p>
                    ) : alerts.map(a => (
                        <div key={a.id} className="p-3 rounded-xl bg-foreground/5 flex items-center justify-between gap-2 text-xs">
                            <div>
                                <span className="font-black text-primary mr-2">{a.symbol}</span>
                                <span className="uppercase font-semibold text-foreground/60">{a.alert_type}</span>
                                <p className="text-foreground/70 mt-0.5">
                                    {a.alert_type === 'signal'
                                        ? `Notify when decision = ${a.target_signal}`
                                        : `${a.indicator || 'Price'} ${a.condition_operator} ${a.threshold_value}`}
                                </p>
                            </div>
                            <button onClick={() => deleteAlert(a.id)} className="p-2 rounded-lg text-red-500 hover:bg-red-500/10"><Trash2 size={14} /></button>
                        </div>
                    ))}
                </div>

                <div className="glass-card p-5 space-y-3">
                    <div className="flex items-center justify-between">
                        <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">
                            Notifications ({unreadCount} unread)
                        </h2>
                        {unreadCount > 0 && (
                            <button onClick={markAllRead} className="flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                                <CheckCheck size={14} /> Mark all read
                            </button>
                        )}
                    </div>
                    {notifications.length === 0 ? (
                        <p className="text-xs text-foreground/45 py-6 text-center">No notifications triggered yet.</p>
                    ) : notifications.map(n => (
                        <div key={n.id} className={`p-3 rounded-xl border text-xs ${n.is_read ? 'bg-foreground/5 border-border/30' : 'bg-primary/10 border-primary/25'}`}>
                            <div className="flex items-center justify-between mb-1">
                                <span className="font-bold">{n.title}</span>
                                <span className="text-[10px] text-foreground/45">{formatTimestamp(n.created_at)}</span>
                            </div>
                            <p className="text-foreground/70">{n.message}</p>
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
};

export default Alerts;
