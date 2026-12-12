import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime

st.set_page_config(page_title="Quant Market", page_icon="📊", layout="wide")

st.markdown("""
<style>
html, body, [class*="css"] { direction: rtl; text-align: right; }
[data-testid="stAppViewContainer"] { direction: rtl; }
h1,h2,h3,p,label,div { text-align: right; }
.metric-card {padding:14px;border:1px solid #ddd;border-radius:12px;margin:6px 0;}
</style>
""", unsafe_allow_html=True)

st.title("📊 Quant Market")
st.caption("ماسح كمي أولي — واجهة عربية مناسبة للجوال")
st.info("النتائج تقديرية وتعليمية وليست توصية استثمارية. بيانات الخيارات قد تكون متأخرة أو غير متاحة حسب المصدر.")

with st.form("scan_form"):
    ticker = st.text_input("رمز السهم أو المؤشر", value="SPY").strip().upper()
    period = st.selectbox("الفترة الزمنية", ["1mo", "3mo", "6mo", "1y", "2y"], index=3)
    submitted = st.form_submit_button("حلّل السهم", use_container_width=True)

def safe_float(x):
    try:
        return float(x)
    except Exception:
        return np.nan

def get_option_summary(obj):
    try:
        expiries = obj.options
        if not expiries:
            return None, "لا توجد سلسلة خيارات متاحة من مزود البيانات."
        expiry = expiries[0]
        chain = obj.option_chain(expiry)
        calls = chain.calls.copy()
        puts = chain.puts.copy()
        call_vol = pd.to_numeric(calls.get("volume"), errors="coerce").fillna(0).sum()
        put_vol = pd.to_numeric(puts.get("volume"), errors="coerce").fillna(0).sum()
        call_oi = pd.to_numeric(calls.get("openInterest"), errors="coerce").fillna(0).sum()
        put_oi = pd.to_numeric(puts.get("openInterest"), errors="coerce").fillna(0).sum()
        vol_pcr = put_vol / call_vol if call_vol > 0 else np.nan
        oi_pcr = put_oi / call_oi if call_oi > 0 else np.nan
        return {
            "expiry": expiry, "call_vol": call_vol, "put_vol": put_vol,
            "call_oi": call_oi, "put_oi": put_oi,
            "vol_pcr": vol_pcr, "oi_pcr": oi_pcr
        }, None
    except Exception as e:
        return None, f"تعذر جلب بيانات الخيارات: {e}"

