import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import requests
from datetime import datetime, timezone

st.set_page_config(page_title="Quant Market", page_icon="📊", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] { direction: rtl; text-align: right; }
[data-testid="stAppViewContainer"] { direction: rtl; }
h1,h2,h3,p,label,div { text-align: right; }
</style>
""", unsafe_allow_html=True)

API_BASE = "https://api.squawkflow.com"

st.title("📊 Quant Market")
st.caption("ماسح كمي للأسهم والخيارات — واجهة عربية")
st.info("مصادر البيانات تختلف في التأخير. التدفقات المجمعة من SquawkFlow متأخرة 15 دقيقة على الأقل، وليست صفقات لحظية منفردة.")

@st.cache_data(ttl=25, show_spinner=False)
def api_get(path, params=None):
    r = requests.get(f"{API_BASE}{path}", params=params, timeout=15)
    r.raise_for_status()
    payload = r.json()
    if not payload.get("success", True):
        raise ValueError(payload.get("error", {}).get("message", "API returned unsuccessful response"))
    return payload

def get_path(obj, path, default=None):
    cur = obj
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return default
    return default if cur is None else cur

def show_json_metrics(data, preferred):
    cols = st.columns(4)
    shown = 0
    for label, keys in preferred:
        value = None
        for key in keys:
            value = get_path(data, key)
            if value is not None:
                break
        if isinstance(value, (str, int, float)):
            cols[shown % 4].metric(label, f"{value:,.2f}" if isinstance(value, (int,float)) else str(value))
            shown += 1
    if shown == 0:
        st.json(data)

def fetch_gex():
    return api_get("/api/v1/gex/spx")

def fetch_flow():
    return api_get("/api/v1/options/flow/unusual", {"limit": 100})

st.header("مركز تدفقات الخيارات وGamma — SquawkFlow")
left, right = st.columns(2)
with left:
    st.subheader("SPX Dealer Gamma")
    try:
        gex = fetch_gex()
        gex_data = gex.get("data", {})
        show_json_metrics(gex_data, [
            ("SPX", ["spot", "spx", "underlyingPrice", "indexPrice"]),
            ("Zero Gamma", ["zeroGamma", "zero_gamma", "gammaFlip", "gamma_flip"]),
            ("Call Wall", ["callWall", "call_wall"]),
            ("Put Wall", ["putWall", "put_wall"]),
            ("Net GEX", ["netGex", "net_gex", "dealerGamma"]),
        ])
        meta = gex.get("meta", {})
        st.caption(f"وقت المصدر: {meta.get('cached_at', gex_data.get('asOf', 'غير محدد'))} | التحديث التالي: {meta.get('next_update', 'غير محدد')}")
        with st.expander("تفاصيل بيانات Gamma الخام"):
            st.json(gex_data)
    except Exception as e:
        st.warning(f"تعذر جلب SPX Gamma حالياً: {e}")

with right:
    st.subheader("تدفقات الخيارات المجمعة")
    try:
        flow = fetch_flow()
        flow_data = flow.get("data", {})
        cells = flow_data.get("cells", []) if isinstance(flow_data, dict) else []
        st.metric("عدد مجموعات النشاط", flow_data.get("cellCount", len(cells)) if isinstance(flow_data, dict) else len(cells))
        st.caption(f"تاريخ الجلسة: {flow_data.get('sessionDate', 'غير محدد')} | أقدم وقت بيانات: {flow_data.get('oldestAsOf', 'غير محدد')}")
        if cells:
            df = pd.json_normalize(cells)
            rename = {
                "ticker":"الرمز", "symbol":"الرمز", "expiry":"الانتهاء",
                "optionType":"النوع", "right":"النوع", "totalVolume":"إجمالي الحجم",
                "totalOpenInterest":"العقود المفتوحة", "volumeOiRatio":"حجم/OI",
                "estimatedPremium":"القيمة التقديرية", "tradedContracts":"العقود المتداولة",
                "asOf":"وقت البيانات", "sessionDate":"تاريخ الجلسة"
            }
            df = df.rename(columns={k:v for k,v in rename.items() if k in df.columns})
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.info("لم ترجع واجهة المصدر مجموعات تدفق حالياً.")
        st.caption("هذه بيانات مجمعة حسب الرمز والانتهاء ونوع العقد؛ لا تعرض كل تنفيذ منفرد أو Strike لكل صفقة.")
        with st.expander("تفاصيل استجابة التدفقات"):
            st.json(flow_data)
    except Exception as e:
        st.warning(f"تعذر جلب تدفقات الخيارات حالياً: {e}")

st.divider()
st.header("التحليل الفني متعدد الفواصل")
with st.form("scan_form"):
    ticker = st.text_input("رمز السهم أو المؤشر", value="SPY").strip().upper()
    timeframe = st.selectbox("الفاصل الزمني", ["15 دقيقة", "ساعة", "4 ساعات", "يومي"], index=3)
    submitted = st.form_submit_button("حلّل السهم", use_container_width=True)

INTERVALS = {
    "15 دقيقة": ("15m", "60d"),
    "ساعة": ("1h", "730d"),
    "4 ساعات": ("1h", "730d"),
    "يومي": ("1d", "2y"),
}

if submitted:
    if not ticker:
        st.error("أدخل رمز السهم أولاً.")
        st.stop()
    interval, period = INTERVALS[timeframe]
    try:
        with st.spinner("جارٍ تحميل البيانات وتحليلها..."):
            hist = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
            if timeframe == "4 ساعات" and not hist.empty:
                hist = hist.resample("4h").agg({"Open":"first","High":"max","Low":"min","Close":"last","Volume":"sum"}).dropna(subset=["Close"])
            if hist.empty or len(hist) < 20:
                st.error("لم تصل بيانات كافية لهذا الرمز والفاصل.")
                st.stop()
            close = hist["Close"].dropna()
            last, prev = float(close.iloc[-1]), float(close.iloc[-2])
            change = (last / prev - 1) * 100 if prev else np.nan
            sma20 = close.rolling(20).mean().iloc[-1]
            sma50 = close.rolling(50).mean().iloc[-1]
            delta = close.diff()
            gain = delta.clip(lower=0).rolling(14).mean()
            loss = (-delta.clip(upper=0)).rolling(14).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi = (100 - 100/(1+rs)).iloc[-1]
            momentum = (last / close.iloc[-min(20, len(close))] - 1) * 100
            score = (1 if last > sma20 else -1) + (1 if sma20 > sma50 else -1) + (1 if momentum > 0 else -1) + (1 if rsi >= 55 else (-1 if rsi <= 45 else 0))
        st.subheader(f"نتيجة {ticker} — {timeframe}")
        a,b,c,d = st.columns(4)
        a.metric("السعر", f"{last:,.2f}", f"{change:+.2f}%")
        b.metric("RSI 14", f"{rsi:.1f}" if np.isfinite(rsi) else "غير متاح")
        c.metric("زخم", f"{momentum:+.2f}%")
        d.metric("درجة الاتجاه", f"{score:+d}/4")
        if score >= 2:
            st.success("ميل فني صاعد — CALL bias، وليس توصية بشراء عقد.")
        elif score <= -2:
            st.error("ميل فني هابط — PUT bias، وليس توصية بشراء عقد.")
        else:
            st.warning("انتظار — الإشارات غير متوافقة.")
        chart = hist[["Close"]].rename(columns={"Close":"السعر"})
        chart["متوسط 20"] = close.rolling(20).mean()
        chart["متوسط 50"] = close.rolling(50).mean()
        st.line_chart(chart, use_container_width=True)
        st.caption(f"آخر شمعة: {hist.index[-1]}")
    except Exception as e:
        st.error(f"تعذر التحليل: {e}")

st.caption(f"وقت عرض الصفحة: {datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')}")
st.warning("مهم: SquawkFlow يذكر أن تدفقات الخيارات منشورة بعد الالتقاط بـ15 دقيقة على الأقل، وهي مجموعات مجمعة وليست صفقات فردية. بيانات Gamma مشتقة من بيانات خيارات متأخرة. لا تُعامل كبيانات لحظية أو كتأكيد لهوية المؤسسات.")
