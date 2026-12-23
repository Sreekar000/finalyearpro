import axios from 'axios';
import API_BASE_URL from './config';

const api = axios.create({
    baseURL: API_BASE_URL,
    timeout: 60000,
});

api.interceptors.request.use((config) => {
    const token = localStorage.getItem('token');
    if (token) {
        config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
});

export function formatINR(val, decimals = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    return `₹${Number(val).toLocaleString('en-IN', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
    })}`;
}

export function formatMarketCap(val) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    const num = Number(val);
    if (num >= 1e12) return `₹${(num / 1e12).toFixed(2)}T`;
    if (num >= 1e9) return `₹${(num / 1e7).toFixed(0)} Cr`;
    if (num >= 1e7) return `₹${(num / 1e7).toFixed(2)} Cr`;
    return `₹${num.toLocaleString('en-IN')}`;
}

export function formatNum(val, decimals = 2, suffix = '') {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    return `${Number(val).toFixed(decimals)}${suffix}`;
}

export function formatPct(val, decimals = 2) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return '—';
    const n = Number(val);
    return `${n >= 0 ? '+' : ''}${n.toFixed(decimals)}%`;
}

export function formatTimestamp(ts) {
    if (!ts) return '—';
    try {
        return new Date(ts).toLocaleString('en-IN', {
            day: '2-digit',
            month: 'short',
            hour: '2-digit',
            minute: '2-digit',
        });
    } catch {
        return ts;
    }
}

export default api;
