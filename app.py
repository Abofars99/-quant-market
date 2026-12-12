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
[data-testid="stDataFrame"] { direction: ltr; }
div[data-testid="stMetric"] { direction: rtl; }
</style>
""", unsafe_allow_html=True)

API_BASE = "https://api.squawkflow.com"

st.title("📊 Quant Market")
st.caption("ماسح كمي للأسهم والخيارات — نسخة محسّنة لعرض التدفقات والبحث حسب السهم")
st.info("تنبيه: تدفقات الخيارات من المصدر مجمّعة ومتأخرة 15 دقيقة على الأقل؛ ليست أوامر تنفيذ منفردة لحظية.")

@st.cache_data(ttl=30, show_spinner=False)
def api_get(path, params=None):
    r = requests.get(f"{API_BASE}{path}", params=params, timeout=20)
    r.raise_for_status()
    payload = r.json()
    if isinstance(payload, dict) and payload.get("success") is False:
        err = payload.get("error", {})
        raise ValueError(err.get("message", "فشل طلب المصدر"))
    return payload

def extract_data(payload):
    if isinstance(payload, dict):
        return payload.get("data", payload)
    return payload

def first(row, *keys, default=None):
    for key in keys:
        if key in row:
            value = row[key]
            # تجاهل القيم المركبة؛ هذه الدالة مخصصة لقيمة واحدة في الصف
            if isinstance(value, (list, tuple, dict, np.ndarray, pd.Series)):
                continue
            try:
                if pd.notna(value):
                    return value
            except (TypeError, ValueError):
                continue
    return default

@st.cache_data(ttl=30, show_spinner=False)
def load_flow():
    return api_get("/api/v1/options/flow/unusual", {"limit": 100})

def build_flow_frame(payload):
    data = extract_data(payload)
    rows = []
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        for key in ("cells", "flows", "results", "items", "data"):
            if isinstance(data.get(key), list):
                rows = data[key]
                break
    if not rows:
        return pd.DataFrame(), data

    df = pd.json_normalize(rows)
    # التعرّف على سعر التنفيذ حتى لو أعاده المصدر باسم متداخل مثل contract.strike
    strike_aliases = [c for c in df.columns if str(c).lower().split(".")[-1] in
                      ("strike", "strikeprice", "strike_price", "optionstrike")]
    if "سعر التنفيذ" not in df.columns and strike_aliases:
        df = df.rename(columns={strike_aliases[0]: "سعر التنفيذ"})
    # تطبيع حقول الصفقة الفردية إن أرسلها المصدر بأسماء متداولة
    trade_price_aliases = [c for c in df.columns if str(c).lower().split(".")[-1] in
                           ("tradeprice", "executionprice", "fillprice", "avgfillprice", "optionprice", "premiumpercontract")]
    if "سعر تنفيذ العقد" not in df.columns and trade_price_aliases:
        df = df.rename(columns={trade_price_aliases[0]: "سعر تنفيذ العقد"})
    quantity_aliases = [c for c in df.columns if str(c).lower().split(".")[-1] in
                        ("quantity", "qty", "contracts", "contractcount", "tradedcontracts", "volume")]
    if "الكمية" not in df.columns and quantity_aliases:
        df = df.rename(columns={quantity_aliases[0]: "الكمية"})
    # إزالة عمود الفهرس/المعرف التقني إن وجد، مع الاحتفاظ به داخل التفاصيل فقط
    aliases = {
        "ticker": "الرمز", "symbol": "الرمز",
        "strike": "سعر التنفيذ", "Strike": "سعر التنفيذ", "strikePrice": "سعر التنفيذ",
        "strike_price": "سعر التنفيذ", "optionStrike": "سعر التنفيذ",
        "expiry": "تاريخ الانتهاء", "expiration": "تاريخ الانتهاء",
        "expiryBucket": "مدة الانتهاء", "daysToExpiry": "أيام للانتهاء",
        "type": "نوع العقد", "optionType": "نوع العقد", "right": "نوع العقد",
        "tradedContracts": "الكمية", "contracts": "الكمية", "contractCount": "الكمية",
        "quantity": "الكمية", "qty": "الكمية",
        "totalVolume": "الكمية", "volume": "الكمية",
        "tradePrice": "سعر تنفيذ العقد", "executionPrice": "سعر تنفيذ العقد",
        "fillPrice": "سعر تنفيذ العقد", "avgFillPrice": "سعر تنفيذ العقد",
        "optionPrice": "سعر تنفيذ العقد", "premiumPerContract": "سعر تنفيذ العقد",
        "totalOpenInterest": "العقود المفتوحة", "openInterest": "العقود المفتوحة",
        "volumeOiRatio": "الحجم / العقود المفتوحة", "volOi": "الحجم / العقود المفتوحة",
        "estimatedPremium": "القيمة التقديرية ($)", "premium": "القيمة التقديرية ($)",
        "putCallRatio": "نسبة Put/Call", "sessionDate": "تاريخ الجلسة",
        "asOf": "وقت البيانات", "source": "المصدر"
    }
    # بعض الاستجابات تسبق الصفوف بمعرّف رقمي؛ لا نعرضه كأنه رمز السهم
    df = df.rename(columns={k:v for k,v in aliases.items() if k in df.columns})
    # قد يعيد المصدر أكثر من اسم للحقل نفسه (مثل volume و quantity).
    # بعد توحيد الأسماء نحذف الأعمدة المكررة حتى لا تتحول df[col] إلى DataFrame
    # ويتسبب ذلك بخطأ pandas: arg must be a list, tuple, 1-d array, or Series.
    df = df.loc[:, ~df.columns.duplicated(keep="first")].copy()
    if "الرمز" not in df.columns:
        return pd.DataFrame(), data

    df["الرمز"] = df["الرمز"].astype(str).str.upper().str.strip()
    if "نوع العقد" in df.columns:
        df["نوع العقد"] = df["نوع العقد"].astype(str).str.upper().replace({
            "CALL": "CALL", "PUT": "PUT", "C": "CALL", "P": "PUT"
        })
    for col in ["الكمية", "سعر تنفيذ العقد", "عدد العقود المتداولة", "حجم التداول", "العقود المفتوحة",
                "الحجم / العقود المفتوحة", "القيمة التقديرية ($)", "نسبة Put/Call",
                "أيام للانتهاء"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    # ترتيب العرض من أعلى قيمة تقديرية إلى الأقل
    if "القيمة التقديرية ($)" in df.columns:
        df = df.sort_values("القيمة التقديرية ($)", ascending=False, na_position="last")
    return df, data

def money(v):
    try:
        return f"${float(v):,.0f}"
    except Exception:
        return "—"

st.header("تدفقات الخيارات")
c1, c2, c3 = st.columns([1,1,1])
with c1:
    if st.button("🔄 تحديث التدفقات", use_container_width=True):
        load_flow.clear()
        st.rerun()
with c2:
    st.caption("المصدر: SquawkFlow")
with c3:
    st.caption("التحديث التلقائي: كل 30 ثانية عند إعادة تحميل الصفحة")

try:
    raw_flow = load_flow()
    flow_df, flow_meta = build_flow_frame(raw_flow)

    if flow_df.empty:
        st.warning("لم تصل سجلات تدفق قابلة للعرض من المصدر حالياً. افتح تفاصيل الاستجابة لمعرفة شكل البيانات.")
        with st.expander("استجابة المصدر الخام"):
            st.json(flow_meta)
    else:
        symbols = sorted(flow_df["الرمز"].dropna().unique().tolist())
        f1, f2 = st.columns([1,1])
        with f1:
            selected_symbol = st.selectbox("اختر السهم لعرض تدفقاته فقط", ["الكل"] + symbols, index=0)
        with f2:
            types = ["الكل"]
            if "نوع العقد" in flow_df.columns:
                types += sorted(flow_df["نوع العقد"].dropna().unique().tolist())
            selected_type = st.selectbox("نوع العقد", types, index=0)

        filtered = flow_df.copy()
        if selected_symbol != "الكل":
            filtered = filtered[filtered["الرمز"] == selected_symbol]
        if selected_type != "الكل" and "نوع العقد" in filtered.columns:
            filtered = filtered[filtered["نوع العقد"] == selected_type]

        st.subheader("الصفقات — عرض مختصر")
        st.caption("المعروض لكل سجل: سعر التنفيذ، تاريخ الانتهاء، الكمية، وقيمة العقود. لا تُحسب قيمة شراء فعلية إلا إذا أرسل المصدر سعر تنفيذ الصفقة الفردية.")
        if len(filtered) == 0:
            st.info("لا توجد سجلات مطابقة لهذا الاختيار ضمن البيانات التي أعادها المصدر.")
        else:
            for _, row in filtered.head(100).iterrows():
                symbol = str(row.get("الرمز", "—"))
                option_type = str(row.get("نوع العقد", "—"))
                badge = "🟢 CALL" if option_type == "CALL" else ("🔴 PUT" if option_type == "PUT" else option_type)
                expiry = row.get("تاريخ الانتهاء", "—")
                strike = first(row, "سعر التنفيذ", "strike", "Strike", "strikePrice", "strike_price", default="—")
                if pd.isna(strike):
                    strike = "غير متوفر من المصدر"
                quantity = first(row, "الكمية", "عدد العقود المتداولة", "حجم التداول", "volume", default=None)
                quantity_text = f"{float(quantity):,.0f}" if quantity is not None and pd.notna(quantity) else "غير متوفرة"
                trade_price = first(row, "سعر تنفيذ العقد", "tradePrice", "executionPrice", "fillPrice", "avgFillPrice", default=None)
                # لا نستخدم estimatedPremium أو إجمالي premium المجمّع كقيمة شراء فعلية.
                if trade_price is not None and pd.notna(trade_price) and quantity is not None and pd.notna(quantity):
                    contract_value = money(float(trade_price) * 100 * float(quantity))
                    value_label = "قيمة العقود حسب سعر التنفيذ"
                else:
                    contract_value = "غير متاحة — المصدر لا يرسل سعر الصفقة الفردية"
                    value_label = "قيمة العقود المشتراة"
                with st.container(border=True):
                    st.markdown(f"### {symbol}　{badge}")
                    a, b = st.columns(2)
                    a.markdown(f"**سعر التنفيذ (Strike)**\n\n{strike}")
                    b.markdown(f"**تاريخ انتهاء العقد**\n\n{expiry}")
                    c, d = st.columns(2)
                    c.markdown(f"**الكمية**\n\n{quantity_text}")
                    d.markdown(f"**{value_label}**\n\n{contract_value}")
        if selected_symbol != "الكل":
            st.success(f"تعرض الآن {len(filtered)} سجلاً للسهم {selected_symbol} فقط.")

        with st.expander("تفاصيل استجابة المصدر الخام"):
            st.json(flow_meta)
except Exception as e:
    st.error(f"تعذر تحميل التدفقات: {e}")

st.divider()
st.header("تحليل السهم متعدد الفواصل")
with st.form("scan_form"):
    ticker = st.text_input("رمز السهم", value="AMD").strip().upper()
    timeframe = st.selectbox("الفاصل الزمني", ["15 دقيقة", "ساعة", "4 ساعات", "يومي"], index=3)
    submitted = st.form_submit_button("حلّل السهم", use_container_width=True)

INTERVALS = {"15 دقيقة": ("15m", "60d"), "ساعة": ("1h", "730d"),
             "4 ساعات": ("1h", "730d"), "يومي": ("1d", "2y")}

if submitted:
    try:
        interval, period = INTERVALS[timeframe]
        hist = yf.Ticker(ticker).history(period=period, interval=interval, auto_adjust=True)
        if timeframe == "4 ساعات" and not hist.empty:
            hist = hist.resample("4h").agg({"Open":"first","High":"max","Low":"min","Close":"last","Volume":"sum"}).dropna(subset=["Close"])
        if hist.empty or len(hist) < 20:
            st.error("لا توجد بيانات كافية لهذا الرمز والفاصل.")
        else:
            close = hist["Close"].dropna()
            last, prev = float(close.iloc[-1]), float(close.iloc[-2])
            change = (last / prev - 1) * 100 if prev else np.nan
            sma20, sma50 = close.rolling(20).mean().iloc[-1], close.rolling(50).mean().iloc[-1]
            delta = close.diff()
            avg_gain, avg_loss = delta.clip(lower=0).rolling(14).mean(), (-delta.clip(upper=0)).rolling(14).mean()
            rs = avg_gain / avg_loss.replace(0, np.nan)
            rsi = (100 - 100/(1+rs)).iloc[-1]
            momentum = (last / close.iloc[-min(20, len(close))] - 1) * 100
            score = (1 if last > sma20 else -1) + (1 if sma20 > sma50 else -1) + (1 if momentum > 0 else -1) + (1 if rsi >= 55 else (-1 if rsi <= 45 else 0))
            st.subheader(f"{ticker} — {timeframe}")
            a,b,c,d = st.columns(4)
            a.metric("السعر", f"{last:,.2f}", f"{change:+.2f}%")
            b.metric("RSI 14", f"{rsi:.1f}" if np.isfinite(rsi) else "—")
            c.metric("الزخم", f"{momentum:+.2f}%")
            d.metric("درجة الاتجاه", f"{score:+d}/4")
            if score >= 2:
                st.success("ميل فني صاعد — CALL bias، وليس توصية شراء.")
            elif score <= -2:
                st.error("ميل فني هابط — PUT bias، وليس توصية شراء.")
            else:
                st.warning("انتظار — الإشارات غير متوافقة.")
            chart = hist[["Close"]].rename(columns={"Close":"السعر"})
            chart["متوسط 20"] = close.rolling(20).mean()
            chart["متوسط 50"] = close.rolling(50).mean()
            st.line_chart(chart, use_container_width=True)
    except Exception as e:
        st.error(f"تعذر التحليل: {e}")

st.caption("تنبيه: إذا كانت بيانات المصدر تجميعية وليست تنفيذات فردية، فالكمية ليست بالضرورة كمية صفقة واحدة. لا يمكن إثبات أن العقد مشتَرى أو حساب قيمة شراء فعلية دون سعر تنفيذ الصفقة واتجاهها. بيانات المصدر قد تكون متأخرة.")
