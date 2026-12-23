import React from 'react';

const STYLES = {
    BUY: 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30',
    Positive: 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30',
    PASS: 'bg-emerald-500/15 text-emerald-500 border-emerald-500/30',
    SELL: 'bg-red-500/15 text-red-500 border-red-500/30',
    Negative: 'bg-red-500/15 text-red-500 border-red-500/30',
    FAIL: 'bg-red-500/15 text-red-500 border-red-500/30',
    HOLD: 'bg-amber-500/15 text-amber-500 border-amber-500/30',
    Neutral: 'bg-amber-500/15 text-amber-500 border-amber-500/30',
    INSUFFICIENT_DATA: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
    MISSING_DATA: 'bg-slate-500/15 text-slate-400 border-slate-500/30',
};

export const SignalBadge = ({ value, size = 'sm' }) => {
    const label = value || 'N/A';
    const cls = STYLES[label] || 'bg-slate-500/15 text-slate-400 border-slate-500/30';
    const pad = size === 'lg' ? 'px-4 py-1.5 text-sm font-black tracking-wide' : 'px-2.5 py-0.5 text-[11px] font-bold tracking-wide';
    return (
        <span className={`inline-flex items-center rounded-full border ${cls} ${pad} uppercase whitespace-nowrap`}>
            {label.replace('_', ' ')}
        </span>
    );
};

export const StatCard = ({ title, value, subtitle, icon: Icon, accent = 'primary' }) => {
    const accents = {
        primary: 'bg-primary/10 text-primary',
        emerald: 'bg-emerald-500/10 text-emerald-500',
        red: 'bg-red-500/10 text-red-500',
        amber: 'bg-amber-500/10 text-amber-500',
        indigo: 'bg-indigo-500/10 text-indigo-400',
    };
    return (
        <div className="glass-card p-5 flex items-start justify-between gap-3">
            <div className="min-w-0">
                <p className="text-xs font-semibold uppercase tracking-wider text-foreground/50">{title}</p>
                <p className="text-2xl font-black mt-1 tracking-tight truncate">{value}</p>
                {subtitle && <p className="text-xs text-foreground/50 mt-1 truncate">{subtitle}</p>}
            </div>
            {Icon && (
                <div className={`p-2.5 rounded-xl shrink-0 ${accents[accent] || accents.primary}`}>
                    <Icon size={20} />
                </div>
            )}
        </div>
    );
};

export default SignalBadge;
