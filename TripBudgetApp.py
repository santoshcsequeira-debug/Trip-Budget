import io
import json
import os
from datetime import datetime
import pandas as pd
import streamlit as st

# -----------------------------------------------------------------------------
# Page Config & Mobile-First Styling
# -----------------------------------------------------------------------------
st.set_page_config(
    page_title="Trip Budget Tracker",
    page_icon="💳",
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 4rem;
        max-width: 680px;
    }
    .hero-card {
        background: linear-gradient(145deg, #161822 0%, #1c1f2e 100%);
        border: 1px solid #2b2f45;
        border-radius: 16px;
        padding: 20px;
        margin-bottom: 16px;
        color: #f4f4f6;
    }
    .cat-card {
        background: #161822;
        border: 1px solid #272a3a;
        border-radius: 14px;
        padding: 14px;
        margin-bottom: 10px;
        color: #f4f4f6;
    }
    .cat-title {
        font-size: 0.92rem;
        font-weight: 700;
        margin-bottom: 4px;
    }
    .cat-rem {
        font-size: 1.35rem;
        font-weight: 800;
        font-variant-numeric: tabular-nums;
    }
    .cat-sub {
        font-size: 0.76rem;
        color: #9ca3af;
        margin-top: 2px;
    }
    .prog-bg {
        width: 100%;
        height: 7px;
        background: #252838;
        border-radius: 999px;
        overflow: hidden;
        margin-top: 8px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# -----------------------------------------------------------------------------
# Constants & Optional Local JSON Persistence
# -----------------------------------------------------------------------------
STATE_FILE = "trip_budget_state.json"

CATEGORIES = {
    "transportation": {"label": "Transportation", "icon": "🚕", "color": "#38bdf8"},
    "food": {"label": "Food", "icon": "🍽️", "color": "#fb923c"},
    "entertainment": {"label": "Entertainment", "icon": "🎟️", "color": "#c084fc"},
    "misc": {"label": "Misc", "icon": "🛍️", "color": "#2dd4bf"},
}


def default_state() -> dict:
    return {
        "configured": False,
        "trip_name": "Vegas Getaway",
        "trip_days": 2,
        "budgets": {
            "transportation": 150.0,
            "food": 300.0,
            "entertainment": 250.0,
            "misc": 100.0,
        },
        "expenses": [],
    }


def load_persisted_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                base = default_state()
                base.update(data)
                return base
        except (OSError, json.JSONDecodeError):
            pass
    return default_state()


def save_state() -> None:
    payload = {
        "configured": st.session_state.configured,
        "trip_name": st.session_state.trip_name,
        "trip_days": st.session_state.trip_days,
        "budgets": st.session_state.budgets,
        "expenses": st.session_state.expenses,
    }
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
    except OSError:
        pass


if "initialized" not in st.session_state:
    saved = load_persisted_state()
    for k, v in saved.items():
        st.session_state[k] = v
    st.session_state.editing_id = None
    st.session_state.show_setup = not saved["configured"]
    st.session_state.initialized = True


# -----------------------------------------------------------------------------
# Helper Calculations & Spreadsheet Export Builders
# -----------------------------------------------------------------------------
def fmt_money(val: float) -> str:
    sign = "-" if val < 0 else ""
    return f"{sign}${abs(val):,.2f}"


def compute_summary() -> tuple[pd.DataFrame, float, float, float]:
    rows = []
    for key, meta in CATEGORIES.items():
        budget = float(st.session_state.budgets.get(key, 0.0))
        spent = sum(
            float(e["amount"])
            for e in st.session_state.expenses
            if e["category"] == key
        )
        rem = budget - spent
        rows.append(
            {
                "key": key,
                "Category": f"{meta['icon']} {meta['label']}",
                "CleanCategory": meta["label"],
                "Budget": budget,
                "Spent": spent,
                "Remaining": rem,
            }
        )
    df = pd.DataFrame(rows)
    tot_budget = float(df["Budget"].sum())
    tot_spent = float(df["Spent"].sum())
    tot_rem = tot_budget - tot_spent
    return df, tot_budget, tot_spent, tot_rem


def get_sorted_expenses_df() -> pd.DataFrame:
    if not st.session_state.expenses:
        return pd.DataFrame(
            columns=["ID", "Date/Time", "Trip Day", "Category", "Merchant/Note", "Amount"]
        )
    sorted_exps = sorted(
        st.session_state.expenses,
        key=lambda x: (int(x.get("day", 1)), x.get("created_at", "")),
    )
    records = []
    for e in sorted_exps:
        cat_label = CATEGORIES.get(e["category"], {}).get("label", e["category"])
        records.append(
            {
                "ID": e["id"],
                "Date/Time": e.get("timestamp", ""),
                "Trip Day": f"Day {e.get('day', 1)}",
                "Category": cat_label,
                "Merchant/Note": e.get("note") or cat_label,
                "Amount": float(e["amount"]),
            }
        )
    return pd.DataFrame(records)


def build_csv_bytes(summary_df: pd.DataFrame, exp_df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    days = st.session_state.trip_days
    buf.write(f"Trip Name,{st.session_state.trip_name}\n")
    buf.write(f"Trip Duration,{days} Day{'s' if days != 1 else ''}\n")
    buf.write(f"Exported At,{datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n")

    buf.write("CATEGORY BUDGET SUMMARY\n")
    out_sum = summary_df[["CleanCategory", "Budget", "Spent", "Remaining"]].rename(
        columns={"CleanCategory": "Category"}
    )
    tot_row = pd.DataFrame(
        [
            {
                "Category": "TOTAL",
                "Budget": out_sum["Budget"].sum(),
                "Spent": out_sum["Spent"].sum(),
                "Remaining": out_sum["Remaining"].sum(),
            }
        ]
    )
    pd.concat([out_sum, tot_row], ignore_index=True).to_csv(buf, index=False)

    buf.write("\nITEMIZED EXPENSES\n")
    if exp_df.empty:
        buf.write("No expenses logged yet.\n")
    else:
        exp_df.drop(columns=["ID"]).to_csv(buf, index=False)

    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def build_excel_bytes(summary_df: pd.DataFrame, exp_df: pd.DataFrame) -> bytes:
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        # Sheet 1: Summary
        out_sum = summary_df[["CleanCategory", "Budget", "Spent", "Remaining"]].rename(
            columns={"CleanCategory": "Category"}
        )
        tot_row = pd.DataFrame(
            [
                {
                    "Category": "TOTAL",
                    "Budget": out_sum["Budget"].sum(),
                    "Spent": out_sum["Spent"].sum(),
                    "Remaining": out_sum["Remaining"].sum(),
                }
            ]
        )
        full_sum = pd.concat([out_sum, tot_row], ignore_index=True)
        full_sum.to_excel(writer, sheet_name="Budget Summary", index=False, startrow=4)

        ws_sum = writer.sheets["Budget Summary"]
        ws_sum["A1"] = "Trip Name"
        ws_sum["B1"] = st.session_state.trip_name
        ws_sum["A2"] = "Duration (Days)"
        ws_sum["B2"] = st.session_state.trip_days
        ws_sum["A3"] = "Exported"
        ws_sum["B3"] = datetime.now().strftime("%Y-%m-%d %H:%M")

        # Sheet 2: Expenses
        clean_exp = (
            exp_df.drop(columns=["ID"])
            if not exp_df.empty
            else pd.DataFrame(
                columns=["Date/Time", "Trip Day", "Category", "Merchant/Note", "Amount"]
            )
        )
        clean_exp.to_excel(writer, sheet_name="Itemized Expenses", index=False)

    return output.getvalue()


# -----------------------------------------------------------------------------
# Setup / Edit Trip Screen
# -----------------------------------------------------------------------------
if st.session_state.show_setup:
    st.title("🎲 Trip Budget Setup")
    st.caption("Configure your trip name, length, and spending limits per category.")

    with st.form("trip_setup_form"):
        trip_name_in = st.text_input(
            "Trip Name",
            value=st.session_state.trip_name,
            placeholder="e.g., Vegas Weekend",
        )
        trip_days_in = st.number_input(
            "Trip Duration (Days)",
            min_value=1,
            max_value=30,
            value=int(st.session_state.trip_days),
            step=1,
        )

        st.subheader("Category Allocations ($)")
        col1, col2 = st.columns(2)
        b_trans = col1.number_input(
            "🚕 Transportation",
            min_value=0.0,
            value=float(st.session_state.budgets["transportation"]),
            step=10.0,
            format="%.2f",
        )
        b_food = col2.number_input(
            "🍽️ Food",
            min_value=0.0,
            value=float(st.session_state.budgets["food"]),
            step=10.0,
            format="%.2f",
        )
        b_ent = col1.number_input(
            "🎟️ Entertainment",
            min_value=0.0,
            value=float(st.session_state.budgets["entertainment"]),
            step=10.0,
            format="%.2f",
        )
        b_misc = col2.number_input(
            "🛍️ Misc",
            min_value=0.0,
            value=float(st.session_state.budgets["misc"]),
            step=10.0,
            format="%.2f",
        )

        total_preview = b_trans + b_food + b_ent + b_misc
        daily_preview = total_preview / max(1, int(trip_days_in))
        st.info(
            f"**Total Budget:** {fmt_money(total_preview)}  |  "
            f"**Daily Pace:** {fmt_money(daily_preview)} / day"
        )

        c_save, c_cancel = st.columns([2, 1])
        submitted = c_save.form_submit_button("Start Tracking →", use_container_width=True, type="primary")
        canceled = (
            c_cancel.form_submit_button("Cancel", use_container_width=True)
            if st.session_state.configured
            else False
        )

        if submitted:
            st.session_state.trip_name = trip_name_in.strip() or "My Trip"
            st.session_state.trip_days = int(trip_days_in)
            st.session_state.budgets = {
                "transportation": float(b_trans),
                "food": float(b_food),
                "entertainment": float(b_ent),
                "misc": float(b_misc),
            }
            # Clamp any existing expenses if trip days were shortened
            for exp in st.session_state.expenses:
                if int(exp.get("day", 1)) > st.session_state.trip_days:
                    exp["day"] = st.session_state.trip_days
            st.session_state.configured = True
            st.session_state.show_setup = False
            save_state()
            st.rerun()

        if canceled:
            st.session_state.show_setup = False
            st.rerun()

    st.stop()


# -----------------------------------------------------------------------------
# Main Dashboard View
# -----------------------------------------------------------------------------
summary_df, total_budget, total_spent, total_rem = compute_summary()
days_count = st.session_state.trip_days
daily_target = total_budget / max(1, days_count)

# Header Bar
h_left, h_right = st.columns([3, 1])
with h_left:
    st.markdown(f"### {st.session_state.trip_name}")
    st.caption(
        f"{days_count}-Day Trip  •  Daily Target: {fmt_money(daily_target)}/day"
    )
with h_right:
    if st.button("⚙️ Edit Trip", use_container_width=True):
        st.session_state.show_setup = True
        st.rerun()

# Hero Summary Card
rem_color = "#f87171" if total_rem < 0 else ("#fbbf24" if total_budget > 0 and total_rem / total_budget <= 0.2 else "#34d399")
pct_used = min(100.0, (total_spent / total_budget * 100.0)) if total_budget > 0 else (100.0 if total_spent > 0 else 0.0)

st.markdown(
    f"""
    <div class="hero-card">
        <div style="font-size:0.75rem; text-transform:uppercase; letter-spacing:0.08em; color:#9ca3af;">
            Total Remaining
        </div>
        <div style="font-size:2.3rem; font-weight:800; color:{rem_color}; line-height:1.15; margin:4px 0 12px 0;">
            {fmt_money(total_rem)}
        </div>
        <div style="display:flex; justify-content:space-between; font-size:0.85rem; color:#d1d5db;">
            <span>Spent: <strong>{fmt_money(total_spent)}</strong></span>
            <span>Budget: <strong>{fmt_money(total_budget)}</strong></span>
        </div>
        <div class="prog-bg">
            <div style="width:{pct_used:.1f}%; height:100%; background:{rem_color};"></div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# 2x2 Category Dashboard Cards
cat_rows = summary_df.to_dict(orient="records")
grid_cols = st.columns(2)
for idx, row in enumerate(cat_rows):
    meta = CATEGORIES[row["key"]]
    b = row["Budget"]
    s = row["Spent"]
    r = row["Remaining"]
    ratio = (s / b) if b > 0 else (1.0 if s > 0 else 0.0)
    fill_pct = min(100.0, ratio * 100.0)

    if r < 0:
        status_color = "#f87171"
        sub_text = f"Over by {fmt_money(abs(r))} ({fmt_money(s)} / {fmt_money(b)})"
    elif b > 0 and (r / b) <= 0.2:
        status_color = "#fbbf24"
        sub_text = f"{fmt_money(s)} spent of {fmt_money(b)}"
    else:
        status_color = meta["color"]
        sub_text = f"{fmt_money(s)} spent of {fmt_money(b)}"

    with grid_cols[idx % 2]:
        st.markdown(
            f"""
            <div class="cat-card">
                <div class="cat-title">{meta['icon']} {meta['label']}</div>
                <div class="cat-rem" style="color:{status_color};">{fmt_money(r)}</div>
                <div class="cat-sub">{sub_text}</div>
                <div class="prog-bg">
                    <div style="width:{fill_pct:.1f}%; height:100%; background:{status_color};"></div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

st.divider()

# -----------------------------------------------------------------------------
# Log or Edit Expense Form
# -----------------------------------------------------------------------------
editing_item = next(
    (e for e in st.session_state.expenses if e["id"] == st.session_state.editing_id),
    None,
)

form_title = "✏️ Edit Expense" if editing_item else "➕ Log Expense"
with st.expander(form_title, expanded=True):
    cat_keys = list(CATEGORIES.keys())
    default_cat_idx = (
        cat_keys.index(editing_item["category"]) if editing_item else 1
    )
    default_day = int(editing_item["day"]) if editing_item else 1
    default_amt = float(editing_item["amount"]) if editing_item else 0.0
    default_note = editing_item.get("note", "") if editing_item else ""

    with st.form("expense_form", clear_on_submit=not bool(editing_item)):
        f1, f2 = st.columns(2)
        amt_in = f1.number_input(
            "Amount ($)",
            min_value=0.0,
            value=default_amt,
            step=1.0,
            format="%.2f",
        )
        cat_in = f2.selectbox(
            "Category",
            options=cat_keys,
            index=default_cat_idx,
            format_func=lambda k: f"{CATEGORIES[k]['icon']} {CATEGORIES[k]['label']}",
        )

        f3, f4 = st.columns([1, 2])
        day_in = f3.selectbox(
            "Trip Day",
            options=list(range(1, days_count + 1)),
            index=min(default_day - 1, days_count - 1),
            format_func=lambda d: f"Day {d}",
        )
        note_in = f4.text_input(
            "Merchant / Note (optional)",
            value=default_note,
            placeholder="e.g., Monorail pass, Tacos, Show tickets",
        )

        btn_col1, btn_col2 = st.columns([2, 1])
        save_exp = btn_col1.form_submit_button(
            "Update Expense" if editing_item else "Save Expense",
            type="primary",
            use_container_width=True,
        )
        cancel_edit = (
            btn_col2.form_submit_button("Cancel Edit", use_container_width=True)
            if editing_item
            else False
        )

        if save_exp:
            if amt_in <= 0:
                st.warning("Enter an amount greater than $0.00.")
            else:
                if editing_item:
                    editing_item["amount"] = round(float(amt_in), 2)
                    editing_item["category"] = cat_in
                    editing_item["day"] = int(day_in)
                    editing_item["note"] = note_in.strip()
                    st.session_state.editing_id = None
                else:
                    now = datetime.now()
                    st.session_state.expenses.append(
                        {
                            "id": f"exp_{int(now.timestamp() * 1000)}",
                            "amount": round(float(amt_in), 2),
                            "category": cat_in,
                            "day": int(day_in),
                            "note": note_in.strip(),
                            "timestamp": now.strftime("%b %d, %I:%M %p"),
                            "created_at": now.isoformat(),
                        }
                    )
                save_state()
                st.rerun()

        if cancel_edit:
            st.session_state.editing_id = None
            st.rerun()

# -----------------------------------------------------------------------------
# Expense History & Filters
# -----------------------------------------------------------------------------
st.subheader("Recent Expenses")

if not st.session_state.expenses:
    st.info("No expenses logged yet. Add your first expense above.")
else:
    flt1, flt2 = st.columns(2)
    day_filter = flt1.selectbox(
        "Filter by Day",
        options=["ALL"] + list(range(1, days_count + 1)),
        format_func=lambda x: "All Days" if x == "ALL" else f"Day {x}",
    )
    cat_filter = flt2.selectbox(
        "Filter by Category",
        options=["ALL"] + list(CATEGORIES.keys()),
        format_func=lambda x: "All Categories"
        if x == "ALL"
        else f"{CATEGORIES[x]['icon']} {CATEGORIES[x]['label']}",
    )

    filtered = [
        e
        for e in reversed(st.session_state.expenses)
        if (day_filter == "ALL" or int(e["day"]) == day_filter)
        and (cat_filter == "ALL" or e["category"] == cat_filter)
    ]

    if not filtered:
        st.caption("No expenses match the selected filters.")
    else:
        for exp in filtered:
            meta = CATEGORIES[exp["category"]]
            title = exp["note"] if exp["note"] else meta["label"]
            c_info, c_amt, c_edit, c_del = st.columns([4, 2, 1.2, 1])

            with c_info:
                st.markdown(f"**{meta['icon']} {title}**")
                st.caption(f"Day {exp['day']} • {meta['label']} • {exp['timestamp']}")
            with c_amt:
                st.markdown(f"**-{fmt_money(exp['amount'])}**")
            with c_edit:
                if st.button("Edit", key=f"edit_{exp['id']}", use_container_width=True):
                    st.session_state.editing_id = exp["id"]
                    st.rerun()
            with c_del:
                if st.button("✕", key=f"del_{exp['id']}", use_container_width=True):
                    st.session_state.expenses = [
                        item
                        for item in st.session_state.expenses
                        if item["id"] != exp["id"]
                    ]
                    if st.session_state.editing_id == exp["id"]:
                        st.session_state.editing_id = None
                    save_state()
                    st.rerun()

# -----------------------------------------------------------------------------
# Spreadsheet Export & Reset Controls
# -----------------------------------------------------------------------------
st.divider()
st.subheader("📤 Export & Data")

exp_df = get_sorted_expenses_df()
safe_slug = "".join(
    ch.lower() if ch.isalnum() else "_" for ch in st.session_state.trip_name
).strip("_") or "trip_expenses"

ex1, ex2 = st.columns(2)
with ex1:
    st.download_button(
        label="Download CSV (.csv)",
        data=build_csv_bytes(summary_df, exp_df),
        file_name=f"{safe_slug}.csv",
        mime="text/csv",
        use_container_width=True,
    )
with ex2:
    st.download_button(
        label="Download Excel (.xlsx)",
        data=build_excel_bytes(summary_df, exp_df),
        file_name=f"{safe_slug}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        use_container_width=True,
    )

with st.expander("Danger Zone: Clear or Reset"):
    r1, r2 = st.columns(2)
    if r1.button("Clear All Expenses", use_container_width=True):
        st.session_state.expenses = []
        st.session_state.editing_id = None
        save_state()
        st.rerun()
    if r2.button("Reset Entire Trip", use_container_width=True):
        st.session_state.expenses = []
        st.session_state.editing_id = None
        st.session_state.configured = False
        st.session_state.show_setup = True
        save_state()
        st.rerun()