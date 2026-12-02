import streamlit as st
import pandas as pd
import os
import json
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from streamlit_lightweight_charts import renderLightweightCharts

# --- PAGE CONFIGURATION ---
st.set_page_config(page_title="Apex Quant Engine", layout="wide", page_icon="📈")

# --- DATA LOADING FUNCTIONS ---
@st.cache_data(ttl=30)
def load_data(file_path):
    if os.path.exists(file_path):
        try: return pd.read_csv(file_path)
        except: return pd.DataFrame()
    return pd.DataFrame()

# --- PORTFOLIO ACTION FUNCTIONS ---
def add_to_portfolio(raw_stock, df_source):
    if raw_stock is None or df_source.empty: return
    stock_row = df_source[df_source['RawStock'] == raw_stock].iloc[0]
    file_path = "portfolio.csv"
    pf = pd.read_csv(file_path) if os.path.exists(file_path) else pd.DataFrame(columns=['Stock', 'RawStock', 'Entry', 'Qty', 'Current_SL', 'T1', 'T2', 'T3', 'Status', 'Sector'])
    if not pf.empty and (pf['RawStock'] == stock_row['RawStock']).any():
        if 'Active' in pf.loc[pf['RawStock'] == stock_row['RawStock'], 'Status'].values:
            st.toast(f"⚠️ {stock_row['RawStock']} is already in your Active Portfolio!", icon="⚠️")
            return
    new_trade = pd.DataFrame([{'Stock': stock_row['Stock'], 'RawStock': stock_row['RawStock'], 'Entry': stock_row['Entry'], 'Qty': stock_row['Qty'], 'Current_SL': stock_row['EqSL'], 'T1': stock_row['EqT1'], 'T2': stock_row['EqT2'], 'T3': stock_row['EqT3'], 'Status': 'Active', 'Sector': 'Unknown'}])
    pf = pd.concat([pf, new_trade], ignore_index=True)
    pf.to_csv(file_path, index=False)
    st.toast(f"✅ Successfully added {stock_row['RawStock']} to your Portfolio Tracking Engine!", icon="✅")

def remove_from_portfolio(raw_stock):
    file_path = "portfolio.csv"
    if os.path.exists(file_path):
        pf = pd.read_csv(file_path)
        pf = pf[pf['RawStock'] != raw_stock]
        pf.to_csv(file_path, index=False)
        st.toast(f"🗑️ Removed {raw_stock} from Portfolio!", icon="✅")

def display_interactive_table(df, tab_name):
    if df.empty:
        st.info(f"No qualifying setups matched the criteria for {tab_name} today.")
        return
    
    df = df.sort_values(by=['Score', 'Vol vs 50d'], ascending=[False, False]).copy()
    df['Chart'] = "https://in.tradingview.com/chart/?symbol=NSE:" + df['RawStock'].astype(str)
    
    display_cols = ['Stock', 'Tag', 'Entry', 'EqSL', 'EqT1', 'EqT2', 'Score', 'RS_Rating', 'Vol vs 50d', 'RSI', 'Chart', 'RawStock']
    display_df = df[[col for col in display_cols if col in df.columns]]
    column_config = {
        "Chart": st.column_config.LinkColumn("📊 Chart", display_text="📈 View", help="Open directly in TradingView"),
        "Score": st.column_config.NumberColumn("Score /100", help="Institutional Composite Score", format="%d / 100"),
        "RS_Rating": st.column_config.TextColumn("RS vs Nifty", help="Relative Strength Percentile Outperformance"),
        "Entry": st.column_config.NumberColumn("CMP (₹)", format="₹%.2f"),
        "EqSL": st.column_config.NumberColumn("Stop Loss", format="₹%.2f"),
        "Vol vs 50d": st.column_config.NumberColumn("Vol Spike", format="%.1fx"),
        "RawStock": None 
    }
    st.dataframe(display_df, use_container_width=True, hide_index=True, column_config=column_config)
    st.write("")
    col1, col2 = st.columns([3, 1])
    with col1: selected_stock = st.selectbox(f"Select stock to track from {tab_name}:", df['RawStock'].unique(), key=f"sel_{tab_name}")
    with col2:
        st.write(""); st.write("") 
        if st.button(f"➕ Add to Portfolio", key=f"btn_{tab_name}", use_container_width=True): add_to_portfolio(selected_stock, df)

