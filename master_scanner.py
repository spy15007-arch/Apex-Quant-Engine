import os
import requests
import json
import time
import threading
import yfinance as yf
import pandas as pd
import numpy as np
import datetime
import math
import warnings
warnings.filterwarnings('ignore')

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
BASE_CAPITAL_PER_TRADE = 50000  
HIGH_CONVICTION_MULTIPLIER = 2  

# --- INSTITUTIONAL THREAD-SAFE RATE LIMITER ---
class RateLimitedSession(requests.Session):
    def __init__(self):
        super().__init__()
        self._lock = threading.Lock()
        self._last_call = 0.0

    def request(self, *args, **kwargs):
        with self._lock:
            now = time.time()
            elapsed = now - self._last_call
            if elapsed < 0.35:
                time.sleep(0.35 - elapsed)
            self._last_call = time.time()
        return super().request(*args, **kwargs)

session = RateLimitedSession()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36',
    'Accept': '*/*',
    'Connection': 'keep-alive'
})

SECTOR_INDICES = {
    "^CNXAUTO": "Consumer Cyclical",
    "^CNXIT": "Technology",
    "^CNXMETAL": "Basic Materials",
    "^CNXREALTY": "Real Estate",
    "^CNXENERGY": "Energy",
    "^CNXPHARMA": "Healthcare",
    "^CNXFMCG": "Consumer Defensive",
    "^CNXINFRA": "Industrials",
    "^NSEBANK": "Financial Services"
}

def send_telegram_message(message):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID: return
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    message_chunks = [message[i:i+3800] for i in range(0, len(message), 3800)] if len(message) > 3800 else [message]
    for chunk in message_chunks:
        try: 
            res = requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": chunk, "parse_mode": "Markdown", "disable_web_page_preview": True})
            if res.status_code != 200:
                clean_text = chunk.replace("*", "").replace("`", "")
                requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": clean_text, "disable_web_page_preview": True})
        except: pass

def maintenance_purge():
    now_ist = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)
    if now_ist.weekday() >= 5 and os.path.exists("sent_alerts.json"): 
        try: os.remove("sent_alerts.json")
        except: pass

def is_market_open():
    now_ist = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=5, minutes=30)
    if now_ist.weekday() >= 5: return False 
    nse_holidays = ["01-26", "03-24", "04-14", "05-01", "08-15", "10-02", "12-25"]
    return False if now_ist.strftime("%m-%d") in nse_holidays else True

STATIC_FNO = [
    "AARTIIND", "ABB", "ABBOTINDIA", "ABCAPITAL", "ABFRL", "ACC", "ACCELYA", "ACE", "ADANIENSOL", "ADANIENT", 
    "ADANIGREEN", "ADANIPORTS", "ADANIPOWER", "ALKEM", "AMBUJACEM", "APOLLOHOSP", "APOLLOTYRE", "ASHOKLEY", "ASIANPAINT", 
    "ASTRAL", "ATUL", "AUBANK", "AUROPHARMA", "AXISBANK", "BAJAJ-AUTO", "BAJAJFINSV", "BAJFINANCE", "BALKRISIND", 
    "BALRAMCHIN", "BANDHANBNK", "BANKBARODA", "BATAINDIA", "BEL", "BERGEPAINT", "BHARATFORG", "BHARTIARTL", "BHEL", 
    "BIOCON", "BOSCHLTD", "BPCL", "BRITANNIA", "CANBK", "CANFINHOME", "CHAMBLFERT", "CHOLAFIN", "CIPLA", "COALINDIA", 
    "COFORGE", "COLPAL", "CONCOR", "COROMANDEL", "CROMPTON", "CUB", "CUMMINSIND", "DABUR", "DALBHARAT", "DEEPAKNTR", 
    "DIVISLAB", "DIXON", "DLF", "DRREDDY", "EICHERMOT", "ESCORTS", "EXIDEIND", "FEDERALBNK", "GAIL", "GLENMARK", 
    "GMRAIRPORT", "GNFC", "GODREJCP", "GODREJPROP", "GRANULES", "GRASIM", "GUJENERGY", "HAL", "HAVELLS", "HCLTECH", 
    "HDFCAMC", "HDFCBANK", "HDFCLIFE", "HEROMOTOCO", "HINDALCO", "HINDCOPPER", "HINDPETRO", "HINDUNILVR", "ICICIBANK", 
    "ICICIGI", "ICICIPRULI", "IDEA", "IDFCFIRSTB", "IEX", "IGL", "INDHOTEL", "INDIACEM", "INDIAMART", "INDIGO", 
    "INDUSINDBK", "INFY", "IOC", "IPCALAB", "IRCTC", "ITC", "JINDALSTEL", "JSWSTEEL", "JUBLFOOD", "KOTAKBANK", 
    "LALPATHLAB", "LAURUSLABS", "LICHSGFIN", "LT", "LTM", "LTTS", "LUPIN", "M&M", "M&MFIN", "MANAPPURAM", "MARICO", 
    "MARUTI", "UNITDSPR", "MCX", "METROPOLIS", "MFSL", "MGL", "MOTHERSON", "MPHASIS", "MRF", "MUTHOOTFIN", "NATIONALUM", 
    "NAUKRI", "NAVINFLUOR", "NESTLEIND", "NMDC", "NTPC", "OBEROIRLTY", "OFSS", "ONGC", "PAGEIND", "PETRONET", 
    "PFC", "PIDILITIND", "PIIND", "PNB", "POLYCAB", "POWERGRID", "PVRINOX", "RAMCOCEM", "RBLBANK", "RECLTD", "RELIANCE", 
    "SAIL", "SBICARD", "SBILIFE", "SBIN", "SHREECEM", "SHRIRAMFIN", "SIEMENS", "SRF", "SUNPHARMA", "SUNTV", "SYNGENE", 
    "TATACHEM", "TATACOMM", "TATACONSUM", "TMPV", "TMCV", "TATAPOWER", "TATASTEEL", "TCS", "TECHM", "TITAN", "TORNTPHARM", 
    "TRENT", "TVSMOTOR", "UBL", "ULTRACEMCO", "UPL", "VEDL", "VOLTAS", "WIPRO", "ZEEL", "ZYDUSLIFE"
]

