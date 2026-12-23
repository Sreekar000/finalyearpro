import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
    Database, CheckCircle2, TrendingUp, TrendingDown, MinusCircle,
    RefreshCw, Sparkles, ArrowRight, BarChart3, Bookmark
} from 'lucide-react';
import {
    ResponsiveContainer, PieChart, Pie, Cell, Tooltip,
    BarChart, Bar, XAxis, YAxis, CartesianGrid
} from 'recharts';
import api, { formatINR, formatNum, formatPct, formatTimestamp } from '../api';
import { SignalBadge, StatCard } from '../components/SignalBadge';
import { useWatchlist } from '../context/WatchlistContext';

const Dashboard = () => {
    const [overview, setOverview] = useState(null);
    const [loading, setLoading] = useState(true);
    const [syncing, setSyncing] = useState(false);
    const [banner, setBanner] = useState('');
    const { watchlists } = useWatchlist();

    const loadOverview = async () => {
        try {
            const res = await api.get('/dashboard/overview');
            setOverview(res.data);
        } catch (err) {
            console.error('Overview load failed:', err);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        loadOverview();
    }, []);

    const handleSyncUniverse = async () => {
        setSyncing(true);
        setBanner('Syncing NSE equity universe and seeding live fundamentals...');
        try {
            const u = await api.post('/stocks/universe/sync');
            const s = await api.post('/stocks/seed-popular?limit=15');
            setBanner(`Synced ${u.data.synced} NSE equities (${u.data.source}) and fetched live data for ${s.data.synced_count} liquid stocks.`);
            await loadOverview();
        } catch (err) {
            setBanner(err.response?.data?.detail || 'Sync failed. Check network connection.');
        } finally {
            setSyncing(false);
        }
    };

    const m = overview?.metrics || {};
    const watchlistItems = watchlists?.[0]?.WatchlistItems || [];

    return (
        <div className="space-y-6 animate-fade-in">
            {/* Header */}
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div>
                    <h1 className="text-2xl md:text-3xl font-black tracking-tight">
                        Decision-Support Overview
                    </h1>
                    <p className="text-sm text-foreground/55 mt-1">
                        AI-Powered Stock Discovery, Rule-Based Strategy Evaluation, Signal Generation &amp; Backtesting
                    </p>
                </div>
                <div className="flex items-center gap-3 flex-wrap">
                    <button
                        onClick={handleSyncUniverse}
                        disabled={syncing}
                        className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-primary text-white font-semibold text-sm hover:bg-primary-dark disabled:opacity-60 shadow-lg shadow-primary/20"
                    >
                        <RefreshCw size={16} className={syncing ? 'animate-spin' : ''} />
                        <span>{syncing ? 'Syncing NSE...' : 'Sync NSE Universe'}</span>
                    </button>
                    <Link
                        to="/signals"
                        className="flex items-center gap-2 px-4 py-2.5 rounded-xl border border-border bg-card hover:bg-foreground/5 font-semibold text-sm"
                    >
                        <span>View All Signals</span>
                        <ArrowRight size={15} />
                    </Link>
                </div>
            </div>

            {banner && (
                <div className="px-4 py-3 rounded-xl bg-primary/10 border border-primary/20 text-sm text-primary font-medium">
                    {banner}
                </div>
            )}

            {/* KPI Cards */}
            <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-5 gap-4">
                <StatCard
                    title="Stocks Covered"
                    value={m.total_stocks_covered?.toLocaleString('en-IN') ?? '0'}
                    subtitle={`${m.stocks_with_fundamentals ?? 0} with live fundamentals`}
                    icon={Database}
                    accent="primary"
                />
                <StatCard
                    title="Evaluated"
                    value={m.stocks_evaluated ?? '0'}
                    subtitle={`${m.total_evaluations ?? 0} rule runs logged`}
                    icon={CheckCircle2}
                    accent="indigo"
                />
                <StatCard
                    title="BUY Signals"
                    value={m.buy_signals ?? '0'}
                    subtitle="Rule + strategy consensus"
                    icon={TrendingUp}
                    accent="emerald"
                />
                <StatCard
                    title="SELL Signals"
                    value={m.sell_signals ?? '0'}
                    subtitle="Exit / bearish conditions"
                    icon={TrendingDown}
                    accent="red"
                />
                <StatCard
                    title="HOLD Signals"
                    value={m.hold_signals ?? '0'}
                    subtitle={`${m.insufficient_data_signals ?? 0} insufficient data`}
                    icon={MinusCircle}
                    accent="amber"
                />
            </div>

            {/* Charts Row */}
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                <div className="glass-card p-5">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-4">Signal Distribution</h2>
                    <div className="h-56">
                        {(overview?.signal_distribution || []).some(d => d.value > 0) ? (
                            <ResponsiveContainer width="100%" height="100%">
                                <PieChart>
                                    <Pie
                                        data={overview.signal_distribution.filter(d => d.value > 0)}
                                        dataKey="value"
                                        nameKey="name"
                                        cx="50%"
                                        cy="50%"
                                        innerRadius={48}
                                        outerRadius={80}
                                        paddingAngle={3}
                                    >
                                        {overview.signal_distribution.filter(d => d.value > 0).map((entry, idx) => (
                                            <Cell key={idx} fill={entry.color} />
                                        ))}
                                    </Pie>
                                    <Tooltip />
                                </PieChart>
                            </ResponsiveContainer>
                        ) : (
                            <div className="h-full flex items-center justify-center text-sm text-foreground/45 text-center px-4">
                                No evaluated signals yet. Open a stock or run a batch scan from BUY / SELL / HOLD Signals.
                            </div>
                        )}
                    </div>
                    <div className="grid grid-cols-2 gap-2 mt-2">
                        {(overview?.signal_distribution || []).map(item => (
                            <div key={item.name} className="flex items-center justify-between text-xs px-2 py-1 rounded-lg bg-foreground/5">
                                <span className="flex items-center gap-1.5">
                                    <span className="w-2.5 h-2.5 rounded-full" style={{ background: item.color }} />
                                    {item.name}
                                </span>
                                <span className="font-bold">{item.value}</span>
                            </div>
                        ))}
                    </div>
                </div>

                <div className="glass-card p-5 lg:col-span-2">
                    <div className="flex items-center justify-between mb-4">
                        <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 flex items-center gap-2">
                            <BarChart3 size={16} className="text-primary" /> Top Backtested Strategies (Avg Return %)
                        </h2>
                        <Link to="/backtesting" className="text-xs font-semibold text-primary hover:underline">Run Backtest →</Link>
                    </div>
                    <div className="h-64">
                        {(overview?.top_strategies || []).length > 0 ? (
                            <ResponsiveContainer width="100%" height="100%">
                                <BarChart data={overview.top_strategies} margin={{ top: 5, right: 16, left: 0, bottom: 20 }}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                                    <XAxis dataKey="strategy_name" tick={{ fontSize: 11 }} interval={0} angle={-12} textAnchor="end" />
                                    <YAxis tick={{ fontSize: 11 }} unit="%" />
                                    <Tooltip />
                                    <Bar dataKey="avg_return_pct" name="Avg Return %" fill="#3b82f6" radius={[6, 6, 0, 0]} />
                                </BarChart>
                            </ResponsiveContainer>
                        ) : (
                            <div className="h-full flex items-center justify-center text-sm text-foreground/45 text-center px-6">
                                No backtest records stored yet. Run a historical backtest to benchmark strategies against NIFTY 50.
                            </div>
                        )}
                    </div>
                </div>
            </div>

            {/* Recently Updated Stocks + Watchlist */}
            <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
                <div className="glass-card p-5 xl:col-span-2 overflow-hidden">
                    <div className="flex items-center justify-between mb-4">
                        <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">Recently Updated NSE Stocks</h2>
                        <Link to="/stocks" className="text-xs font-semibold text-primary hover:underline">Browse All NSE →</Link>
                    </div>
                    <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                            <thead>
                                <tr className="text-left text-[11px] uppercase tracking-wider text-foreground/45 border-b border-border/40">
                                    <th className="py-2.5 pr-3">Symbol</th>
                                    <th className="py-2.5 px-2">Price</th>
                                    <th className="py-2.5 px-2">1D</th>
                                    <th className="py-2.5 px-2">P/E</th>
                                    <th className="py-2.5 px-2">ROE</th>
                                    <th className="py-2.5 px-2">RSI(14)</th>
                                    <th className="py-2.5 px-2">Signal</th>
                                    <th className="py-2.5 pl-2 text-right">Source / Updated</th>
                                </tr>
                            </thead>
                            <tbody>
                                {(overview?.recently_updated || []).length === 0 ? (
                                    <tr>
                                        <td colSpan={8} className="py-8 text-center text-foreground/45">
                                            {loading ? 'Loading dashboard...' : 'Click "Sync NSE Universe" above to populate real live NSE data.'}
                                        </td>
                                    </tr>
                                ) : overview.recently_updated.map(row => (
                                    <tr key={row.symbol} className="border-b border-border/20 hover:bg-foreground/5">
                                        <td className="py-3 pr-3">
                                            <Link to={`/stocks/${row.symbol}`} className="font-bold text-primary hover:underline">
                                                {row.symbol}
                                            </Link>
                                            <p className="text-[11px] text-foreground/45 truncate max-w-[160px]">{row.company_name}</p>
                                        </td>
                                        <td className="py-3 px-2 font-semibold">{formatINR(row.current_price)}</td>
                                        <td className={`py-3 px-2 font-semibold ${(row.return_1d || 0) >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>
                                            {formatPct(row.return_1d)}
                                        </td>
                                        <td className="py-3 px-2">{formatNum(row.pe_ratio, 1)}</td>
                                        <td className="py-3 px-2">{formatNum(row.roe, 1, '%')}</td>
                                        <td className="py-3 px-2">{formatNum(row.rsi_14, 1)}</td>
                                        <td className="py-3 px-2">{row.latest_signal ? <SignalBadge value={row.latest_signal} /> : '—'}</td>
                                        <td className="py-3 pl-2 text-right text-[11px] text-foreground/45">
                                            <div>{row.data_source}</div>
                                            <div>{formatTimestamp(row.fetched_at)}</div>
                                        </td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </div>

                {/* Watchlist & Recent AI Explanations */}
                <div className="space-y-6">
                    <div className="glass-card p-5">
                        <div className="flex items-center justify-between mb-3">
                            <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 flex items-center gap-2">
                                <Bookmark size={15} className="text-primary" /> Watchlist
                            </h2>
                            <Link to="/discovery" className="text-xs font-semibold text-primary hover:underline">Discover →</Link>
                        </div>
                        {watchlistItems.length === 0 ? (
                            <p className="text-xs text-foreground/45 py-4">Add NSE stocks from Stock Details to track them here.</p>
                        ) : (
                            <div className="space-y-2">
                                {watchlistItems.slice(0, 6).map(item => {
                                    const cleanSym = item.stockSymbol.replace('.NS', '');
                                    return (
                                        <Link
                                            key={item.id}
                                            to={`/stocks/${cleanSym}`}
                                            className="flex items-center justify-between px-3 py-2 rounded-xl bg-foreground/5 hover:bg-primary/10 transition-all"
                                        >
                                            <span className="font-bold text-xs">{cleanSym}</span>
                                            <span className="text-[11px] text-foreground/45 truncate max-w-[140px]">{item.companyName}</span>
                                        </Link>
                                    );
                                })}
                            </div>
                        )}
                    </div>

                    <div className="glass-card p-5">
                        <div className="flex items-center justify-between mb-3">
                            <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 flex items-center gap-2">
                                <Sparkles size={15} className="text-primary" /> Recent AI Explanations
                            </h2>
                            <Link to="/explanations" className="text-xs font-semibold text-primary hover:underline">View All →</Link>
                        </div>
                        {(overview?.recent_explanations || []).length === 0 ? (
                            <p className="text-xs text-foreground/45 py-4">No explanations recorded yet.</p>
                        ) : (
                            <div className="space-y-3">
                                {overview.recent_explanations.slice(0, 3).map(exp => (
                                    <div key={exp.id} className="p-3 rounded-xl bg-foreground/5 space-y-1.5">
                                        <div className="flex items-center justify-between">
                                            <Link to={`/stocks/${exp.symbol}`} className="font-bold text-xs text-primary hover:underline">{exp.symbol}</Link>
                                            <SignalBadge value={exp.decision} />
                                        </div>
                                        <p className="text-[11px] text-foreground/65 line-clamp-3">{exp.explanation_text}</p>
                                    </div>
                                ))}
                            </div>
                        )}
                    </div>
                </div>
            </div>

            <div className="text-[11px] text-foreground/40 px-1">
                Disclaimer: This platform provides analytical decision-support based on configured rules, historical backtests, and supporting ML estimates. It does not guarantee stock price movements or investment returns.
            </div>
        </div>
    );
};

export default Dashboard;