def display_sweet_spot_tab(df_ss):
    st.header("🎯 Early Breakout Sweet Spot (Days 1–4 Post-Squeeze)")
    st.caption(
        "Post-Bollinger squeeze breakouts holding above the breakout midpoint, stacked above 9/20/50/200 EMAs, "
        "within 1.5%–8% of the 20 EMA, fresh Wilder RSI (60–72), and healthy volume dry-up on red pauses."
    )

    if df_ss.empty:
        st.info("No stocks qualified for the Early Breakout Sweet Spot filter in the latest scan.")
        return

    # KPI Strip
    c1, c2, c3, c4 = st.columns(4)
    pause_count = int((df_ss['Stage'] == 'Tight Pause (Sweet Spot)').sum()) if 'Stage' in df_ss.columns else 0
    ign_count = int((df_ss['Stage'] == 'Day 1 Ignition').sum()) if 'Stage' in df_ss.columns else 0
    avg_risk = float(df_ss['Risk_%'].mean()) if 'Risk_%' in df_ss.columns else 0.0

    c1.metric("Total Setups", len(df_ss))
    c2.metric("Tight Pause (Best R:R)", pause_count)
    c3.metric("Day 1 Ignition", ign_count)
    c4.metric("Avg Risk to Pivot SL", f"{avg_risk:.2f}%")

    # Interactive Stage & Risk Filters
    f1, f2 = st.columns([2, 1])
    with f1:
        stage_opts = df_ss['Stage'].unique().tolist() if 'Stage' in df_ss.columns else []
        selected_stages = st.multiselect(
            "Filter by Setup Stage",
            options=stage_opts,
            default=stage_opts,
            key="ss_stage_filter"
        )
    with f2:
        max_risk = st.slider(
            "Max Risk to Pivot SL (%)",
            min_value=2.0, max_value=15.0, value=10.0, step=0.5,
            key="ss_risk_filter"
        )

    filtered_df = df_ss.copy()
    if 'Stage' in filtered_df.columns and selected_stages:
        filtered_df = filtered_df[filtered_df['Stage'].isin(selected_stages)]
    if 'Risk_%' in filtered_df.columns:
        filtered_df = filtered_df[filtered_df['Risk_%'] <= max_risk]

    if filtered_df.empty:
        st.warning("No Sweet Spot setups match your current Stage / Max Risk filters.")
        return

    filtered_df['Chart'] = "https://in.tradingview.com/chart/?symbol=NSE:" + filtered_df['RawStock'].astype(str)

    display_cols = [
        'Stock', 'Chart', 'Stage', 'Days_Since_BO', 'Entry', 'Dist_20EMA_%',
        'RSI', 'BO_Vol_x', 'Today_Vol_x', 'EqSL', 'Risk_%', 'EqT1', 'EqT2',
        'Score', 'RS_Rating', 'Turnover_Cr', 'RawStock'
    ]
    display_df = filtered_df[[col for col in display_cols if col in filtered_df.columns]]

    column_config = {
        "Chart": st.column_config.LinkColumn("📊 Chart", display_text="📈 View", help="Open directly in TradingView"),
        "Stage": st.column_config.TextColumn("Stage", width="medium"),
        "Days_Since_BO": st.column_config.NumberColumn("Post-BO", format="Day +%d"),
        "Entry": st.column_config.NumberColumn("CMP (₹)", format="₹%.2f"),
        "Dist_20EMA_%": st.column_config.NumberColumn("vs 20 EMA", format="+%.2f%%"),
        "RSI": st.column_config.ProgressColumn("RSI (14)", min_value=40, max_value=80, format="%.1f"),
        "BO_Vol_x": st.column_config.NumberColumn("BO Vol", format="%.1fx"),
        "Today_Vol_x": st.column_config.NumberColumn("Today Vol", format="%.1fx"),
        "EqSL": st.column_config.NumberColumn("Pivot SL", format="₹%.2f"),
        "Risk_%": st.column_config.NumberColumn("Risk", format="%.2f%%"),
        "EqT1": st.column_config.NumberColumn("T1", format="₹%.1f"),
        "EqT2": st.column_config.NumberColumn("T2", format="₹%.1f"),
        "Score": st.column_config.NumberColumn("Score /100", format="%d / 100"),
        "RS_Rating": st.column_config.TextColumn("RS vs Nifty"),
        "Turnover_Cr": st.column_config.NumberColumn("Turnover", format="₹%.1f Cr"),
        "RawStock": None
    }

    st.dataframe(display_df, use_container_width=True, hide_index=True, column_config=column_config)
    st.write("")
    col1, col2 = st.columns([3, 1])
    with col1:
        selected_stock = st.selectbox("Select stock to track from Sweet Spot:", filtered_df['RawStock'].unique(), key="sel_SweetSpot")
    with col2:
        st.write(""); st.write("")
        if st.button("➕ Add to Portfolio", key="btn_SweetSpot", use_container_width=True):
            add_to_portfolio(selected_stock, filtered_df)