EXTENDED_FALLBACK = list(set(("360ONE 3IINFOLTD 3MINDIA 5PAISA 63MOONS AARTIIND ACC ADANIENT ADANIPORTS APOLLOHOSP ASIANPAINT AXISBANK BAJAJ-AUTO BAJFINANCE BEL BHARTIARTL COALINDIA HDFCBANK INFY ITC LT MARUTI RELIANCE SBIN TCS TITAN TRENT WIPRO").split()))

def get_complete_nse_universe():
    headers = {'User-Agent': 'Mozilla/5.0'}
    symbols = set()
    urls = [
        "https://archives.nseindia.com/content/indices/ind_niftytotalmarket_list.csv",
        "https://archives.nseindia.com/content/indices/ind_niftymicrocap250_list.csv"
    ]
    for url in urls:
        try:
            r = requests.get(url, headers=headers, timeout=10)
            if r.status_code == 200:
                for line in r.text.splitlines()[1:]:
                    parts = line.split(',')
                    if parts and parts[0].strip():
                        sym = parts[0].strip().replace('"', '')
                        if sym.isalnum() and not any(sub in sym for sub in ["BEES", "ETF", "LIQUID", "GSEC", "SGB", "INFRA"]):
                            symbols.add(sym)
        except: continue
        
    symbols.update(STATIC_FNO)
    symbols.update(EXTENDED_FALLBACK)
    return sorted(list(symbols))

def calculate_leading_sectors(nifty_return_20d):
    leading_sectors = set()
    try:
        data = yf.download(list(SECTOR_INDICES.keys()), period="3mo", interval="1d", progress=False, threads=True, session=session)
        if not data.empty:
            closes = data['Close'] if isinstance(data.columns, pd.MultiIndex) else data
            sector_scores = {}
            for ticker, yf_sec_name in SECTOR_INDICES.items():
                if ticker in closes.columns:
                    s_series = closes[ticker].dropna()
                    if len(s_series) >= 25:
                        s_ret_20d = float(s_series.iloc[-1] / s_series.iloc[-20] - 1)
                        s_ema20 = float(s_series.ewm(span=20).mean().iloc[-1])
                        s_close = float(s_series.iloc[-1])
                        rs_vs_nifty = s_ret_20d - nifty_return_20d
                        if rs_vs_nifty > 0 and s_close >= s_ema20: sector_scores[yf_sec_name] = rs_vs_nifty
            leading_sectors = {s[0] for s in sorted(sector_scores.items(), key=lambda x: x[1], reverse=True)[:4]}
    except: pass
    return leading_sectors

def download_in_chunks(tickers, chunk_size=150):
    opens_list, closes_list, highs_list, lows_list, vols_list = [], [], [], [], []
    for i in range(0, len(tickers), chunk_size):
        chunk = tickers[i:i+chunk_size]
        print(f"📡 Downloading chunk {i//chunk_size + 1}/{math.ceil(len(tickers)/chunk_size)}...")
        d = yf.download(chunk, period="1y", interval="1d", progress=False, threads=True, session=session)
        if not d.empty:
            if isinstance(d.columns, pd.MultiIndex):
                if 'Open' in d.columns.levels[0]: opens_list.append(d['Open'])
                if 'Close' in d.columns.levels[0]: closes_list.append(d['Close'])
                if 'High' in d.columns.levels[0]: highs_list.append(d['High'])
                if 'Low' in d.columns.levels[0]: lows_list.append(d['Low'])
                if 'Volume' in d.columns.levels[0]: vols_list.append(d['Volume'])
            else: 
                sym = chunk[0]
                opens_list.append(d[['Open']].rename(columns={'Open': sym}))
                closes_list.append(d[['Close']].rename(columns={'Close': sym}))
                highs_list.append(d[['High']].rename(columns={'High': sym}))
                lows_list.append(d[['Low']].rename(columns={'Low': sym}))
                vols_list.append(d[['Volume']].rename(columns={'Volume': sym}))
        
    opens = pd.concat(opens_list, axis=1) if opens_list else pd.DataFrame()
    closes = pd.concat(closes_list, axis=1) if closes_list else pd.DataFrame()
    highs = pd.concat(highs_list, axis=1) if highs_list else pd.DataFrame()
    lows = pd.concat(lows_list, axis=1) if lows_list else pd.DataFrame()
    volumes = pd.concat(vols_list, axis=1) if vols_list else pd.DataFrame()
    
    opens = opens.loc[:, ~opens.columns.duplicated()]
    closes = closes.loc[:, ~closes.columns.duplicated()]
    highs = highs.loc[:, ~highs.columns.duplicated()]
    lows = lows.loc[:, ~lows.columns.duplicated()]
    volumes = volumes.loc[:, ~volumes.columns.duplicated()]
    return opens, closes, highs, lows, volumes

def get_new_alerts(df, category_name):
    if df.empty: return df
    today_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    alert_file = "sent_alerts.json"
    try:
        with open(alert_file, "r") as f: alerts_db = json.load(f) if os.path.exists(alert_file) else {}
    except: alerts_db = {}
    if alerts_db.get("date") != today_str: alerts_db = {"date": today_str, "sent": []}
    new_rows = []
    for idx, row in df.iterrows():
        alert_id = f"{row['Stock']}_{row['Tag']}_{category_name}"
        if alert_id not in alerts_db["sent"]:
            new_rows.append(row)
            alerts_db["sent"].append(alert_id)
    with open(alert_file, "w") as f: json.dump(alerts_db, f)
    return pd.DataFrame(new_rows)

def calculate_dynamic_targets(close_p, atr, df_h, df_l):
    diff = max(2.0, float(df_h.tail(20).max()) - float(df_l.tail(20).min()))
    t1 = round((close_p + 1.2 * atr + close_p + diff * 0.236) / 2, 1)
    t2 = round((close_p + 2.2 * atr + close_p + diff * 0.382) / 2, 1)
    t3 = round((close_p + 3.5 * atr + close_p + diff * 0.618) / 2, 1)
    return t1, t2, t3

