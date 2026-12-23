import React, { useEffect, useState } from 'react';
import { BrainCircuit, RefreshCw, Play, CheckCircle2 } from 'lucide-react';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts';
import api, { formatTimestamp } from '../api';
import SignalBadge from '../components/SignalBadge';

const MLAnalysis = () => {
    const [models, setModels] = useState([]);
    const [predictions, setPredictions] = useState([]);
    const [training, setTraining] = useState(false);
    const [predicting, setPredicting] = useState(false);
    const [predSymbol, setPredSymbol] = useState('RELIANCE');
    const [horizon, setHorizon] = useState(5);
    const [threshold, setThreshold] = useState(2.0);
    const [latestPred, setLatestPred] = useState(null);
    const [msg, setMsg] = useState('');

    const load = async () => {
        const [mRes, pRes] = await Promise.all([api.get('/ml/models'), api.get('/ml/predictions?limit=20')]);
        setModels(mRes.data.models || []);
        setPredictions(pRes.data.items || []);
    };

    useEffect(() => { load().catch(console.error); }, []);

    const handleTrain = async () => {
        setTraining(true);
        setMsg('Training Logistic Regression, Random Forest, and XGBoost on live NSE historical data...');
        try {
            const res = await api.post('/ml/train', {
                horizon_days: Number(horizon),
                return_threshold_pct: Number(threshold),
                period: '2y',
            });
            setMsg(`Trained ${res.data.models.length} models on ${res.data.dataset_rows} chronological samples. Target: ${res.data.target_definition}`);
            await load();
        } catch (err) {
            setMsg(err.response?.data?.detail || 'Model training failed.');
        } finally {
            setTraining(false);
        }
    };

    const handlePredict = async (e) => {
        e.preventDefault();
        setPredicting(true);
        try {
            const res = await api.post('/ml/predict', { symbol: predSymbol.trim().toUpperCase() });
            setLatestPred(res.data);
            await load();
        } catch (err) {
            setMsg(err.response?.data?.detail || 'Prediction failed.');
        } finally {
            setPredicting(false);
        }
    };

    const activate = async (id) => {
        await api.post(`/ml/models/${id}/activate`);
        await load();
    };

    const activeModel = models.find(m => m.is_active) || models[0];

    return (
        <div className="space-y-6 animate-fade-in">
            <div>
                <h1 className="text-2xl font-black flex items-center gap-2.5">
                    <BrainCircuit className="text-primary" /> ML Model Analysis
                </h1>
                <p className="text-sm text-foreground/55 mt-1">
                    Chronological train/test split &amp; walk-forward validation. Classification accuracy does NOT prove profitability; ML is supporting evidence only.
                </p>
            </div>

            {msg && <div className="px-4 py-3 rounded-xl bg-primary/10 border border-primary/25 text-primary text-sm font-medium">{msg}</div>}

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                {/* Training Panel */}
                <div className="glass-card p-5 space-y-4">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">Train &amp; Compare Models</h2>
                    <div className="grid grid-cols-2 gap-3">
                        <div>
                            <label className="text-[11px] font-semibold uppercase text-foreground/50">Horizon (Trading Days)</label>
                            <input type="number" min={1} max={30} className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                                value={horizon} onChange={e => setHorizon(e.target.value)} />
                        </div>
                        <div>
                            <label className="text-[11px] font-semibold uppercase text-foreground/50">Return Threshold (%)</label>
                            <input type="number" step="0.5" min={0} max={20} className="w-full mt-1 px-3 py-2 rounded-xl bg-background border border-border text-sm"
                                value={threshold} onChange={e => setThreshold(e.target.value)} />
                        </div>
                    </div>
                    <p className="text-xs text-foreground/55">
                        Target definition: <strong>Next {horizon} trading-session return &gt; {threshold}%</strong>
                    </p>
                    <button onClick={handleTrain} disabled={training} className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-primary text-white text-sm font-bold hover:bg-primary-dark disabled:opacity-60">
                        <RefreshCw size={15} className={training ? 'animate-spin' : ''} />
                        {training ? 'Training Models...' : 'Train All Models (LR / RF / XGB)'}
                    </button>
                </div>

                {/* Prediction Panel */}
                <form onSubmit={handlePredict} className="glass-card p-5 space-y-4">
                    <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60">Run Stock Prediction</h2>
                    <div className="flex gap-3">
                        <input className="flex-1 px-3 py-2.5 rounded-xl bg-background border border-border text-sm font-bold uppercase"
                            placeholder="NSE Symbol (e.g. TCS)" value={predSymbol} onChange={e => setPredSymbol(e.target.value)} />
                        <button type="submit" disabled={predicting} className="flex items-center gap-2 px-5 py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700 disabled:opacity-60">
                            <Play size={15} /> {predicting ? '...' : 'Predict'}
                        </button>
                    </div>
                    {latestPred && (
                        <div className="p-4 rounded-xl bg-foreground/5 space-y-2 text-xs">
                            <div className="flex items-center justify-between">
                                <span className="font-black text-sm">{latestPred.symbol} ({latestPred.model_name})</span>
                                <SignalBadge value={latestPred.signal_label} />
                            </div>
                            <div className="flex gap-4 font-semibold">
                                <span className="text-emerald-500">P(Up): {(latestPred.probability_up * 100).toFixed(1)}%</span>
                                <span className="text-red-500">P(Down/Flat): {(latestPred.probability_down * 100).toFixed(1)}%</span>
                                <span>Confidence: {latestPred.confidence}%</span>
                            </div>
                            <p className="text-foreground/65">{latestPred.interpretation}</p>
                        </div>
                    )}
                </form>
            </div>

            {/* Models Comparison Table */}
            <div className="glass-card p-5 overflow-x-auto">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">Trained Models Comparison ({models.length})</h2>
                <table className="w-full text-xs">
                    <thead>
                        <tr className="text-left text-foreground/45 border-b border-border/40">
                            <th className="py-2 pr-3">Model</th>
                            <th className="py-2 px-2">Target</th>
                            <th className="py-2 px-2">Accuracy</th>
                            <th className="py-2 px-2">Precision</th>
                            <th className="py-2 px-2">Recall</th>
                            <th className="py-2 px-2">F1 Score</th>
                            <th className="py-2 px-2">WF Avg F1</th>
                            <th className="py-2 px-2">Samples</th>
                            <th className="py-2 pl-2 text-right">Status</th>
                        </tr>
                    </thead>
                    <tbody>
                        {models.length === 0 ? (
                            <tr><td colSpan={9} className="py-6 text-center text-foreground/45">No trained models yet. Click &ldquo;Train All Models&rdquo; above.</td></tr>
                        ) : models.map(m => (
                            <tr key={m.id} className="border-b border-border/20">
                                <td className="py-2.5 pr-3 font-bold">{m.model_name}</td>
                                <td className="py-2.5 px-2 text-foreground/60">{m.target_definition}</td>
                                <td className="py-2.5 px-2 font-mono">{(m.metrics.accuracy * 100).toFixed(1)}%</td>
                                <td className="py-2.5 px-2 font-mono">{(m.metrics.precision * 100).toFixed(1)}%</td>
                                <td className="py-2.5 px-2 font-mono">{(m.metrics.recall * 100).toFixed(1)}%</td>
                                <td className="py-2.5 px-2 font-mono font-bold">{(m.metrics.f1_score * 100).toFixed(1)}%</td>
                                <td className="py-2.5 px-2 font-mono">{m.walk_forward?.avg_f1_score ? `${(m.walk_forward.avg_f1_score * 100).toFixed(1)}%` : '—'}</td>
                                <td className="py-2.5 px-2">{m.training_samples}/{m.test_samples}</td>
                                <td className="py-2.5 pl-2 text-right">
                                    {m.is_active ? (
                                        <span className="inline-flex items-center gap-1 text-emerald-500 font-bold"><CheckCircle2 size={13} /> Active</span>
                                    ) : (
                                        <button onClick={() => activate(m.id)} className="text-primary font-semibold hover:underline">Activate</button>
                                    )}
                                </td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>

            {activeModel && (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <div className="glass-card p-5">
                        <h3 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">
                            Feature Importance ({activeModel.model_name})
                        </h3>
                        <div className="h-64">
                            <ResponsiveContainer width="100%" height="100%">
                                <BarChart data={(activeModel.feature_importances || []).slice(0, 10)} layout="vertical" margin={{ left: 30 }}>
                                    <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                                    <XAxis type="number" tick={{ fontSize: 10 }} />
                                    <YAxis dataKey="feature" type="category" width={110} tick={{ fontSize: 10 }} />
                                    <Tooltip />
                                    <Bar dataKey="importance" fill="#3b82f6" radius={[0, 6, 6, 0]} />
                                </BarChart>
                            </ResponsiveContainer>
                        </div>
                    </div>
                    <div className="glass-card p-5">
                        <h3 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-4">
                            Confusion Matrix ({activeModel.model_name})
                        </h3>
                        {activeModel.confusion_matrix && (
                            <div className="grid grid-cols-2 gap-3 max-w-sm mx-auto text-center">
                                <div className="p-5 rounded-xl bg-emerald-500/10 border border-emerald-500/20">
                                    <p className="text-[11px] uppercase text-foreground/50">True Negative (0→0)</p>
                                    <p className="text-2xl font-black text-emerald-500 mt-1">{activeModel.confusion_matrix[0][0]}</p>
                                </div>
                                <div className="p-5 rounded-xl bg-amber-500/10 border border-amber-500/20">
                                    <p className="text-[11px] uppercase text-foreground/50">False Positive (0→1)</p>
                                    <p className="text-2xl font-black text-amber-500 mt-1">{activeModel.confusion_matrix[0][1]}</p>
                                </div>
                                <div className="p-5 rounded-xl bg-red-500/10 border border-red-500/20">
                                    <p className="text-[11px] uppercase text-foreground/50">False Negative (1→0)</p>
                                    <p className="text-2xl font-black text-red-500 mt-1">{activeModel.confusion_matrix[1][0]}</p>
                                </div>
                                <div className="p-5 rounded-xl bg-emerald-500/15 border border-emerald-500/30">
                                    <p className="text-[11px] uppercase text-foreground/50">True Positive (1→1)</p>
                                    <p className="text-2xl font-black text-emerald-500 mt-1">{activeModel.confusion_matrix[1][1]}</p>
                                </div>
                            </div>
                        )}
                    </div>
                </div>
            )}

            {/* Prediction History */}
            <div className="glass-card p-5 overflow-x-auto">
                <h2 className="font-bold text-sm uppercase tracking-wider text-foreground/60 mb-3">Recent ML Predictions</h2>
                <table className="w-full text-xs">
                    <thead>
                        <tr className="text-left text-foreground/45 border-b border-border/40">
                            <th className="py-2 pr-3">Symbol</th>
                            <th className="py-2 px-2">Model</th>
                            <th className="py-2 px-2">Signal</th>
                            <th className="py-2 px-2">P(Up)</th>
                            <th className="py-2 px-2">Confidence</th>
                            <th className="py-2 pl-2 text-right">Time</th>
                        </tr>
                    </thead>
                    <tbody>
                        {predictions.length === 0 ? (
                            <tr><td colSpan={6} className="py-6 text-center text-foreground/45">No predictions yet.</td></tr>
                        ) : predictions.map(p => (
                            <tr key={p.id} className="border-b border-border/20">
                                <td className="py-2 pr-3 font-bold">{p.symbol}</td>
                                <td className="py-2 px-2">{p.model_name}</td>
                                <td className="py-2 px-2"><SignalBadge value={p.signal_label} /></td>
                                <td className="py-2 px-2">{(p.probability_up * 100).toFixed(1)}%</td>
                                <td className="py-2 px-2">{p.confidence}%</td>
                                <td className="py-2 pl-2 text-right text-foreground/45">{formatTimestamp(p.predicted_at)}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </div>
    );
};

export default MLAnalysis;