# --- MAIN UI DASHBOARD LAYOUT ---
st.title("📈 Apex Quant Engine")
st.markdown("Automated Stage 2 Trend, Post-Squeeze Sweet Spot & Volatility Contraction Scanner")

tabs = st.tabs([
    "💎 Deep Value",
    "🚀 Breakouts",
    "🎯 Sweet Spot",
    "💥 VCP Coil", 
    "🌊 MACD Cross", 
    "📈 Swing", 
    "🌙 BTST", 
    "💼 Portfolio", 
    "🏆 Analytics",
    "📊 Charting"
])

df_all = load_data("all_setups.csv")
df_sweet_spot = load_data("sweet_spot_breakouts.csv")

# --- TAB 3: EARLY BREAKOUT SWEET SPOT (INDEPENDENT CSV) ---
with tabs[2]:
    display_sweet_spot_tab(df_sweet_spot)

# --- POPULATE MAIN TABLES USING ROBUST TAG MATCHING ---
if not df_all.empty:
    df_value = df_all[df_all['Horizon'] == 'Value']
    df_breakout = df_all[df_all['Horizon'] == 'Breakout']
    df_macd = df_all[df_all['Tag'].str.contains('MACD', case=False, na=False)]
    df_pre = df_all[df_all['Tag'].str.contains('VCP|Pre-Breakout|Coil', case=False, na=False) | (df_all['Horizon'] == 'Pre-Breakout')]
    df_btst = df_all[df_all['Tag'].str.contains('BTST', case=False, na=False) | (df_all['Horizon'] == 'BTST')]
    df_swing = df_all[(df_all['Horizon'] == 'Swing') & (~df_all['Tag'].str.contains('MACD', case=False, na=False))]

    with tabs[0]: st.header("💎 Deep Value First Breakouts"); display_interactive_table(df_value, "Deep Value")
    with tabs[1]: st.header("🚀 Fresh Vol-Backed Breakouts"); display_interactive_table(df_breakout, "Fresh Breakouts")
    with tabs[3]: st.header("💥 Pre-Breakout & VCP Contraction"); display_interactive_table(df_pre, "Pre-Breakout")
    with tabs[4]: st.header("🌊 MACD Bullish Zero-Cross"); display_interactive_table(df_macd, "MACD Zero-Cross")
    with tabs[5]: st.header("📈 Stage 2 Swing Retests"); display_interactive_table(df_swing, "Swing Trades")
    with tabs[6]: st.header("🌙 High-Tight Institutional BTST"); display_interactive_table(df_btst, "BTST")
else:
    for i in [0, 1, 3, 4, 5, 6]:
        with tabs[i]: st.info("Zero stocks passed the institutional quality filters today. Capital protected.")

df_portfolio = load_data("portfolio.csv")

# --- TAB 8: ACTIVE PORTFOLIO ---
with tabs[7]:
    st.header("Active Trailing Portfolio")
    if not df_portfolio.empty:
        active_pf = df_portfolio[df_portfolio['Status'] == 'Active']
        st.subheader(f"🟢 Active Trades ({len(active_pf)})")
        if not active_pf.empty:
            for index, row in active_pf.iterrows():
                with st.container(border=True):
                    col1, col2 = st.columns([4, 1])
                    with col1:
                        st.markdown(f"**{row['Stock']}** (Sector: {row.get('Sector', 'Unknown')}) | **Current SL: ₹{row['Current_SL']}**")
                        st.markdown(f"Entry: ₹{row['Entry']} | T1:₹{row['T1']} // T2:₹{row['T2']} // T3:₹{row['T3']}")
                    with col2:
                        if st.button("❌ Remove", key=f"remove_{row['RawStock']}_{index}"):
                            remove_from_portfolio(row['RawStock'])
                            st.rerun() 
        else: st.info("No active trades currently.")
    else: st.info("Your portfolio is currently empty.")