def check_structure_hh_hl(df_h, df_l):
    if len(df_h) < 20: return True
    return (df_h.iloc[-10:].max() >= df_h.iloc[-20:-10].max()) and (df_l.iloc[-10:].min() >= df_l.iloc[-20:-10].min())

def check_bullish_divergence(closes, rsi):
    try:
        if len(closes) < 30: return False
        w1_c, w2_c = closes.iloc[-25:-10], closes.iloc[-10:]
        p1, p2 = w1_c.min(), w2_c.min()
        r1, r2 = rsi.loc[w1_c.idxmin()], rsi.loc[w2_c.idxmin()]
        if (p2 < p1 and r2 > r1) or (p2 > p1 and r2 < r1): return True
    except: pass
    return False

def check_ascending_trendline_support(df_w_c, df_w_l, df_w_h, lookback_weeks=40):
    try:
        if len(df_w_c) < lookback_weeks: return False, 0.0, None, None
        lows = df_w_l.tail(lookback_weeks).values
        dates = df_w_l.tail(lookback_weeks).index
        n = len(lows)
        
        idx1 = int(np.argmin(lows[: int(n * 0.55)]))
        l1 = lows[idx1]
        d1 = dates[idx1].strftime('%Y-%m-%d')
        
        idx2_search = lows[idx1 + 4 : n - 1]
        if len(idx2_search) < 3: return False, 0.0, None, None
        idx2 = idx1 + 4 + int(np.argmin(idx2_search))
        l2 = lows[idx2]
        
        if l2 <= l1 or (idx2 - idx1) < 5: return False, 0.0, None, None
        slope = (l2 - l1) / (idx2 - idx1)
        curr_idx = n - 1
        projected_tl = l2 + slope * (curr_idx - idx2)
        curr_close, curr_low = float(df_w_c.iloc[-1]), float(df_w_l.iloc[-1])
        
        is_testing = (curr_low <= projected_tl * 1.025) and (curr_close >= projected_tl * 0.985)
        violations = np.sum(lows[idx1:curr_idx] < (l1 + slope * (np.arange(idx1, curr_idx) - idx1)) * 0.97)
        
        if is_testing and violations <= 1: 
            return True, round(projected_tl, 2), d1, round(l1, 2)
    except: pass
    return False, 0.0, None, None

def analyze_early_breakout_sweet_spot(stock_df):
    """
    Catches Post-Squeeze Breakout Continuation setups in Days 1-4:
    1) Rising 200 EMA + prior Bollinger Band squeeze
    2) Volume-backed breakout above Upper BB & 20D high within last 4 sessions
    3) Bullish MA fan-out (Close > 9 > 20 > 50 > 200 EMA) without overextension (1.5%-8% above 20 EMA)
    4) Holding above breakout midpoint with volume dry-up on red pause candles
    5) Fresh Wilder's RSI(14) momentum in the 60-72 sweet spot
    """
    if stock_df is None or len(stock_df) < 200:
        return None

    close = stock_df['Close'].astype(float)
    open_p = stock_df['Open'].astype(float)
    high = stock_df['High'].astype(float)
    low = stock_df['Low'].astype(float)
    vol = stock_df['Volume'].astype(float)

    c_now = float(close.iloc[-1])
    avg_turnover_cr = float((close * vol).rolling(20).mean().iloc[-1]) / 1e7
    if c_now < 50 or avg_turnover_cr < 10:
        return None

    # Moving Averages
    ema9 = close.ewm(span=9, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    ema200 = close.ewm(span=200, adjust=False).mean()

    # Bollinger Bands (20, 2)
    bb_mid = close.rolling(20).mean()
    bb_std = close.rolling(20).std()
    bb_upper = bb_mid + (2 * bb_std)
    bb_lower = bb_mid - (2 * bb_std)
    bb_width = (bb_upper - bb_lower) / bb_mid

    # Wilder's RSI (14) + 14-period Signal Line (matches TradingView)
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, 1e-9)
    rsi = 100 - (100 / (1 + rs))
    rsi_ma = rsi.rolling(14).mean()

    vol_sma20 = vol.rolling(20).mean()
    prior_20h = high.shift(1).rolling(20).max()

    # 1. Rising 200 EMA & Prior Bollinger Squeeze (5 to 20 bars ago)
    rising_200 = float(ema200.iloc[-1]) > float(ema200.iloc[-20])
    prior_squeeze = float(bb_width.iloc[-20:-4].min()) < float(bb_width.iloc[-60:].median())
    if not (rising_200 and prior_squeeze):
        return None

    # 2. Volume-backed breakout occurred within the last 4 sessions
    bo_pos = None
    for offset in range(-4, 0):
        if (
            float(close.iloc[offset]) > float(bb_upper.iloc[offset])
            and float(close.iloc[offset]) > float(prior_20h.iloc[offset])
            and float(vol.iloc[offset]) >= 1.5 * float(vol_sma20.iloc[offset])
        ):
            bo_pos = len(stock_df) + offset
            break

    if bo_pos is None:
        return None

    days_since_bo = (len(stock_df) - 1) - bo_pos
    bo_mid = (float(high.iloc[bo_pos]) + float(low.iloc[bo_pos])) / 2.0
    bo_low = float(low.iloc[bo_pos])
    bo_vol = float(vol.iloc[bo_pos])
    bo_vol_ratio = bo_vol / max(float(vol_sma20.iloc[bo_pos]), 1.0)

    # 3. Bullish MA alignment & Anti-Chase Cap
    e9, e20, e50, e200 = float(ema9.iloc[-1]), float(ema20.iloc[-1]), float(ema50.iloc[-1]), float(ema200.iloc[-1])
    ma_stacked = (c_now > e9 > e20 > e50 > e200)
    dist_ema20 = (c_now - e20) / e20
    ema_pinch = abs(e20 - e50) / e50 <= 0.05
    not_extended = (0.015 <= dist_ema20 <= 0.08) and ema_pinch

    # 4. Holding gains tightly (dry-up on red pause candle)
    holding_pivot = c_now >= bo_mid
    o_now = float(open_p.iloc[-1])
    v_now = float(vol.iloc[-1])
    is_red_today = c_now < o_now
    today_vol_ratio = v_now / max(float(vol_sma20.iloc[-1]), 1.0)
    healthy_vol = (v_now < bo_vol) if is_red_today else True

    # 5. Fresh RSI Momentum (60-72, above signal line, broke out from below 55 recently)
    rsi_now = float(rsi.iloc[-1])
    rsi_fresh = (
        60.0 <= rsi_now <= 72.0
        and rsi_now > float(rsi_ma.iloc[-1])
        and float(rsi.iloc[-12:-2].min()) < 55.0
    )

    if not all([ma_stacked, not_extended, holding_pivot, healthy_vol, rsi_fresh]):
        return None

    # Classify exact stage inside the circled pocket
    body_pct = abs(c_now - o_now) / max(o_now, 1.0)
    if days_since_bo == 0:
        stage = "Day 1 Ignition"
    elif is_red_today or (body_pct <= 0.015 and v_now < bo_vol):
        stage = "Tight Pause (Sweet Spot)"
    else:
        stage = "Early Continuation"

    # Protective Stop-Loss: higher of breakout candle low or 20 EMA
    sl_level = round(max(bo_low, e20), 1)
    if sl_level >= c_now:
        sl_level = round(e20, 1)
    if (c_now - sl_level) <= 0:
        return None

    risk_pct = round(((c_now - sl_level) / c_now) * 100.0, 2)

    return {
        "Stage": stage,
        "Days_Since_BO": days_since_bo,
        "Dist_20EMA_%": round(dist_ema20 * 100.0, 2),
        "RSI_Wilder": round(rsi_now, 1),
        "BO_Vol_x": round(bo_vol_ratio, 2),
        "Today_Vol_x": round(today_vol_ratio, 2),
        "Turnover_Cr": round(avg_turnover_cr, 1),
        "Pivot_SL": sl_level,
        "Risk_%": risk_pct,
        "BO_Mid": round(bo_mid, 2)
    }

