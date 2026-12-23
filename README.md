# AI/ML-Based Stock Market Decision-Support and Strategy Analysis System

> **AI-Powered Stock Discovery, Rule-Based Strategy Evaluation, Signal Generation and Investment Decision-Support Platform**

A full-stack fintech platform supporting the **entire dynamically fetched NSE-listed equity universe**, combining real market data, custom AND/OR strategy rules, 9 predefined quantitative & fundamental strategies, causal historical backtesting against NIFTY 50, walk-forward machine learning models (Logistic Regression, Random Forest, XGBoost), a transparent Decision-Support Engine, grounded LLM/RAG explanations, and automated scheduled scanning with alerts.

> **Disclaimer**: This system is designed purely for analytical decision-support and educational research. It does **not** guarantee stock price movements or investment returns. Classification accuracy does not imply profitability.

---

## Architecture Overview

| Layer | Technology | Location |
|---|---|---|
| **Frontend Dashboard** | React 18, Vite, Tailwind CSS, Recharts, Axios, Lucide Icons | `frontend/` |
| **Primary Backend API** | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, APScheduler | `backend_fastapi/` |
| **Primary Database** | PostgreSQL 16 (SQLite supported for zero-Docker local dev) | `docker-compose.yml` / `.env` |
| **Machine Learning** | Pandas, NumPy, Scikit-learn, XGBoost, Joblib | `backend_fastapi/app/services/ml_service.py` |
| **AI Explanations** | OpenAI / Gemini / Anthropic APIs + Grounded Local RAG Fallback | `backend_fastapi/app/services/ai_explainer.py` |
| **Legacy Node Backend** | Preserved untouched from starter project (Express + SQLite paper trading) | `backend/` |

---

## Key Modules Implemented

1. **Dynamic Market Data & NSE Universe (`app/providers/`)**
   - Dynamically fetches all NSE-listed equities from official `EQUITY_L.csv` archive (with real CSV caching).
   - Modular swappable providers: `YFinanceProvider` (default, zero-key), `TwelveDataProvider`, `AlphaVantageProvider`.
   - Zero fabricated or randomly generated market data.
   - Tracks `data_source` and update timestamp on every stock and signal.
   - Calculates 1D, 1W, 1M, 1Y returns and technical indicators (RSI, MACD, SMA 20/50/200, EMA 20, Bollinger Bands, Volatility).

2. **Custom Strategy Builder & Rule Engine (`app/services/rule_engine.py`)**
   - Dynamic multi-condition rules using `>`, `<`, `==`, `>=`, `<=` and `AND` / `OR`.
   - Supports indicator-vs-threshold and indicator-vs-indicator (e.g., `sma_50 > sma_200`).
   - Missing data safely returns `INSUFFICIENT_DATA` (never silently passes or guesses).
   - Every evaluation stored in `strategy_evaluation_history`.

3. **9 Predefined Strategies (`app/services/predefined_strategies.py`)**
   - Value Investing, Growth Investing, Dividend Investing, Momentum, Moving Average Crossover, RSI-Based, Low P/E, High ROE, and Breakout strategies.
   - Per-user enable/disable, condition customization, and reset-to-default.

4. **Causal Historical Backtesting (`app/services/backtester.py`)**
   - Signals evaluated at `close(t)`, executed at `open(t+1)` to eliminate look-ahead bias.
   - Models brokerage, taxes, and slippage assumptions.
   - Computes Total Return, NIFTY 50 (`^NSEI`) benchmark return, Alpha, CAGR, Max Drawdown, Win Rate, Profit Factor, and Sharpe Ratio.
   - Stores equity curves and trade ledgers in PostgreSQL.

5. **Machine Learning Pipeline (`app/services/ml_service.py`)**
   - Explicit target: whether next *N* trading-session return exceeds *threshold%*.
   - Logistic Regression (baseline), Random Forest, and XGBoost.
   - Chronological 80/20 train/test split + walk-forward `TimeSeriesSplit` validation.
   - Accuracy, Precision, Recall, F1-score, confusion matrix, feature importances, Joblib persistence.
   - ML outputs provide supporting evidence only and never silently override rule consensus.

6. **Decision-Support Engine & AI Explanations**
   - Aggregates custom rules, predefined strategies, and ML outputs with configurable conflict-resolution modes (`conservative`, `weighted`, `rules_first`, `consensus`).
   - Grounded AI explanation module clearly separates factual data from model interpretation and logs every explanation.

7. **14-Page Responsive React Dashboard (`frontend/src/pages/`)**
   - Overview Dashboard, Stock Discovery, All NSE Stocks, Stock Details, Custom Strategy Builder, Predefined Strategies, Strategy Evaluation, ML Model Analysis, Backtesting, AI Explanations, BUY/SELL/HOLD Signals, Alerts & Notifications, Strategy History, Profile & Settings.

---

## Environment Variables

Copy `backend_fastapi/.env.example` → `backend_fastapi/.env` and `frontend/.env.example` → `frontend/.env`.

| Variable | Required | Description |
|---|---|---|
| `DATABASE_URL` | Yes | PostgreSQL URI (e.g. `postgresql+psycopg2://vtp_user:vtp_password@localhost:5432/vtp_dss`) or SQLite for local dev (`sqlite:///./vtp_dss.db`) |
| `JWT_SECRET` | Yes | Strong secret key for JWT signing |
| `MARKET_DATA_PRIMARY` | No | Default: `yfinance` (no API key needed) |
| `TWELVE_DATA_API_KEY` | Optional | Enables `TwelveDataProvider` |
| `ALPHA_VANTAGE_API_KEY` | Optional | Enables `AlphaVantageProvider` |
| `LLM_PROVIDER` | Optional | `openai`, `gemini`, `anthropic`, or `none` (grounded local RAG fallback) |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | Optional | API key for selected LLM provider |
| `SCHEDULER_ENABLED` | No | `true` / `false` (respects IST NSE market hours 09:15–15:30 Mon–Fri & holidays) |
| `SMTP_*` | Optional | SMTP settings for email alerts |

---

## Running Locally (VS Code)

### 1. FastAPI Backend
```powershell
cd backend_fastapi
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Edit .env (set DATABASE_URL to PostgreSQL or sqlite:///./vtp_dss.db for local dev)
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
API docs available at: `http://localhost:8000/docs`

### 2. React Frontend
```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```
Open `http://localhost:5173`

### 3. Run with Docker Compose (PostgreSQL + FastAPI + React/Nginx)
```bash
docker compose up --build
```
- Frontend: `http://localhost:3000`
- FastAPI Backend & Swagger Docs: `http://localhost:8000/docs`
- PostgreSQL: `localhost:5432`

---

## Running Tests

```powershell
cd backend_fastapi
.\.venv\Scripts\python.exe -m pytest -v
```