if submitted:
    if not ticker:
        st.error("أدخل رمز السهم أولاً.")
        st.stop()

    with st.spinner("جارٍ تحميل البيانات وتحليلها..."):
        try:
            asset = yf.Ticker(ticker)
            hist = asset.history(period=period, auto_adjust=True)
            if hist.empty or len(hist) < 30:
                st.error("لم تصل بيانات كافية لهذا الرمز. تحقق من الرمز أو اختر فترة أطول.")
                st.stop()

            close = hist["Close"].dropna()
            last = safe_float(close.iloc[-1])
            prev = safe_float(close.iloc[-2])
            change = (last / prev - 1) * 100 if prev else np.nan
            sma20 = close.rolling(20).mean().iloc[-1]
            sma50 = close.rolling(50).mean().iloc[-1]
            ret = close.pct_change().dropna()
            volatility = ret.std() * np.sqrt(252) * 100
            momentum20 = (last / close.iloc[-21] - 1) * 100 if len(close) > 21 else np.nan
            rsi_delta = close.diff()
            gain = rsi_delta.clip(lower=0).rolling(14).mean()
            loss = (-rsi_delta.clip(upper=0)).rolling(14).mean()
            rs = gain / loss.replace(0, np.nan)
            rsi = (100 - (100 / (1 + rs))).iloc[-1]

            score = 0
            score += 1 if last > sma20 else -1
            score += 1 if sma20 > sma50 else -1
            score += 1 if momentum20 > 0 else -1
            score += 1 if rsi >= 55 else (-1 if rsi <= 45 else 0)

            options, option_error = get_option_summary(asset)
            # A directional bias, not a specific contract recommendation.
            if score >= 2:
                bias = "ميل CALL (كول)"
                explanation = "الاتجاه الفني يميل للصعود. لا تدخل إلا بعد تأكيد السعر وإدارة المخاطرة."
                color = "success"
            elif score <= -2:
                bias = "ميل PUT (بوت)"
                explanation = "الاتجاه الفني يميل للهبوط. لا تدخل إلا بعد تأكيد السعر وإدارة المخاطرة."
                color = "error"
            else:
                bias = "انتظار — لا توجد أفضلية واضحة"
                explanation = "الإشارات متضاربة؛ الأفضل انتظار تأكيد الاتجاه."
                color = "warning"

            if options:
                pcr = options["vol_pcr"]
                if np.isfinite(pcr):
                    if pcr >= 1.2:
                        option_read = "حجم تداول البوت أعلى نسبياً من الكول."
                    elif pcr <= 0.8:
                        option_read = "حجم تداول الكول أعلى نسبياً من البوت."
                    else:
                        option_read = "حجم تداول الكول والبوت متقارب نسبياً."
                else:
                    option_read = "لا تتوفر أحجام كافية لحساب نسبة Put/Call."
            else:
                option_read = option_error or "بيانات الخيارات غير متاحة."

        except Exception as e:
            st.error(f"حدث خطأ أثناء التحليل: {e}")
            st.stop()

    st.subheader(f"نتيجة تحليل {ticker}")
    c1, c2, c3 = st.columns(3)
    c1.metric("السعر الأخير", f"{last:,.2f}", f"{change:+.2f}%")
    c2.metric("التقلب السنوي التاريخي", f"{volatility:.1f}%")
    c3.metric("RSI (14)", f"{rsi:.1f}" if np.isfinite(rsi) else "غير متاح")

    st.subheader("قرار الاتجاه")
    if color == "success":
        st.success(f"**{bias}** — {explanation}")
    elif color == "error":
        st.error(f"**{bias}** — {explanation}")
    else:
        st.warning(f"**{bias}** — {explanation}")

    st.subheader("المؤشرات الفنية")
    a, b, c = st.columns(3)
    a.metric("المتوسط 20", f"{sma20:,.2f}")
    b.metric("المتوسط 50", f"{sma50:,.2f}" if np.isfinite(sma50) else "غير متاح")
    c.metric("زخم 20 جلسة", f"{momentum20:+.2f}%")

    st.subheader("قراءة الخيارات — CALL / PUT")
    if options:
        st.caption(f"أقرب تاريخ انتهاء متاح: {options['expiry']}")
        x, y, z, w = st.columns(4)
        x.metric("حجم CALL", f"{options['call_vol']:,.0f}")
        y.metric("حجم PUT", f"{options['put_vol']:,.0f}")
        z.metric("عقود CALL المفتوحة", f"{options['call_oi']:,.0f}")
        w.metric("عقود PUT المفتوحة", f"{options['put_oi']:,.0f}")
        st.write(f"**نسبة حجم PUT/CALL:** {options['vol_pcr']:.2f}" if np.isfinite(options['vol_pcr']) else "**نسبة الحجم:** غير متاحة")
        st.write(f"**نسبة OI PUT/CALL:** {options['oi_pcr']:.2f}" if np.isfinite(options['oi_pcr']) else "**نسبة OI:** غير متاحة")
        st.info(option_read)
    else:
        st.warning(option_read)

    st.subheader("الرسم السعري")
    chart = hist[["Close"]].rename(columns={"Close": "السعر"})
    chart["متوسط 20"] = close.rolling(20).mean()
    chart["متوسط 50"] = close.rolling(50).mean()
    st.line_chart(chart, use_container_width=True)

    st.caption(f"آخر تحديث للبيانات: {datetime.now().strftime('%Y-%m-%d %H:%M')} — توقيت الجهاز")
    st.warning("تنبيه مهم: إشارة CALL/PUT هنا ميل اتجاهي مبني على مؤشرات سعرية ونسب حجم الخيارات المتاحة فقط؛ لا تمثل تدفقات مؤسسات أوامر فعلية، ولا تكشف صفقات الافتتاح/الإغلاق أو صافي Gamma الحقيقي. لا تعتمد عليها وحدها لاتخاذ قرار.")
else:
    st.markdown("أدخل رمزاً مثل **SPY** أو **QQQ** أو **MU** ثم اضغط «حلّل السهم».")
