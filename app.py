
import math
import streamlit as st
import yfinance as yf
import pandas as pd
import plotly.express as px
from datetime import datetime, timezone

st.set_page_config(page_title="Quant Market", page_icon="📊", layout="centered")
st.markdown("""
<style>
.block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 900px;}
div[data-testid="stMetric"] {background: #f4f6f8; padding: 12px; border-radius: 12px;}
.stButton button {width: 100%; min-height: 48px; font-weight: 600;}
</style>
""", unsafe_allow_html=True)

st.title("📊 Quant Market")
st.caption("ماسح كمي أولي — واجهة مناسبة للجوال")

symbol = st.text_input("رمز السهم أو المؤشر", "SPY").strip().upper()
period = st.selectbox("الفترة", ["1mo", "3mo", "6mo", "1y"], index=1)

def gamma_bs(s, k, t, sigma, r=0.04):
    if min(s, k, t, sigma) <= 0:
        return 0.0
    d1 = (math.log(s/k) + (r + 0.5*sigma*sigma)*t)/(sigma*math.sqrt(t))
    return math.exp(-0.5*d1*d1)/math.sqrt(2*math.pi)/(s*sigma*math.sqrt(t))

if st.button("حلّل السهم"):
    if not symbol:
        st.warning("أدخل رمز السهم.")
        st.stop()
    try:
        tk = yf.Ticker(symbol)
        hist = tk.history(period=period, interval="1d", auto_adjust=True)
        if hist.empty:
            st.error("لم تصل بيانات لهذا الرمز. جرّب SPY أو QQQ.")
            st.stop()

        closes = hist["Close"].dropna()
        last = float(closes.iloc[-1])
        prev = float(closes.iloc[-2]) if len(closes) > 1 else last
        change = (last/prev-1)*100 if prev else 0
        returns = closes.pct_change().dropna()
        hv = float(returns.std()*math.sqrt(252)*100) if len(returns)>2 else float("nan")
        ma20 = float(closes.tail(20).mean())
        ma50 = float(closes.tail(50).mean()) if len(closes)>=50 else float("nan")

        a,b = st.columns(2)
        a.metric("آخر إغلاق", f"{last:,.2f}", f"{change:+.2f}%")
        b.metric("التقلب السنوي التاريخي", f"{hv:.1f}%" if not math.isnan(hv) else "غير كافٍ")
        c,d = st.columns(2)
        c.metric("متوسط 20 يوم", f"{ma20:,.2f}")
        d.metric("متوسط 50 يوم", f"{ma50:,.2f}" if not math.isnan(ma50) else "غير متاح")

        if last > ma20 and (math.isnan(ma50) or last >= ma50):
            bias = "إيجابي مبدئياً"
        elif last < ma20 and not math.isnan(ma50) and last < ma50:
            bias = "سلبي مبدئياً"
        else:
            bias = "مختلط — يحتاج تأكيد"
        st.subheader("القراءة الأولية")
        st.info(bias)
        chart = px.line(hist.reset_index(), x="Date", y="Close", title=f"{symbol} — السعر")
        st.plotly_chart(chart, use_container_width=True)

        st.subheader("تحليل الخيارات")
        expiries = tk.options
        if not expiries:
            st.warning("لا تتوفر سلسلة خيارات من مصدر البيانات لهذا الرمز.")
        else:
            expiry = st.selectbox("تاريخ الانتهاء", expiries)
            chain = tk.option_chain(expiry)
            calls, puts = chain.calls.copy(), chain.puts.copy()
            calls["النوع"], puts["النوع"] = "Call", "Put"
            opts = pd.concat([calls, puts], ignore_index=True)
            for col in ["openInterest", "impliedVolatility", "strike", "volume"]:
                opts[col] = pd.to_numeric(opts[col], errors="coerce")
            exp = datetime.strptime(expiry, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            t = max((exp-datetime.now(timezone.utc)).total_seconds()/(365.25*86400), 1/365.25)
            opts["Gamma"] = opts.apply(
                lambda x: gamma_bs(last, float(x["strike"]), t, float(x["impliedVolatility"]))
                if pd.notna(x["impliedVolatility"]) and x["impliedVolatility"] > 0 else 0, axis=1)
            opts["OI Gamma Proxy"] = opts["Gamma"]*opts["openInterest"].fillna(0)*100*last*last*0.01
            st.caption("Gamma تقديري مبسط. Open Interest لا يكشف اتجاه مراكز المتعاملين ولا يثبت تدفقات الحيتان.")
            show = opts.sort_values("OI Gamma Proxy", ascending=False).head(15)
            st.dataframe(show[["النوع","strike","volume","openInterest","impliedVolatility","Gamma","OI Gamma Proxy"]],
                         use_container_width=True, hide_index=True)
        st.warning("هذه نسخة أولية: لا تحتوي بعد على تدفقات لحظية موثقة أو Dark Pool أو GEX مؤسسي. لا توجد نسبة ثقة قبل الاختبار التاريخي.")
    except Exception as e:
        st.error(f"تعذر جلب البيانات: {e}")
else:
    st.info("أدخل الرمز واضغط «حلّل السهم». مثال: SPY أو QQQ أو MU.")