# --- TAB 9: TRADE OUTCOME TRACKER ---
with tabs[8]:
    st.header("🏆 Trade Analytics & System Edge")
    if not df_portfolio.empty and 'Status' in df_portfolio.columns:
        closed_pf = df_portfolio[df_portfolio['Status'] == 'Closed'].copy()
        
        if not closed_pf.empty:
            total_trades = len(closed_pf)
            wins = len(closed_pf[closed_pf['Outcome'] == 'Win'])
            losses = len(closed_pf[closed_pf['Outcome'] == 'Loss'])
            win_rate = (wins / total_trades) * 100 if total_trades > 0 else 0
            
            closed_pf['Pct_Return'] = ((closed_pf['Exit_Price'] - closed_pf['Entry']) / closed_pf['Entry']) * 100
            avg_win = closed_pf[closed_pf['Outcome'] == 'Win']['Pct_Return'].mean() if wins > 0 else 0
            avg_loss = closed_pf[closed_pf['Outcome'] == 'Loss']['Pct_Return'].mean() if losses > 0 else 0
            
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Total Closed Trades", total_trades)
            col2.metric("System Win Rate", f"{win_rate:.1f}%")
            col3.metric("Avg Winner", f"+{avg_win:.2f}%" if pd.notna(avg_win) else "0%")
            col4.metric("Avg Loser", f"{avg_loss:.2f}%" if pd.notna(avg_loss) else "0%")
            
            st.markdown("### Closed Trade Ledger")
            display_cols = ['Stock', 'Sector', 'Entry', 'Exit_Price', 'Outcome', 'Pct_Return']
            st.dataframe(
                closed_pf[display_cols].sort_index(ascending=False), 
                use_container_width=True, 
                hide_index=True,
                column_config={
                    "Entry": st.column_config.NumberColumn("Entry Price", format="₹%.2f"),
                    "Exit_Price": st.column_config.NumberColumn("Exit Price", format="₹%.2f"),
                    "Pct_Return": st.column_config.NumberColumn("Net ROI", format="%.2f%%")
                }
            )
        else:
            st.info("No closed trades yet. Your outcome metrics will appear here once active trades hit their trailing stops.")
    else:
        st.info("Portfolio tracking initialized. Awaiting first trade closure.")