def format_telegram_text(df_stocks, title, regime="Neutral"):
    msg = f"🚨 *{title}* 🚨\n🧭 Macro Regime: *{regime}*\n\n"
    if not df_stocks.empty:
        msg += "📊 *TOP CONVICTION SETUPS*\n\n"
        for idx, r in df_stocks.head(20).reset_index().iterrows():
            stock_clean = r['Stock'].replace(" (↑)", "")
            msg += f"{idx+1}. *{stock_clean}* | *{r['Tag']}*\n"
            msg += f"   🏆 Score: *{r['Score']}/100* | RS vs Nifty: *{r['RS_Rating']}*\n"
            msg += f"   ⚡ *Entry Zone: {r.get('EntryZone', '₹'+str(r['Entry']))}* | SL: ₹{r['EqSL']}\n"
            msg += f"   🎯 TGTs: T1: ₹{r['EqT1']} | T2: ₹{r['EqT2']} | T3: ₹{r['EqT3']}\n"
            if 'Dist_20EMA_%' in r and pd.notna(r['Dist_20EMA_%']):
                msg += f"   📐 vs 20EMA: *+{r['Dist_20EMA_%']}%* | BO Vol: *{r['BO_Vol_x']}x* | Risk: *{r['Risk_%']}%*\n"
            msg += f"   🔗 [TradingView](https://in.tradingview.com/chart/?symbol=NSE:{r['RawStock']})\n\n"
    return msg

