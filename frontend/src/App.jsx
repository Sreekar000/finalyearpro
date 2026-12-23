import React from 'react';
import { BrowserRouter as Router, Routes, Route, Navigate } from 'react-router-dom';
import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { WatchlistProvider } from './context/WatchlistContext';
import { MarketDataProvider } from './context/MarketDataContext';
import Navbar from './components/Navbar';

// All 14 Required Pages
import Dashboard from './pages/Dashboard';
import Discovery from './pages/Discovery';
import Stocks from './pages/Stocks';
import StockDetails from './pages/StockDetails';
import StrategyBuilder from './pages/StrategyBuilder';
import PredefinedStrategies from './pages/PredefinedStrategies';
import StrategyEvaluation from './pages/StrategyEvaluation';
import MLAnalysis from './pages/MLAnalysis';
import Backtesting from './pages/Backtesting';
import Explanations from './pages/Explanations';
import Signals from './pages/Signals';
import Alerts from './pages/Alerts';
import StrategyHistory from './pages/StrategyHistory';
import Settings from './pages/Settings';
import Login from './pages/Login';
import Signup from './pages/Signup';

const PrivateRoute = ({ children }) => {
    const { user, loading } = useAuth();
    if (loading) return (
        <div className="flex h-screen items-center justify-center bg-background">
            <div className="flex flex-col items-center gap-4">
                <div className="w-10 h-10 border-4 border-primary/30 border-t-primary rounded-full animate-spin" />
                <p className="text-foreground/45 text-sm font-medium">Loading StockDSS AI...</p>
            </div>
        </div>
    );
    return user ? children : <Navigate to="/login" />;
};

const AppContent = () => {
    const { user } = useAuth();
    return (
        <div className="min-h-screen bg-background flex flex-col md:flex-row transition-colors duration-300">
            {user && <Navbar />}
            <main className="flex-1 p-4 md:p-7 overflow-y-auto min-w-0">
                <Routes>
                    <Route path="/login" element={<Login />} />
                    <Route path="/signup" element={<Signup />} />
                    <Route path="/" element={<PrivateRoute><Dashboard /></PrivateRoute>} />
                    <Route path="/discovery" element={<PrivateRoute><Discovery /></PrivateRoute>} />
                    <Route path="/stocks" element={<PrivateRoute><Stocks /></PrivateRoute>} />
                    <Route path="/stocks/:symbol" element={<PrivateRoute><StockDetails /></PrivateRoute>} />
                    <Route path="/strategies/builder" element={<PrivateRoute><StrategyBuilder /></PrivateRoute>} />
                    <Route path="/strategies/predefined" element={<PrivateRoute><PredefinedStrategies /></PrivateRoute>} />
                    <Route path="/strategies/evaluate" element={<PrivateRoute><StrategyEvaluation /></PrivateRoute>} />
                    <Route path="/ml-analysis" element={<PrivateRoute><MLAnalysis /></PrivateRoute>} />
                    <Route path="/backtesting" element={<PrivateRoute><Backtesting /></PrivateRoute>} />
                    <Route path="/explanations" element={<PrivateRoute><Explanations /></PrivateRoute>} />
                    <Route path="/signals" element={<PrivateRoute><Signals /></PrivateRoute>} />
                    <Route path="/alerts" element={<PrivateRoute><Alerts /></PrivateRoute>} />
                    <Route path="/strategy-history" element={<PrivateRoute><StrategyHistory /></PrivateRoute>} />
                    <Route path="/settings" element={<PrivateRoute><Settings /></PrivateRoute>} />
                    <Route path="*" element={<Navigate to="/" />} />
                </Routes>
            </main>
        </div>
    );
};

function App() {
    return (
        <ThemeProvider>
            <AuthProvider>
                <MarketDataProvider>
                    <WatchlistProvider>
                        <Router>
                            <AppContent />
                        </Router>
                    </WatchlistProvider>
                </MarketDataProvider>
            </AuthProvider>
        </ThemeProvider>
    );
}

export default App;
