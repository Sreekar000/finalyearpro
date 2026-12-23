import React, { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
    ResponsiveContainer, ComposedChart, Line, Area, BarChart, Bar,
    XAxis, YAxis, Tooltip, CartesianGrid, ReferenceLine
} from 'recharts';
import { RefreshCw, Sparkles, BookmarkPlus, Scale, ArrowLeft } from 'lucide-react';
import api, { formatINR, formatMarketCap, formatNum, formatPct, formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';
import { useWatchlist } from '../context/WatchlistContext';

const StockDetails = () => {
    const { symbol } = useParams();
    const [stock, setStock] = useState(null);
    const [chart, setChart] = useState([]);
    const [range, setRange] = useState('6m');
    const [loading, setLoading] = useState(true);
    const [analyzing, setAnalyzing] = useState(false);
    const [decision, setDecision] = useState(null);
    const [error, setError] = useState('');
    const [wlMsg, setWlMsg] = useState('');
    const { watchlists, activeWatchlistId, addToWatchlist, createWatchlist } = useWatchlist();

    const loadData = async (refresh = false) => {
        setLoading(true);
        setError('');
        try {
            const [dRes, cRes] = await Promise.all([
                api.get(`/stocks/details/${symbol}`, { params: { refresh } }),
                api.get(`/stocks/chart/${symbol}`, { params: { range, refresh } }),
            ]);
            setStock(dRes.data);
            setChart(cRes.data.data || []);
        } catch (err) {
            setError(err.response?.data?.detail || `Failed to load live data for ${symbol}.`);
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        loadData(false);
    }, [symbol, range]);

    const handleAnalyze = async () => {
        setAnalyzing(true);
        try {
            const res = await api.post('/decisions/analyze', {
                symbol,
                include_ml: true,
                generate_explanation: true,
            });
            setDecision(res.data);
            setStock(prev => prev ? { ...prev, latest_signal: res.data.final_decision } : prev);
        } catch (err) {
            setError(err.response?.data?.detail || 'Decision analysis failed.');
        } finally {
            setAnalyzing(false);
        }
    };

    const handleAddWatchlist = async () => {
        let wlId = activeWatchlistId || watchlists?.[0]?.id;
        if (!wlId) {
            const created = await createWatchlist('Core Watchlist');
            wlId = created?.id;
        }
        if (!wlId) return;
        const r = await addToWatchlist(wlId, `${symbol}.NS`, stock?.company_name || symbol);
        setWlMsg(r.success ? 'Added to watchlist!' : r.message);
        setTimeout(() => setWlMsg(''), 3000);
    };

    if (loading && !stock) {
        return <div className="py-16 text-center text-foreground/50">Fetching live NSE market data for {symbol}...</div>;
    }

    if (error && !stock) {
        return (
            <div className="glass-card p-8 text-center space-y-3">
                <p className="text-red-500 font-semibold">{error}</p>
                <Link to="/stocks" className="text-primary font-semibold hover:underline">← Back to All NSE Stocks</Link>
            </div>
        );
    }

    const fundamentals = [
        ['Market Cap', formatMarketCap(stock.market_cap)],
        ['P/E Ratio', formatNum(stock.pe_ratio, 2)],
        ['Forward P/E', formatNum(stock.forward_pe, 2)],
        ['P/B Ratio', formatNum(stock.pb_ratio, 2)],
        ['ROE', formatNum(stock.roe, 2, '%')],
        ['ROI / ROA', formatNum(stock.roi, 2, '%')],
        ['EPS', formatINR(stock.eps)],
        ['Dividend Yield', formatNum(stock.dividend_yield, 2, '%')],
        ['Debt / Equity', formatNum(stock.debt_to_equity, 2)],
        ['Profit Margin', formatNum(stock.profit_margin, 2, '%')],
        ['52W High', formatINR(stock.week_52_high)],
        ['52W Low', formatINR(stock.week_52_low)],
    ];

    return (
        <div className="space-y-6 animate-fade-in">
            <Link to="/stocks" className="inline-flex items-center gap-1.5 text-xs font-semibold text-foreground/55 hover:text-primary">
                <ArrowLeft size={14} /> Back to All NSE Stocks
            </Link>

            {/* Header */}
            <div className="glass-card p-6 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
                <div>
                    <div className="flex items-center gap-3 flex-wrap">
                        <h1 className="text-3xl font-black tracking-tight">{stock.symbol}</h1>
                        <span className="px-2 py-0.5 rounded-md bg-foreground/10 text-xs font-bold">{stock.exchange}</span>
                        {stock.latest_signal && <SignalBadge value={stock.latest_signal} size="lg" />}
                    </div>
                    <p className="text-sm text-foreground/60 mt-1">{stock.company_name} {stock.sector ? `• ${stock.sector}` : ''}</p>
                    <p className="text-[11px] text-foreground/45 mt-1">
                        Data source: <strong>{stock.data_source}</strong> • Updated: {formatTimestamp(stock.fetched_at || stock.last_updated)}
                    </p>
                </div>

                <div className="flex flex-col lg:items-end gap-3">
                    <div className="flex items-baseline gap-3">
                        <span className="text-3xl font-black">{formatINR(stock.current_price)}</span>
                        <span className={`text-sm font-bold ${(stock.return_1d || 0) >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>
                            {formatPct(stock.return_1d)} (1D)
                        </span>
                    </div>
                    <div className="flex items-center gap-2 flex-wrap">
                        <button onClick={handleAnalyze} disabled={analyzing} className="flex items-center gap-2 px-4 py-2 rounded-xl bg-primary text-white text-xs font-bold hover:bg-primary-dark disabled:opacity-60">
                            <Scale size={14} /> {analyzing ? 'Analyzing...' : 'Run Decision & AI Explain'}
                        </button>
                        <button onClick={handleAddWatchlist} className="flex items-center gap-1.5 px-3 py-2 rounded-xl border border-border text-xs font-semibold hover:bg-foreground/5">
                            <BookmarkPlus size={14} /> Watchlist
                        </button>
                        <button onClick={() => loadData(true)} className="flex items-center gap-1.5 px-3 py-2 rounded-xl border border-border text-xs font-semibold hover:bg-foreground/5">
                            <RefreshCw size={14} className={loading ? 'animate-spin' : ''} /> Refresh
                        </button>
                    </div>
                    {wlMsg && <span className="text-xs text-emerald-500 font-semibold">{wlMsg}</span>}
                </div>
            </div>

            {/* Returns bar */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
                {[
                    ['Daily Return', stock.return_1d],
                    ['Weekly Return', stock.return_1w],
                    ['Monthly Return', stock.return_1m],
                    ['Yearly Return', stock.return_1y],
                ].map(([label, val]) => (
                    <div key={label} className="glass-card p-4">
                        <p className="text-[11px] uppercase font-semibold text-foreground/45">{label}</p>
                        <p className={`text-xl font-black mt-1 ${(val || 0) >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>{formatPct(val)}</p>
                    </div>
                ))}
            </div>

            {/* Decision Engine Output Card */}
            {decision && (
                <div className="glass-card p-6 border-primary/30 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                            <Sparkles className="text-primary" size={20} />
                            <h2 className="text-lg font-black">Decision-Support Analysis</h2>
                            <SignalBadge value={decision.final_decision} size="lg" />
                        </div>
                        <span className="text-xs font-semibold text-foreground/60">
                            Agreement: <strong>{decision.agreement_level}</strong> • Confidence: <strong>{decision.confidence_score}%</strong> • Mode: {decision.conflict_rule_applied}
                        </span>
                    </div>
                    {decision.explanation && (
                        <div className="p-4 rounded-xl bg-foreground/5 text-sm leading-relaxed">
                            {decision.explanation.explanation_text}
                        </div>
                    )}
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                        {(decision.strategy_breakdown || []).map((st, idx) => (
                            <div key={idx} className="p-3 rounded-xl border border-border/40 bg-background/40">
                                <div className="flex items-center justify-between mb-1">
                                    <span className="font-bold truncate pr-2">{st.strategy_name}</span>
                                    <SignalBadge value={st.signal} />
                                </div>
                                <p className="text-foreground/50">{st.conditions_passed}/{st.conditions_total} conditions passed</p>
                            </div>
                        ))}
                    </div>
                </div>
            )}

            {/* Price Chart + Moving Averages */}
            <div className="glass-card p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">Price &amp; Moving Averages</h2>
                    <div className="flex gap-1.5">
                        {['1m', '3m', '6m', '1y', '2y'].map(r => (
                            <button key={r} onClick={() => setRange(r)}
                                className={`px-3 py-1 rounded-lg text-xs font-bold uppercase ${range === r ? 'bg-primary text-white' : 'bg-foreground/5 hover:bg-foreground/10'}`}>
                                {r}
                            </button>
                        ))}
                    </div>
                </div>
                <div className="h-80">
                    <ResponsiveContainer width="100%" height="100%">
                        <ComposedChart data={chart}>
                            <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                            <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={25} />
                            <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
                            <Tooltip />
                            <Area type="monotone" dataKey="close" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.1} strokeWidth={2} name="Close" />
                            <Line type="monotone" dataKey="sma_20" stroke="#10b981" dot={false} strokeWidth={1.3} name="SMA 20" />
                            <Line type="monotone" dataKey="sma_50" stroke="#f59e0b" dot={false} strokeWidth={1.5} name="SMA 50" />
                            <Line type="monotone" dataKey="sma_200" stroke="#ef4444" dot={false} strokeWidth={1.5} name="SMA 200" />
                        </ComposedChart>
                    </ResponsiveContainer>
                </div>
            </div>

            {/* Technical Indicator Charts */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="glass-card p-5">
                    <h3 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">RSI (14)</h3>
                    <div className="h-48">
                        <ResponsiveContainer width="100%" height="100%">
                            <ComposedChart data={chart}>
                                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                                <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={30} />
                                <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                                <Tooltip />
                                <ReferenceLine y={70} stroke="#ef4444" strokeDasharray="4 4" />
                                <ReferenceLine y={30} stroke="#10b981" strokeDasharray="4 4" />
                                <Line type="monotone" dataKey="rsi_14" stroke="#8b5cf6" dot={false} strokeWidth={2} name="RSI(14)" />
                            </ComposedChart>
                        </ResponsiveContainer>
                    </div>
                </div>
                <div className="glass-card p-5">
                    <h3 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">MACD (12, 26, 9)</h3>
                    <div className="h-48">
                        <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={chart}>
                                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                                <XAxis dataKey="date" tick={{ fontSize: 10 }} minTickGap={30} />
                                <YAxis tick={{ fontSize: 10 }} />
                                <Tooltip />
                                <Bar dataKey="macd" fill="#3b82f6" name="MACD" />
                                <Bar dataKey="macd_signal" fill="#f59e0b" name="Signal" />
                            </BarChart>
                        </ResponsiveContainer>
                    </div>
                </div>
            </div>

            {/* Fundamental Metrics Grid */}
            <div className="glass-card p-5">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-4">Fundamental Metrics</h2>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
                    {fundamentals.map(([label, val]) => (
                        <div key={label} className="p-3 rounded-xl bg-foreground/5">
                            <p className="text-[11px] text-foreground/50">{label}</p>
                            <p className="font-black text-sm mt-0.5">{val}</p>
                        </div>
                    ))}
                </div>
            </div>
        </div>
    );
};

export default StockDetails;
