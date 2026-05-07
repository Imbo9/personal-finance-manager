"""Streamlit web dashboard for personal finance analytics."""
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

# Make sure the project root is on the path when run via `streamlit run`
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import (
    get_accounts,
    get_summary_by_category,
    get_transactions,
    init_db,
    update_category,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Personal Finance Manager",
    page_icon="💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

init_db()

# ---------------------------------------------------------------------------
# Sidebar — filters
# ---------------------------------------------------------------------------

with st.sidebar:
    st.title("💰 Finance Manager")
    st.caption("Revolut · GoCardless Open Banking")
    st.divider()

    days = st.slider("Period (days)", min_value=7, max_value=365, value=90, step=7)
    date_from = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    accounts = get_accounts()
    account_options = {"All accounts": None} | {
        f"{a.get('iban') or a['id']} ({a.get('currency','')})": a["id"] for a in accounts
    }
    selected_label = st.selectbox("Account", list(account_options.keys()))
    selected_account = account_options[selected_label]

    st.divider()
    search = st.text_input("Search description", placeholder="e.g. Uber, Netflix…")

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------

@st.cache_data(ttl=60)
def load(date_from, account_id):
    txs = get_transactions(account_id=account_id, date_from=date_from)
    if not txs:
        return pd.DataFrame()
    df = pd.DataFrame(txs)
    df["booking_date"] = pd.to_datetime(df["booking_date"], errors="coerce")
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    return df


df_full = load(date_from, selected_account)

if df_full.empty:
    st.warning(
        "No transactions found for the selected period. "
        "Run `python main.py sync` to fetch data first."
    )
    st.code("python main.py sync", language="bash")
    st.stop()

# Apply search filter
df = df_full.copy()
if search:
    mask = df["description"].str.contains(search, case=False, na=False) | \
           df["creditor_name"].str.contains(search, case=False, na=False)
    df = df[mask]

# ---------------------------------------------------------------------------
# KPI metrics
# ---------------------------------------------------------------------------

income = df[df["amount"] > 0]["amount"].sum()
spending = df[df["amount"] < 0]["amount"].sum()
net = income + spending
currency_symbol = df["currency"].mode()[0] if not df["currency"].empty else ""

col1, col2, col3, col4 = st.columns(4)
col1.metric("Income", f"{currency_symbol} {income:,.2f}")
col2.metric("Spending", f"{currency_symbol} {abs(spending):,.2f}")
col3.metric("Net", f"{currency_symbol} {net:,.2f}", delta=f"{'+' if net >= 0 else ''}{net:,.2f}")
col4.metric("Transactions", len(df))

st.divider()

# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Spending by Category")
    spend_df = (
        df[df["amount"] < 0]
        .groupby("category")["amount"]
        .sum()
        .abs()
        .reset_index()
        .rename(columns={"amount": "Amount", "category": "Category"})
        .sort_values("Amount", ascending=False)
    )
    if not spend_df.empty:
        fig_pie = px.pie(
            spend_df, values="Amount", names="Category",
            hole=0.45, color_discrete_sequence=px.colors.qualitative.Set3,
        )
        fig_pie.update_traces(textposition="inside", textinfo="percent+label")
        fig_pie.update_layout(showlegend=False, margin=dict(t=0, b=0, l=0, r=0))
        st.plotly_chart(fig_pie, use_container_width=True)
    else:
        st.info("No spending data for this period.")

with col_right:
    st.subheader("Monthly Balance")
    df_monthly = df.copy()
    df_monthly["month"] = df_monthly["booking_date"].dt.to_period("M").astype(str)
    monthly = (
        df_monthly.groupby("month")["amount"].sum()
        .reset_index()
        .rename(columns={"amount": "Net", "month": "Month"})
        .sort_values("Month")
    )
    if not monthly.empty:
        monthly["color"] = monthly["Net"].apply(lambda x: "Income" if x >= 0 else "Spending")
        fig_bar = px.bar(
            monthly, x="Month", y="Net",
            color="color",
            color_discrete_map={"Income": "#22c55e", "Spending": "#ef4444"},
            labels={"Net": f"Net ({currency_symbol})", "color": ""},
        )
        fig_bar.update_layout(legend_title_text="", margin=dict(t=0))
        st.plotly_chart(fig_bar, use_container_width=True)
    else:
        st.info("No monthly data available.")

# ---------------------------------------------------------------------------
# Daily spending trend
# ---------------------------------------------------------------------------

st.subheader("Daily Spending Trend")
daily_spend = (
    df[df["amount"] < 0]
    .groupby(df["booking_date"].dt.date)["amount"]
    .sum()
    .abs()
    .reset_index()
    .rename(columns={"booking_date": "Date", "amount": "Spending"})
)
if not daily_spend.empty:
    fig_line = px.area(
        daily_spend, x="Date", y="Spending",
        labels={"Spending": f"Spending ({currency_symbol})"},
        color_discrete_sequence=["#ef4444"],
    )
    fig_line.update_layout(margin=dict(t=0))
    st.plotly_chart(fig_line, use_container_width=True)

st.divider()

# ---------------------------------------------------------------------------
# Category summary table
# ---------------------------------------------------------------------------

st.subheader("Category Breakdown")
cat_data = get_summary_by_category(date_from=date_from)
if cat_data:
    cat_df = pd.DataFrame(cat_data)
    cat_df["total_spent"] = cat_df["total_spent"].abs()
    cat_df.columns = ["Category", "Transactions", "Spent", "Income"]
    st.dataframe(
        cat_df.style.format({"Spent": "{:,.2f}", "Income": "{:,.2f}"}),
        use_container_width=True,
        hide_index=True,
    )

st.divider()

# ---------------------------------------------------------------------------
# Transaction table with inline category editor
# ---------------------------------------------------------------------------

st.subheader("Transactions")

display_cols = ["booking_date", "amount", "currency", "description", "creditor_name", "category"]
display_cols = [c for c in display_cols if c in df.columns]
show_df = df[display_cols].sort_values("booking_date", ascending=False).copy()
show_df["booking_date"] = show_df["booking_date"].dt.strftime("%Y-%m-%d")

st.dataframe(show_df, use_container_width=True, height=420, hide_index=True)

# ---------------------------------------------------------------------------
# Download buttons
# ---------------------------------------------------------------------------

col_dl1, col_dl2, _ = st.columns([1, 1, 3])

with col_dl1:
    csv_bytes = show_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download CSV", csv_bytes, "transactions.csv", "text/csv", use_container_width=True
    )

with col_dl2:
    import json
    json_bytes = show_df.to_json(orient="records", date_format="iso").encode("utf-8")
    st.download_button(
        "Download JSON", json_bytes, "transactions.json", "application/json", use_container_width=True
    )

# ---------------------------------------------------------------------------
# Manual category editor
# ---------------------------------------------------------------------------

with st.expander("Edit transaction category"):
    tx_id = st.text_input("Transaction ID")
    new_cat = st.text_input("New category", placeholder="e.g. Food & Dining")
    if st.button("Save") and tx_id and new_cat:
        update_category(tx_id, new_cat)
        st.success(f"Updated {tx_id} → {new_cat}")
        st.cache_data.clear()
        st.rerun()