def run():
    print("🚀 Starting Automated Daily/Weekly Quant Scanner...")
    maintenance_purge()
    if os.environ.get("GITHUB_ACTIONS") == "true" and os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch" and not is_market_open(): 
        print("Market closed. Skipping execution.")
        return

    nifty_df = yf.download("^NSEI", period="1y", interval="1d", progress=False, session=session)
    nifty_return_20d, nifty_return_60d = 0.0, 0.0
    if not nifty_df.empty:
        if isinstance(nifty_df.columns, pd.MultiIndex): nifty_df.columns = nifty_df.columns.get_level_values(0)
        n_close = nifty_df['Close'].dropna()
        if len(n_close) >= 65:
            nifty_return_20d = float(n_close.iloc[-1] / n_close.iloc[-20] - 1)
            nifty_return_60d = float(n_close.iloc[-1] / n_close.iloc[-60] - 1)

    leading_sectors = calculate_leading_sectors(nifty_return_20d)
    universe = get_complete_nse_universe()
    
    opens, closes, highs, lows, volumes = download_in_chunks([f"{s}.NS" for s in universe], chunk_size=150)
    if closes.empty: return

    ema_50_daily = closes.ewm(span=50).mean()
    total_stocks = len(closes.columns)
    stocks_above_50ema = (closes.iloc[-1] > ema_50_daily.iloc[-1]).sum()
    breadth_50_pct = stocks_above_50ema / total_stocks if total_stocks > 0 else 0
    breadth_str = f"Breadth: {breadth_50_pct*100:.1f}% > 50EMA"
    if breadth_50_pct > 0.60: nifty_regime = f"🟢 Bullish Market Trend ({breadth_str})"
    elif breadth_50_pct < 0.40: nifty_regime = f"🔴 Bearish - Capital Protection Mode ({breadth_str})"
    else: nifty_regime = f"🟡 Neutral Consolidation ({breadth_str})"

    # --- ADVANCED PORTFOLIO OUTCOME ENGINE ---
    portfolio_file = "portfolio.csv"
    if os.path.exists(portfolio_file): 
        pf = pd.read_csv(portfolio_file)
    else: 
        pf = pd.DataFrame(columns=['Stock', 'RawStock', 'Entry', 'Qty', 'Current_SL', 'T1', 'T2', 'T3', 'Status', 'Sector'])
        
    active_sectors_count, trail_alerts = {}, []
    if not pf.empty:
        for col in ['Exit_Price', 'Outcome', 'Realized_R', 'Initial_SL', 'Sector']:
            if col not in pf.columns: pf[col] = None

        for i, row in pf.iterrows():
            if row['Status'] != 'Active': continue
            sym, sec = row['RawStock'], row.get('Sector', 'Unknown')
            if sec == 'Unknown' or pd.isna(sec) or sec is None:
                try: 
                    sec = yf.Ticker(f"{sym}.NS", session=session).info.get('sector', 'Unknown')
                    pf.at[i, 'Sector'] = sec
                except: sec = 'Unknown'
            active_sectors_count[sec] = active_sectors_count.get(sec, 0) + 1
            
            ticker = f"{sym}.NS"
            if ticker in closes.columns:
                latest_p, curr_sl, entry_p = float(closes[ticker].iloc[-1]), float(row['Current_SL']), float(row['Entry'])
                t1, t2 = float(row['T1']), float(row['T2'])
                
                if latest_p < curr_sl: 
                    pf.at[i, 'Status'] = 'Closed'
                    pf.at[i, 'Exit_Price'] = curr_sl
                    
                    if curr_sl > entry_p:
                        pf.at[i, 'Outcome'] = 'Win'
                        trail_alerts.append(f"🟢 *PROFIT LOCKED:* {sym} closed at trailing SL (₹{curr_sl}).")
                    elif curr_sl == entry_p:
                        pf.at[i, 'Outcome'] = 'Breakeven'
                        trail_alerts.append(f"🟡 *BREAKEVEN:* {sym} closed at cost (₹{curr_sl}).")
                    else:
                        pf.at[i, 'Outcome'] = 'Loss'
                        trail_alerts.append(f"🔴 *STOP OUT:* {sym} hit initial SL (₹{curr_sl}).")
                        
                    init_sl_val = float(row['Current_SL']) if pd.isna(row.get('Initial_SL')) or row.get('Initial_SL') is None else float(row.get('Initial_SL'))
                    initial_risk = entry_p - init_sl_val
                    pf.at[i, 'Realized_R'] = round((curr_sl - entry_p) / initial_risk, 2) if initial_risk > 0 else 0

                elif latest_p >= t2 and curr_sl < t1: 
                    if pd.isna(row.get('Initial_SL')) or row.get('Initial_SL') is None: pf.at[i, 'Initial_SL'] = curr_sl
                    pf.at[i, 'Current_SL'] = t1
                    trail_alerts.append(f"🟢 *PROFIT LOCK:* {sym} hit T2! SL moved to T1 (₹{t1}).")
                elif latest_p >= t1 and curr_sl < entry_p: 
                    if pd.isna(row.get('Initial_SL')) or row.get('Initial_SL') is None: pf.at[i, 'Initial_SL'] = curr_sl
                    pf.at[i, 'Current_SL'] = entry_p
                    trail_alerts.append(f"🟡 *BREAKEVEN:* {sym} hit T1! SL moved to Cost (₹{entry_p}).")
                    
        pf.to_csv(portfolio_file, index=False)
        if trail_alerts: send_telegram_message("🔔 *PORTFOLIO OUTCOME ENGINE*\n\n" + "\n".join(trail_alerts))

    closes_weekly = closes.resample('W').last().dropna(how='all')
    highs_weekly = highs.resample('W').max().dropna(how='all')
    lows_weekly = lows.resample('W').min().dropna(how='all')
    
    ema_20_daily = closes.ewm(span=20).mean()
    ema_200_daily = closes.ewm(span=200).mean()
    vol_50d_avg_daily = volumes.rolling(50).mean()
    
    delta = closes.diff()
    gain, loss = (delta.where(delta > 0, 0)).rolling(14).mean(), (-delta.where(delta < 0, 0)).rolling(14).mean()
    rsi_daily = 100 - (100 / (1 + (gain / loss)))
    
    macd_daily = closes.ewm(span=8, adjust=False).mean() - closes.ewm(span=17, adjust=False).mean()
    macd_signal_daily = macd_daily.ewm(span=9, adjust=False).mean()
    
    atr_daily = pd.DataFrame(
        np.maximum((highs - lows).values, np.maximum((highs - closes.shift(1)).abs().values, (lows - closes.shift(1)).abs().values)),
        index=highs.index, columns=highs.columns
    ).ewm(alpha=1/14).mean()
    
    ema_30_weekly = closes_weekly.ewm(span=30).mean()
    obv = (np.sign(delta) * volumes).fillna(0).cumsum()
    obv_ema20 = obv.ewm(span=20).mean()

    valid_setups = []
    sweet_spot_setups = []

    for ticker in closes.columns:
        symbol = ticker.replace(".NS", "")
        if any(sub in symbol for sub in ["BEES", "ETF", "LIQUID", "GSEC", "SGB", "INFRA"]): continue

        try:
            df_c = closes[ticker].dropna()
            df_h = highs[ticker].dropna()
            df_l = lows[ticker].dropna()
            df_v = volumes[ticker].dropna()
            if len(df_c) < 130: continue

            close_p = float(df_c.iloc[-1])
            prev_close = float(df_c.iloc[-2])
            vol_today = float(df_v.iloc[-1])
            vol_50_avg = float(vol_50d_avg_daily.iloc[-1][ticker])
            
            turnover_avg = close_p * vol_50_avg
            if close_p < 50 or turnover_avg < 100000000 or vol_50_avg < 100000: continue
            
            vol_vs = round(vol_today / vol_50_avg, 2) if vol_50_avg > 0 else 1.0
            daily_high, daily_low = float(df_h.iloc[-1]), float(df_l.iloc[-1])
            daily_range = daily_high - daily_low

            if daily_range > 0 and ((daily_high - max(close_p, prev_close)) / daily_range) > 0.55 and vol_vs > 2.0 and close_p < prev_close:
                continue

            d_ema20 = float(ema_20_daily.iloc[-1][ticker])
            d_ema50 = float(ema_50_daily.iloc[-1][ticker])
            d_ema200 = float(ema_200_daily.iloc[-1][ticker]) if not pd.isna(ema_200_daily.iloc[-1][ticker]) else 0.0
            d_ema200_20d_ago = float(ema_200_daily.iloc[-20][ticker]) if len(ema_200_daily) >= 20 and not pd.isna(ema_200_daily.iloc[-20][ticker]) else d_ema200
            
            w_ema30 = float(ema_30_weekly.iloc[-1][ticker]) if ticker in ema_30_weekly.columns and not pd.isna(ema_30_weekly.iloc[-1][ticker]) else d_ema200
            
            atr = float(atr_daily.iloc[-1][ticker])
            rsi_val = float(rsi_daily.iloc[-1][ticker])
            macd_val = float(macd_daily.iloc[-1][ticker])
            macd_sig = float(macd_signal_daily.iloc[-1][ticker])
            prev_macd_val = float(macd_daily.iloc[-2][ticker])
            prev_macd_sig = float(macd_signal_daily.iloc[-2][ticker])

            high_52w = float(df_h.tail(250).max())
            low_52w = float(df_l.tail(250).min())

            is_stage_2 = (
                close_p > d_ema50 and
                d_ema50 > d_ema200 and
                d_ema200 >= d_ema200_20d_ago and      
                close_p >= low_52w * 1.25 and         
                close_p >= high_52w * 0.75 and        
                close_p > w_ema30                     
            )

            stock_ret_20d = float(df_c.iloc[-1] / df_c.iloc[-20] - 1)
            stock_ret_60d = float(df_c.iloc[-1] / df_c.iloc[-60] - 1)
            rs_score_composite = (stock_ret_20d - nifty_return_20d) * 0.5 + (stock_ret_60d - nifty_return_60d) * 0.5

            atr_3d_avg = float((df_h.tail(3) - df_l.tail(3)).mean())
            atr_20d_avg = float((df_h.tail(20) - df_l.tail(20)).mean())
            is_range_contracted = atr_3d_avg <= (atr_20d_avg * 0.68)
            is_volume_dryup = vol_today <= (vol_50_avg * 0.75)
            is_vcp = is_range_contracted and is_volume_dryup and (close_p >= d_ema20)

            curr_obv = float(obv[ticker].iloc[-1])
            curr_obv_ema = float(obv_ema20[ticker].iloc[-1])
            rs_rating_display = f"+{round(rs_score_composite*100, 1)}%" if rs_score_composite > 0 else f"{round(rs_score_composite*100, 1)}%"

            # Helper to compute composite institutional score once when needed
            def compute_score(sec_cache):
                sc = 0
                if is_stage_2: sc += 15
                if d_ema20 > d_ema50: sc += 5
                if check_structure_hh_hl(df_h, df_l): sc += 5

                if rs_score_composite > 0.10: sc += 25
                elif rs_score_composite > 0.04: sc += 18
                elif rs_score_composite > 0: sc += 12

                if is_vcp or is_range_contracted: sc += 12
                if is_volume_dryup or vol_vs <= 1.0: sc += 8

                if curr_obv > curr_obv_ema: sc += 10
                if vol_vs >= 1.5 and close_p > prev_close: sc += 5

                if 55 <= rsi_val <= 70: sc += 8
                elif 48 <= rsi_val <= 75: sc += 4
                if macd_val > macd_sig and macd_val > 0: sc += 7

                if sec_cache[0] is None:
                    try: sec_cache[0] = yf.Ticker(ticker, session=session).info.get('sector', 'Unknown')
                    except: sec_cache[0] = 'Unknown'
                if sec_cache[0] in leading_sectors: sc = min(100, sc + 5)
                return sc

            sector_cache = [None]

            # --- EARLY BREAKOUT SWEET SPOT (DAYS 1-4 POST-SQUEEZE) ---
            if ticker in opens.columns:
                stock_ohlcv = pd.DataFrame({
                    'Open': opens[ticker],
                    'High': highs[ticker],
                    'Low': lows[ticker],
                    'Close': closes[ticker],
                    'Volume': volumes[ticker]
                }).dropna()
                ss_hit = analyze_early_breakout_sweet_spot(stock_ohlcv)
                if ss_hit:
                    ss_score = compute_score(sector_cache)
                    # Add squeeze-breakout quality bonus for early base breakouts not yet +25% off 52w low
                    ss_score = min(100, ss_score + (10 if ss_hit['Stage'] == 'Tight Pause (Sweet Spot)' else 5))
                    ss_t1, ss_t2, ss_t3 = calculate_dynamic_targets(close_p, atr, df_h, df_l)
                    ss_sl = ss_hit['Pivot_SL']
                    ss_qty = int((BASE_CAPITAL_PER_TRADE * HIGH_CONVICTION_MULTIPLIER) / close_p) if ss_score >= 85 else int(BASE_CAPITAL_PER_TRADE / close_p)
                    if ss_hit['Stage'] == 'Tight Pause (Sweet Spot)':
                        ss_ez_low = round(max(ss_hit['BO_Mid'], close_p - 0.15 * atr), 1)
                        ss_ez_high = round(close_p + 0.2 * atr, 1)
                        ss_best = round(close_p, 1)
                    else:
                        ss_ez_low = round(close_p - 0.15 * atr, 1)
                        ss_ez_high = round(close_p + 0.3 * atr, 1)
                        ss_best = round(close_p + 0.05 * atr, 1)
                    ss_tag = f"🎯 {ss_hit['Stage']} (Day +{ss_hit['Days_Since_BO']})"
                    sweet_spot_setups.append({
                        'Stock': f"{symbol} (↑)",
                        'RawStock': symbol,
                        'Horizon': 'SweetSpot',
                        'Tag': ss_tag,
                        'Stage': ss_hit['Stage'],
                        'Days_Since_BO': ss_hit['Days_Since_BO'],
                        'Entry': round(close_p, 2),
                        'EntryZone': f"₹{ss_ez_low} - ₹{ss_ez_high} (🎯 ₹{ss_best})",
                        'Dist_20EMA_%': ss_hit['Dist_20EMA_%'],
                        'Qty': ss_qty,
                        'Risk': round(ss_qty * (close_p - ss_sl), 2),
                        'Risk_%': ss_hit['Risk_%'],
                        'RSI': ss_hit['RSI_Wilder'],
                        'RS_Rating': rs_rating_display,
                        'BO_Vol_x': ss_hit['BO_Vol_x'],
                        'Today_Vol_x': ss_hit['Today_Vol_x'],
                        'Vol vs 50d': vol_vs,
                        'Turnover_Cr': ss_hit['Turnover_Cr'],
                        'EqSL': ss_sl,
                        'EqT1': ss_t1,
                        'EqT2': ss_t2,
                        'EqT3': ss_t3,
                        'Score': ss_score
                    })

            macd_hist = macd_val - macd_sig
            is_macd_bullish_cross = (prev_macd_val <= prev_macd_sig) and (macd_val > macd_sig) and (macd_val > 0) and (macd_hist > 0.05 * atr)

            recent_20d_high = float(df_h.tail(20).max())
            dist_to_pivot = (recent_20d_high - close_p) / close_p
            is_pre_breakout = (0.002 <= dist_to_pivot <= 0.035) and (close_p >= d_ema20) and (vol_vs <= 1.2)

            close_position = ((close_p - daily_low) / daily_range) if daily_range > 0 else 1.0
            is_btst = (
                close_position >= 0.82 and 
                close_p > prev_close and 
                close_p >= (recent_20d_high * 0.985) and 
                vol_vs >= 1.25 and 
                (55 <= rsi_val <= 78)
            )
            
            # --- INSTITUTIONAL VALUE & FIRST BREAKOUT LOGIC ---
            dist_from_52w_low = (close_p - low_52w) / low_52w if low_52w > 0 else 0
            is_deep_value_base = (0.05 <= dist_from_52w_low <= 0.45) # 5% to 45% off absolute 52w bottom
            crosses_200_ema = (prev_close <= d_ema200_20d_ago) and (close_p > d_ema200) 
            
            is_value_first_breakout = is_deep_value_base and crosses_200_ema and (vol_vs >= 2.0) and (close_p > prev_close)

            # --- INSTITUTIONAL FRESH BREAKOUT LOGIC ---
            is_fresh_breakout = (close_p >= recent_20d_high) and (vol_vs >= 2.0) and (close_p > prev_close)

            is_trendline_retest, tl_val, tl_d1, tl_v1 = check_ascending_trendline_support(
                closes_weekly[ticker].dropna(), lows_weekly[ticker].dropna(), highs_weekly[ticker].dropna()
            )
            is_ema_retest = (
                abs(close_p - d_ema20) / d_ema20 <= 0.015 or 
                (daily_low <= d_ema20 and close_p > d_ema20)
            ) and (vol_vs <= 0.95)

            horizon, sl_multiplier, tag = "", 1.0, ""
            
            # --- NEW STRICT TAGGING HIERARCHY ---
            if is_value_first_breakout: horizon, sl_multiplier, tag = "Value", 1.0, "💎 Deep Value First Breakout"
            elif is_fresh_breakout: horizon, sl_multiplier, tag = "Breakout", 1.0, "🚀 Fresh Vol-Backed Breakout"
            elif is_btst: horizon, sl_multiplier, tag = "BTST", 1.0, "🌙 High-Tight BTST"
            elif is_vcp: horizon, sl_multiplier, tag = "Pre-Breakout", 0.8, "🗜️ VCP Contraction Dry-Up"
            elif is_macd_bullish_cross and vol_vs >= 1.3: horizon, sl_multiplier, tag = "MACD", 1.2, "🌊 MACD Vol-Backed Cross"
            elif is_pre_breakout: horizon, sl_multiplier, tag = "Pre-Breakout", 0.9, "💥 Pre-Breakout Coil"
            elif is_trendline_retest: horizon, sl_multiplier, tag = "Swing", 1.2, "📈 Rising Support Retest"
            elif is_ema_retest and is_stage_2: horizon, sl_multiplier, tag = "Swing", 1.0, "🔄 20-EMA Pullback Retest"
            else: continue

            is_rsi_div = check_bullish_divergence(df_c, rsi_daily[ticker].dropna())
            if is_rsi_div: tag += " (+RSI Div)"

            t1, t2, t3 = calculate_dynamic_targets(close_p, atr, df_h, df_l)
            eq_sl = round(close_p - sl_multiplier * atr, 1)
            if (close_p - eq_sl) <= 0: continue

            score = compute_score(sector_cache)
            if score < 65: continue

            cash_qty = int(BASE_CAPITAL_PER_TRADE / close_p)
            if score >= 85: cash_qty = int((BASE_CAPITAL_PER_TRADE * HIGH_CONVICTION_MULTIPLIER) / close_p)

            if "BTST" in tag: ez_low, ez_high, best_entry = round(close_p - 0.2 * atr, 1), round(close_p + 0.1 * atr, 1), round(close_p, 1)
            elif "Pullback" in tag or "Support" in tag: ez_low, ez_high, best_entry = round(d_ema20 - 0.2 * atr, 1), round(close_p, 1), round(d_ema20, 1)
            else: ez_low, ez_high, best_entry = round(close_p - 0.15 * atr, 1), round(close_p + 0.3 * atr, 1), round(close_p + 0.05 * atr, 1)

            entry_zone_str = f"₹{ez_low} - ₹{ez_high} (🎯 ₹{best_entry})"

            valid_setups.append({
                'Stock': f"{symbol} (↑)",
                'RawStock': symbol,
                'Horizon': horizon,
                'Tag': tag,
                'Entry': round(close_p, 2),
                'EntryZone': entry_zone_str,
                'Qty': cash_qty,
                'Risk': round(cash_qty * (close_p - eq_sl), 2),
                'RSI': round(rsi_val, 1),
                'RS_Rating': rs_rating_display,
                'Vol vs 50d': vol_vs,
                'EqSL': eq_sl,
                'EqT1': t1,
                'EqT2': t2,
                'EqT3': t3,
                'Score': score,
                'TL_D1': tl_d1,
                'TL_V1': tl_v1,
                'TL_V2': tl_val
            })
        except: continue

    df_all = pd.DataFrame(valid_setups).drop_duplicates(subset=['Stock']).sort_values(by=['Score', 'Vol vs 50d'], ascending=[False, False]) if valid_setups else pd.DataFrame()
    df_all.to_csv("all_setups.csv", index=False) if not df_all.empty else pd.DataFrame(columns=['Stock', 'RawStock', 'Horizon', 'Tag', 'Entry', 'EntryZone', 'Qty', 'Risk', 'RSI', 'RS_Rating', 'Vol vs 50d', 'EqSL', 'EqT1', 'EqT2', 'EqT3', 'Score']).to_csv("all_setups.csv", index=False)

    # Save Sweet Spot Breakouts CSV (prioritize Tight Pause first, then lowest distance from 20 EMA)
    ss_cols = [
        'Stock', 'RawStock', 'Horizon', 'Tag', 'Stage', 'Days_Since_BO',
        'Entry', 'EntryZone', 'Dist_20EMA_%', 'Qty', 'Risk', 'Risk_%',
        'RSI', 'RS_Rating', 'BO_Vol_x', 'Today_Vol_x', 'Vol vs 50d',
        'Turnover_Cr', 'EqSL', 'EqT1', 'EqT2', 'EqT3', 'Score'
    ]
    if sweet_spot_setups:
        stage_rank = {'Tight Pause (Sweet Spot)': 0, 'Day 1 Ignition': 1, 'Early Continuation': 2}
        df_sweet_spot = pd.DataFrame(sweet_spot_setups).drop_duplicates(subset=['Stock'])
        df_sweet_spot['_stage_rank'] = df_sweet_spot['Stage'].map(stage_rank).fillna(3)
        df_sweet_spot = df_sweet_spot.sort_values(
            by=['_stage_rank', 'Dist_20EMA_%', 'Score'],
            ascending=[True, True, False]
        ).drop(columns=['_stage_rank'])
        df_sweet_spot[ss_cols].to_csv("sweet_spot_breakouts.csv", index=False)
    else:
        df_sweet_spot = pd.DataFrame(columns=ss_cols)
        df_sweet_spot.to_csv("sweet_spot_breakouts.csv", index=False)

    # Export chart data for BOTH main setups and Sweet Spot setups (deduplicated)
    chart_data_list = []
    seen_chart_syms = set()
    for r in (valid_setups + sweet_spot_setups):
        sym = r['RawStock']
        if sym in seen_chart_syms: continue
        seen_chart_syms.add(sym)
        t = f"{sym}.NS"
        try:
            if t in opens.columns:
                temp = pd.DataFrame({'Date': opens.index.strftime('%Y-%m-%d'), 'Ticker': sym, 'Open': opens[t], 'High': highs[t], 'Low': lows[t], 'Close': closes[t], 'Volume': volumes[t]}).dropna().tail(150)
                chart_data_list.append(temp)
        except: pass
            
    if chart_data_list: pd.concat(chart_data_list).to_csv("chart_data.csv", index=False)
    else: pd.DataFrame(columns=['Date', 'Ticker', 'Open', 'High', 'Low', 'Close', 'Volume']).to_csv("chart_data.csv", index=False)

    df_value = df_all[df_all['Horizon'] == 'Value'].head(20) if not df_all.empty else pd.DataFrame()
    df_breakout = df_all[df_all['Horizon'] == 'Breakout'].head(20) if not df_all.empty else pd.DataFrame()
    df_vcp = df_all[df_all['Horizon'] == 'Pre-Breakout'].head(20) if not df_all.empty else pd.DataFrame()
    df_macd = df_all[df_all['Horizon'] == 'MACD'].head(20) if not df_all.empty else pd.DataFrame()
    df_swing = df_all[df_all['Horizon'] == 'Swing'].head(20) if not df_all.empty else pd.DataFrame()
    df_btst = df_all[df_all['Horizon'] == 'BTST'].head(20) if not df_all.empty else pd.DataFrame()

    if not df_sweet_spot.empty:
        new_ss = get_new_alerts(df_sweet_spot.head(20), "SweetSpot")
        if not new_ss.empty: send_telegram_message(format_telegram_text(new_ss, "🎯 Early Breakout Sweet Spot (Days 1-4)", nifty_regime))

    if not df_value.empty:
        new_value = get_new_alerts(df_value, "Value")
        if not new_value.empty: send_telegram_message(format_telegram_text(new_value, "💎 Deep Value First Breakout", nifty_regime))

    if not df_breakout.empty:
        new_breakout = get_new_alerts(df_breakout, "Breakout")
        if not new_breakout.empty: send_telegram_message(format_telegram_text(new_breakout, "🚀 Fresh Vol-Backed Breakouts", nifty_regime))

    if not df_btst.empty:
        new_btst = get_new_alerts(df_btst, "BTST")
        if not new_btst.empty: send_telegram_message(format_telegram_text(new_btst, "🌙 Institutional BTST Alerts", nifty_regime))
        
    if not df_vcp.empty:
        new_vcp = get_new_alerts(df_vcp, "PreBreakout")
        if not new_vcp.empty: send_telegram_message(format_telegram_text(new_vcp, "🗜️ Pre-Breakout / VCP Coils", nifty_regime))
        
    if not df_macd.empty:
        new_macd = get_new_alerts(df_macd, "MACD")
        if not new_macd.empty: send_telegram_message(format_telegram_text(new_macd, "🌊 MACD Vol-Backed Zero-Cross", nifty_regime))

    if not df_swing.empty:
        new_swing = get_new_alerts(df_swing, "Swing")
        if not new_swing.empty: send_telegram_message(format_telegram_text(new_swing, "📈 Structural Swing Trades", nifty_regime))

    if df_all.empty and df_sweet_spot.empty:
        send_telegram_message(f"🛡️ *Quant Scan Complete*\n\nZero stocks passed the Minervini Stage 2 / VCP / Sweet-Spot filters today. Capital protected in 100% Cash.\n🧭 {nifty_regime}")

if __name__ == "__main__":
    run()