# --- TAB 10: NATIVE QUANTITATIVE CHARTING ENGINE ---
with tabs[9]:
    st.header("📊 Interactive Native Charting")
    df_charts = load_data("chart_data.csv")
    
    if df_charts.empty or (df_all.empty and df_sweet_spot.empty):
        st.info("Chart data is currently building. Please wait for the next automated market scan.")
    else:
        chart_tickers = df_charts['Ticker'].unique().tolist()
        col1, col2 = st.columns([1, 2])
        with col1: selected_ticker = st.selectbox("Select Active Setup to Analyze:", chart_tickers)
        with col2: engine_choice = st.radio("Select Rendering Engine:", ["Lightweight Charts (Execution)", "Plotly (Deep Dive)"], horizontal=True)
        
        stock_df = df_charts[df_charts['Ticker'] == selected_ticker].copy()
        stock_df['Date'] = pd.to_datetime(stock_df['Date'])
        
        stock_df['EMA9'] = stock_df['Close'].ewm(span=9, adjust=False).mean()
        stock_df['EMA20'] = stock_df['Close'].ewm(span=20, adjust=False).mean()
        stock_df['EMA50'] = stock_df['Close'].ewm(span=50, adjust=False).mean()
        stock_df['EMA200'] = stock_df['Close'].ewm(span=200, adjust=False).mean()
        
        # Bollinger Bands (20, 2) for visually verifying Sweet Spot squeezes
        bb_mid = stock_df['Close'].rolling(20).mean()
        bb_std = stock_df['Close'].rolling(20).std()
        stock_df['BB_Upper'] = bb_mid + (2 * bb_std)
        stock_df['BB_Lower'] = bb_mid - (2 * bb_std)
        
        if engine_choice == "Lightweight Charts (Execution)":
            st.markdown(f"### {selected_ticker} (Execution View)")
            lw_candles = json.loads(stock_df[['Date', 'Open', 'High', 'Low', 'Close']].rename(columns={'Date':'time'}).to_json(orient='records'))
            lw_vol = json.loads(stock_df[['Date', 'Volume']].rename(columns={'Date':'time', 'Volume':'value'}).to_json(orient='records'))
            lw_ema9 = json.loads(stock_df[['Date', 'EMA9']].rename(columns={'Date':'time', 'EMA9':'value'}).to_json(orient='records'))
            lw_ema20 = json.loads(stock_df[['Date', 'EMA20']].rename(columns={'Date':'time', 'EMA20':'value'}).to_json(orient='records'))
            lw_ema50 = json.loads(stock_df[['Date', 'EMA50']].rename(columns={'Date':'time', 'EMA50':'value'}).to_json(orient='records'))
            lw_ema200 = json.loads(stock_df[['Date', 'EMA200']].rename(columns={'Date':'time', 'EMA200':'value'}).to_json(orient='records'))
            
            for i, v in enumerate(lw_vol): v['color'] = 'rgba(38, 166, 154, 0.5)' if stock_df['Close'].iloc[i] >= stock_df['Open'].iloc[i] else 'rgba(239, 83, 80, 0.5)'
            
            chartOptions = {
                "height": 500,
                "layout": {"background": {"type": "solid", "color": "#131722"}, "textColor": "#d1d4dc"},
                "grid": {"vertLines": {"color": "#1f2933"}, "horzLines": {"color": "#1f2933"}},
                "crosshair": {"mode": 0},
                "timeScale": {"timeVisible": False, "borderColor": "#2b2b43"},
            }
            
            series = [
                {"type": "Candlestick", "data": lw_candles, "options": {"upColor": "#26a69a", "downColor": "#ef5350", "borderVisible": False, "wickUpColor": "#26a69a", "wickDownColor": "#ef5350"}},
                {"type": "Line", "data": lw_ema9, "options": {"color": "#00E676", "lineWidth": 1, "title": "9 EMA"}},
                {"type": "Line", "data": lw_ema20, "options": {"color": "#00E5FF", "lineWidth": 2, "title": "20 EMA"}}, 
                {"type": "Line", "data": lw_ema50, "options": {"color": "#FFD700", "lineWidth": 2, "title": "50 EMA"}}, 
                {"type": "Line", "data": lw_ema200, "options": {"color": "#FF00FF", "lineWidth": 2, "title": "200 EMA"}}, 
                {"type": "Histogram", "data": lw_vol, "options": {"priceFormat": {"type": "volume"}, "priceScaleId": "", "scaleMargins": {"top": 0.85, "bottom": 0}}}
            ]
            renderLightweightCharts([{"chartOptions": chartOptions, "series": series}], 'chart')
            
        elif engine_choice == "Plotly (Deep Dive)":
            st.markdown(f"### {selected_ticker} (Statistical View)")
            
            delta = stock_df['Close'].diff()
            gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
            loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
            stock_df['RSI'] = 100 - (100 / (1 + gain / loss.replace(0, 1e-9)))
            stock_df['RSI_MA'] = stock_df['RSI'].rolling(14).mean()
            
            stock_df['EMA12'] = stock_df['Close'].ewm(span=12, adjust=False).mean()
            stock_df['EMA26'] = stock_df['Close'].ewm(span=26, adjust=False).mean()
            stock_df['MACD'] = stock_df['EMA12'] - stock_df['EMA26']
            stock_df['Signal'] = stock_df['MACD'].ewm(span=9, adjust=False).mean()
            stock_df['MACD_Hist'] = stock_df['MACD'] - stock_df['Signal']
            
            fig = make_subplots(
                rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.04, 
                row_heights=[0.6, 0.2, 0.2], 
                specs=[[{"secondary_y": True}], [{}], [{}]]
            )
            
            vol_colors = ['rgba(38, 166, 154, 0.4)' if c >= o else 'rgba(239, 83, 80, 0.4)' for c, o in zip(stock_df['Close'], stock_df['Open'])]
            fig.add_trace(go.Bar(x=stock_df['Date'], y=stock_df['Volume'], marker_color=vol_colors, name='Volume', showlegend=False), row=1, col=1, secondary_y=True)
            
            fig.add_trace(go.Candlestick(x=stock_df['Date'], open=stock_df['Open'], high=stock_df['High'], low=stock_df['Low'], close=stock_df['Close'], name='Price'), row=1, col=1, secondary_y=False)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['BB_Upper'], line=dict(color='rgba(41, 182, 246, 0.5)', width=1, dash='dot'), name='BB Upper'), row=1, col=1, secondary_y=False)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['BB_Lower'], line=dict(color='rgba(41, 182, 246, 0.5)', width=1, dash='dot'), name='BB Lower', fill='tonexty', fillcolor='rgba(41, 182, 246, 0.05)'), row=1, col=1, secondary_y=False)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['EMA9'], line=dict(color='#00E676', width=1.2), name='9 EMA'), row=1, col=1, secondary_y=False)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['EMA20'], line=dict(color='#00E5FF', width=1.5), name='20 EMA'), row=1, col=1, secondary_y=False)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['EMA50'], line=dict(color='#FFD700', width=1.5), name='50 EMA'), row=1, col=1, secondary_y=False)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['EMA200'], line=dict(color='#FF00FF', width=1.5), name='200 EMA'), row=1, col=1, secondary_y=False)
            
            fig.update_yaxes(range=[0, stock_df['Volume'].max() * 4], showticklabels=False, showgrid=False, secondary_y=True, row=1, col=1)

            setup_info = df_all[df_all['RawStock'] == selected_ticker] if not df_all.empty else pd.DataFrame()
            if setup_info.empty and not df_sweet_spot.empty:
                setup_info = df_sweet_spot[df_sweet_spot['RawStock'] == selected_ticker]

            if not setup_info.empty:
                sl_p = float(setup_info.iloc[0]['EqSL'])
                t1_p = float(setup_info.iloc[0]['EqT1'])
                tag_name = str(setup_info.iloc[0].get('Tag', ''))
                tl_d1 = setup_info.iloc[0].get('TL_D1')
                tl_v1 = setup_info.iloc[0].get('TL_V1')
                tl_v2 = setup_info.iloc[0].get('TL_V2')
                
                if pd.notna(tl_d1) and pd.notna(tl_v1) and pd.notna(tl_v2) and "Support" in tag_name:
                    last_date = stock_df['Date'].iloc[-1]
                    fig.add_trace(go.Scatter(x=[tl_d1, last_date], y=[float(tl_v1), float(tl_v2)], mode='lines', line=dict(color='#ffeb3b', width=2.5, dash='dashdot'), name='Trendline Support'), row=1, col=1, secondary_y=False)
                
                fig.add_hline(y=sl_p, line_dash="dash", row=1, col=1, secondary_y=False, line_color="rgba(255, 82, 82, 0.8)", annotation_text=f"SL: ₹{sl_p}", annotation_position="bottom right")
                fig.add_hline(y=t1_p, line_dash="dash", row=1, col=1, secondary_y=False, line_color="rgba(38, 166, 154, 0.8)", annotation_text=f"T1: ₹{t1_p}", annotation_position="top right")

            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['RSI'], line=dict(color='#b388ff', width=1.5), name='RSI 14'), row=2, col=1)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['RSI_MA'], line=dict(color='#00d1ff', width=1.2), name='RSI MA 14'), row=2, col=1)
            fig.add_hline(y=70, line_dash="dot", row=2, col=1, line_color="rgba(255, 82, 82, 0.5)")
            fig.add_hline(y=50, line_dash="dot", row=2, col=1, line_color="rgba(255, 255, 255, 0.25)")
            fig.add_hline(y=30, line_dash="dot", row=2, col=1, line_color="rgba(38, 166, 154, 0.5)")
            
            macd_colors = ['#26a69a' if val >= 0 else '#ef5350' for val in stock_df['MACD_Hist']]
            fig.add_trace(go.Bar(x=stock_df['Date'], y=stock_df['MACD_Hist'], marker_color=macd_colors, name='MACD Histogram', showlegend=False), row=3, col=1)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['MACD'], line=dict(color='#2962FF', width=1.5), name='MACD Line'), row=3, col=1)
            fig.add_trace(go.Scatter(x=stock_df['Date'], y=stock_df['Signal'], line=dict(color='#FF6D00', width=1.5), name='Signal Line'), row=3, col=1)

            fig.update_layout(xaxis_rangeslider_visible=False, template="plotly_dark", height=850, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, use_container_width=True)
