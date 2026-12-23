import React, { useEffect, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import {
    LayoutDashboard, Compass, Database, SlidersHorizontal, BookOpen,
    CheckSquare, BrainCircuit, LineChart, Sparkles, Radio, Bell,
    History, Settings, LogOut, Sun, Moon, Menu, X, Activity
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useTheme } from '../context/ThemeContext';
import api from '../api';

const NAV_GROUPS = [
    {
        label: 'Overview',
        items: [
            { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
            { to: '/signals', icon: Radio, label: 'BUY / SELL / HOLD' },
        ],
    },
    {
        label: 'NSE Market Data',
        items: [
            { to: '/discovery', icon: Compass, label: 'Stock Discovery' },
            { to: '/stocks', icon: Database, label: 'All NSE Stocks' },
        ],
    },
    {
        label: 'Strategies & Rules',
        items: [
            { to: '/strategies/builder', icon: SlidersHorizontal, label: 'Strategy Builder' },
            { to: '/strategies/predefined', icon: BookOpen, label: 'Predefined Strategies' },
            { to: '/strategies/evaluate', icon: CheckSquare, label: 'Rule Evaluation' },
            { to: '/strategy-history', icon: History, label: 'Strategy History' },
        ],
    },
    {
        label: 'Quant, ML & AI',
        items: [
            { to: '/backtesting', icon: LineChart, label: 'Backtesting' },
            { to: '/ml-analysis', icon: BrainCircuit, label: 'ML Model Analysis' },
            { to: '/explanations', icon: Sparkles, label: 'AI Explanations' },
        ],
    },
    {
        label: 'Account & System',
        items: [
            { to: '/alerts', icon: Bell, label: 'Alerts & Notifs' },
            { to: '/settings', icon: Settings, label: 'Profile & Settings' },
        ],
    },
];

const Navbar = () => {
    const { user, logout } = useAuth();
    const { theme, toggleTheme } = useTheme();
    const location = useLocation();
    const [mobileOpen, setMobileOpen] = useState(false);
    const [sysStatus, setSysStatus] = useState(null);
    const [unread, setUnread] = useState(0);

    useEffect(() => {
        if (!user) return;
        api.get('/auth/system-status').then(r => setSysStatus(r.data)).catch(() => {});
        api.get('/notifications?unread_only=true&limit=1').then(r => setUnread(r.data.unread_count || 0)).catch(() => {});
    }, [user, location.pathname]);

    if (!user) return null;

    const marketOpen = sysStatus?.market_open ?? false;

    const sidebarContent = (
        <div className="flex flex-col h-full">
            <div className="mb-4 flex items-center justify-between px-2">
                <Link to="/" className="flex items-center space-x-2.5" onClick={() => setMobileOpen(false)}>
                    <div className="p-2 bg-primary/15 rounded-xl">
                        <Activity className="text-primary" size={22} />
                    </div>
                    <div>
                        <h1 className="text-sm font-black leading-tight tracking-tight">StockDSS <span className="text-primary">AI</span></h1>
                        <p className="text-[10px] text-foreground/45 font-medium">NSE Strategy Platform</p>
                    </div>
                </Link>
                <button
                    onClick={toggleTheme}
                    className="p-2 rounded-xl bg-background/60 hover:bg-background border border-border/40 transition-all"
                    title={theme === 'dark' ? 'Switch to Light Mode' : 'Switch to Dark Mode'}
                >
                    {theme === 'dark' ? <Sun size={16} className="text-amber-400" /> : <Moon size={16} className="text-indigo-500" />}
                </button>
            </div>

            <div className={`mb-4 mx-1 px-3 py-2 rounded-xl flex items-center gap-2 text-[11px] font-semibold ${marketOpen ? 'bg-emerald-500/10 text-emerald-500' : 'bg-amber-500/10 text-amber-500'}`}>
                <div className={`w-2 h-2 rounded-full shrink-0 ${marketOpen ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'}`} />
                <span className="truncate">{sysStatus?.market_status || 'Checking NSE status...'}</span>
            </div>

            <div className="flex-1 overflow-y-auto space-y-4 pr-1">
                {NAV_GROUPS.map(group => (
                    <div key={group.label}>
                        <p className="px-3 mb-1.5 text-[10px] font-bold uppercase tracking-widest text-foreground/35">
                            {group.label}
                        </p>
                        <div className="space-y-0.5">
                            {group.items.map(({ to, icon: Icon, label }) => {
                                const active = to === '/' ? location.pathname === '/' : location.pathname.startsWith(to);
                                return (
                                    <Link
                                        key={to}
                                        to={to}
                                        onClick={() => setMobileOpen(false)}
                                        className={`flex items-center justify-between px-3 py-2 rounded-xl text-[13px] font-medium transition-all ${
                                            active
                                                ? 'bg-primary text-white shadow-md shadow-primary/25'
                                                : 'text-foreground/70 hover:bg-foreground/5 hover:text-foreground'
                                        }`}
                                    >
                                        <span className="flex items-center gap-2.5 truncate">
                                            <Icon size={16} className="shrink-0" />
                                            <span className="truncate">{label}</span>
                                        </span>
                                        {to === '/alerts' && unread > 0 && (
                                            <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${active ? 'bg-white text-primary' : 'bg-red-500 text-white'}`}>
                                                {unread}
                                            </span>
                                        )}
                                    </Link>
                                );
                            })}
                        </div>
                    </div>
                ))}
            </div>

            <div className="mt-4 pt-3 border-t border-border/40 space-y-2">
                <div className="px-3 py-2 rounded-xl bg-foreground/5">
                    <p className="text-xs font-bold truncate">{user.name}</p>
                    <p className="text-[11px] text-foreground/45 truncate">{user.email}</p>
                </div>
                <button
                    onClick={logout}
                    className="flex items-center gap-2.5 px-3 py-2 w-full rounded-xl hover:bg-red-500/10 text-red-500/80 hover:text-red-500 text-[13px] font-semibold transition-all"
                >
                    <LogOut size={16} />
                    <span>Sign Out</span>
                </button>
            </div>
        </div>
    );

    return (
        <>
            {/* Mobile top bar */}
            <div className="md:hidden flex items-center justify-between px-4 py-3 bg-card border-b border-border/50 sticky top-0 z-40">
                <div className="flex items-center gap-2">
                    <Activity className="text-primary" size={20} />
                    <span className="font-black text-sm">StockDSS <span className="text-primary">AI</span></span>
                </div>
                <button onClick={() => setMobileOpen(v => !v)} className="p-2 rounded-lg hover:bg-foreground/5">
                    {mobileOpen ? <X size={20} /> : <Menu size={20} />}
                </button>
            </div>

            {/* Mobile drawer */}
            {mobileOpen && (
                <div className="md:hidden fixed inset-0 z-50 flex">
                    <div className="w-72 bg-card p-4 border-r border-border shadow-2xl h-full overflow-y-auto">
                        {sidebarContent}
                    </div>
                    <div className="flex-1 bg-black/40" onClick={() => setMobileOpen(false)} />
                </div>
            )}

            {/* Desktop sidebar */}
            <aside className="hidden md:flex md:flex-col w-64 shrink-0 bg-card/80 backdrop-blur-xl border-r border-border/50 p-4 h-screen sticky top-0">
                {sidebarContent}
            </aside>
        </>
    );
};

export default Navbar;
