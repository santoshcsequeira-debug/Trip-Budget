import io
import json
import os
from datetime import datetime
import pandas as pd
import streamlit as st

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
        padding-top: 0.75rem;
        padding-bottom: 2.5rem;
        padding-left: 0.85rem;
        padding-right: 0.85rem;
        max-width: 520px;
    }
    div[data-testid="stVerticalBlock"] {
        gap: 0.45rem;
    }
    div[data-testid="stHorizontalBlock"] {
        gap: 0.45rem;
    }
    .top-bar {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        margin-bottom: 2px;
    }
    .trip-title {
        font-size: 1.2rem;
        font-weight: 800;
        color: #f4f4f6;
        margin: 0;
    }
    .trip-meta {
        font-size: 0.75rem;
        color: #9ca3af;
    }
    .hero-compact {
        background: #141722;
        border: 1px solid #282c40;
        border-radius: 12px;
        padding: 11px 14px;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .hero-label {
        font-size: 0.68rem;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #9ca3af;
    }
    .hero-val {
        font-size: 1.55rem;
        font-weight: 800;
        line-height: 1.1;
        font-variant-numeric: tabular-nums;
    }
    .hero-side {
        text-align: right;
        font-size: 0.78rem;
        color: #cbd5e1;
        line-height: 1.35;
    }
    .cat-compact {
        background: #141722;
        border: 1px solid #25293b;
        border-radius: 11px;
        padding: 9px 11px;
    }
    .cat-head {
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: 0.78rem;
        font-weight: 700;
        color: #e5e7eb;
    }
    .cat-rem-sm {
        font-size: 1.08rem;
        font-weight: 800;
        margin: 2px 0;
        font-variant-numeric: tabular-nums;
    }
    .cat-cap {
        font-size: 0.68rem;
        color: #9ca3af;
        font-variant-numeric: tabular-nums;
    }
    .bar-track {
        width: 100%;
        height: 5px;
        background: #232738;
        border-radius: 999px;
        overflow: hidden;
        margin-top: 5px;
    }
    .exp-row {
        background: #141722;
        border: 1px solid #222638;
        border-radius: 9px;
        padding: 7px 10px;
        margin-bottom: 4px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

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
    st.session_state.preset_amount = 0.0
    st.session_state.show_setup = not saved["configured"]
    st.session_state.initialized = True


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
        rows.append(
            {
                "key": key,
                "CleanCategory": meta["label"],
                "Budget": budget,
                "Spent": spent,
                "Remaining": budget - spent,
            }
        )
    df = pd.DataFrame(rows)
    tot_budget = float(df["Budget"].sum())
    tot_spent = float(df["Spent"].sum())
    return df, tot_budget, tot_spent, tot_budget - tot_spent


def get_sorted_expenses_df() -> pd.DataFrame:
    if not st.session_state.expenses:
        return pd.DataFrame(
            columns=["ID", "Date/Time", "Trip Day", "Category", "Merchant/Note", "Amount"]
        )
    sorted_exps = sorted(
        st.session_state.expenses,
        key=lambda x: (int(x.get("day", 1)), x.get("created_at", "")),
    )
    return pd.DataFrame(
        [
            {
                "ID": e["id"],
                "Date/Time": e.get("timestamp", ""),
                "Trip Day": f"Day {e.get('day', 1)}",
                "Category": CATEGORIES.get(e["category"], {}).get("label", e["category"]),
                "Merchant/Note": e.get("note")
                or CATEGORIES.get(e["category"], {}).get("label", e["category"]),
                "Amount": float(e["amount"]),
            }
            for e in sorted_exps
        ]
    )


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


def build_excel_bytes(summary_df: pd.DataFrame, exp_df: pd.DataFrame) -> bytes | None:
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        return None

    output = io.BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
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
# Compact Setup / Edit Trip View
# -----------------------------------------------------------------------------
if st.session_state.show_setup:
    st.markdown("#### Trip Budget Setup")
    with st.form("trip_setup_form"):
        c_n, c_d = st.columns([2.5, 1])
        trip_name_in = c_n.text_input("Trip Name", value=st.session_state.trip_name)
        trip_days_in = c_d.number_input(
            "Days", min_value=1, max_value=30, value=int(st.session_state.trip_days), step=1
        )

        g1, g2 = st.columns(2)
        b_trans = g1.number_input("🚕 Transport ($)", min_value=0.0, value=float(st.session_state.budgets["transportation"]), step=10.0, format="%.2f")
        b_food = g2.number_input("🍽️ Food ($)", min_value=0.0, value=float(st.session_state.budgets["food"]), step=10.0, format="%.2f")
        b_ent = g1.number_input("🎟️ Entertainment ($)", min_value=0.0, value=float(st.session_state.budgets["entertainment"]), step=10.0, format="%.2f")
        b_misc = g2.number_input("🛍️ Misc ($)", min_value=0.0, value=float(st.session_state.budgets["misc"]), step=10.0, format="%.2f")

        tot_p = b_trans + b_food + b_ent + b_misc
        st.caption(f"Total: **{fmt_money(tot_p)}**  •  Daily target: **{fmt_money(tot_p / max(1, int(trip_days_in)))}**/day")

        b_save, b_cancel = st.columns([2, 1])
        submitted = b_save.form_submit_button("Save & Track", type="primary", use_container_width=True)
        canceled = b_cancel.form_submit_button("Cancel", use_container_width=True) if st.session_state.configured else False

        if submitted:
            st.session_state.trip_name = trip_name_in.strip() or "My Trip"
            st.session_state.trip_days = int(trip_days_in)
            st.session_state.budgets = {
                "transportation": float(b_trans),
                "food": float(b_food),
                "entertainment": float(b_ent),
                "misc": float(b_misc),
            }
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
# Compact Mobile Dashboard
# -----------------------------------------------------------------------------
summary_df, total_budget, total_spent, total_rem = compute_summary()
days_count = st.session_state.trip_days
daily_target = total_budget / max(1, days_count)

top_l, top_r = st.columns([3.5, 1])
with top_l:
    st.markdown(
        f"<div class='top-bar'><span class='trip-title'>{st.session_state.trip_name}</span>"
        f"<span class='trip-meta'>{days_count}d • {fmt_money(daily_target)}/d</span></div>",
        unsafe_allow_html=True,
    )
with top_r:
    if st.button("⚙️ Setup", use_container_width=True):
        st.session_state.show_setup = True
        st.rerun()

rem_color = "#f87171" if total_rem < 0 else ("#fbbf24" if total_budget > 0 and total_rem / total_budget <= 0.2 else "#34d399")
st.markdown(
    f"""
    <div class="hero-compact">
        <div>
            <div class="hero-label">Remaining</div>
            <div class="hero-val" style="color:{rem_color};">{fmt_money(total_rem)}</div>
        </div>
        <div class="hero-side">
            <div>Spent: <b>{fmt_money(total_spent)}</b></div>
            <div>Budget: <b>{fmt_money(total_budget)}</b></div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# 2x2 Compact Category Grid
cat_rows = summary_df.to_dict(orient="records")
r_top = st.columns(2)
r_bot = st.columns(2)
grid_slots = [r_top[0], r_top[1], r_bot[0], r_bot[1]]

for idx, row in enumerate(cat_rows):
    meta = CATEGORIES[row["key"]]
    b, s, r = row["Budget"], row["Spent"], row["Remaining"]
    pct = min(100.0, (s / b * 100.0)) if b > 0 else (100.0 if s > 0 else 0.0)
    if r < 0:
        c_col = "#f87171"
    elif b > 0 and (r / b) <= 0.2:
        c_col = "#fbbf24"
    else:
        c_col = meta["color"]

    with grid_slots[idx]:
        st.markdown(
            f"""
            <div class="cat-compact">
                <div class="cat-head"><span>{meta['icon']} {meta['label']}</span><span>{pct:.0f}%</span></div>
                <div class="cat-rem-sm" style="color:{c_col};">{fmt_money(r)}</div>
                <div class="cat-cap">{fmt_money(s)} / {fmt_money(b)}</div>
                <div class="bar-track"><div style="width:{pct:.1f}%; height:100%; background:{c_col};"></div></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

# Quick-Tap Preset Amount Buttons (Outside st.form for instant updates)
editing_item = next(
    (e for e in st.session_state.expenses if e["id"] == st.session_state.editing_id),
    None,
)
cat_keys = list(CATEGORIES.keys())

p1, p2, p3, p4 = st.columns(4)
if p1.button("+$10", key="preset_10", use_container_width=True):
    st.session_state.preset_amount = round(float(st.session_state.preset_amount) + 10.0, 2)
    st.rerun()
if p2.button("+$25", key="preset_25", use_container_width=True):
    st.session_state.preset_amount = round(float(st.session_state.preset_amount) + 25.0, 2)
    st.rerun()
if p3.button("+$50", key="preset_50", use_container_width=True):
    st.session_state.preset_amount = round(float(st.session_state.preset_amount) + 50.0, 2)
    st.rerun()
if p4.button("Clear", key="preset_clear", use_container_width=True):
    st.session_state.preset_amount = 0.0
    st.rerun()

# Quick Log / Edit Expense Form
default_cat_idx = cat_keys.index(editing_item["category"]) if editing_item else 1
default_day = int(editing_item["day"]) if editing_item else 1
default_amt = float(st.session_state.preset_amount)
default_note = editing_item.get("note", "") if editing_item else ""

with st.form("quick_expense_form", clear_on_submit=not bool(editing_item)):
    f1, f2, f3 = st.columns([1.2, 1.4, 1])
    amt_in = f1.number_input("Amount ($)", min_value=0.0, value=default_amt, step=1.0, format="%.2f")
    cat_in = f2.selectbox(
        "Category",
        options=cat_keys,
        index=default_cat_idx,
        format_func=lambda k: f"{CATEGORIES[k]['icon']} {CATEGORIES[k]['label']}",
    )
    day_in = f3.selectbox(
        "Day",
        options=list(range(1, days_count + 1)),
        index=min(default_day - 1, days_count - 1),
        format_func=lambda d: f"D{d}",
    )

    n1, n2 = st.columns([2.4, 1.2])
    note_in = n1.text_input("Note (optional)", value=default_note, placeholder="Tacos, Uber, Show...")
    save_exp = n2.form_submit_button(
        "Update" if editing_item else "+ Add",
        type="primary",
        use_container_width=True,
    )

    if editing_item and st.form_submit_button("Cancel Edit", use_container_width=True):
        st.session_state.editing_id = None
        st.session_state.preset_amount = 0.0
        st.rerun()

    if save_exp:
        if amt_in <= 0:
            st.toast("Enter an amount above $0.00")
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
            st.session_state.preset_amount = 0.0
            save_state()
            st.rerun()

# Compact Expense History
if st.session_state.expenses:
    flt1, flt2 = st.columns(2)
    day_filter = flt1.selectbox(
        "Day Filter",
        options=["ALL"] + list(range(1, days_count + 1)),
        format_func=lambda x: "All Days" if x == "ALL" else f"Day {x}",
        label_visibility="collapsed",
    )
    cat_filter = flt2.selectbox(
        "Category Filter",
        options=["ALL"] + cat_keys,
        format_func=lambda x: "All Categories" if x == "ALL" else f"{CATEGORIES[x]['icon']} {CATEGORIES[x]['label']}",
        label_visibility="collapsed",
    )

    filtered = [
        e
        for e in reversed(st.session_state.expenses)
        if (day_filter == "ALL" or int(e["day"]) == day_filter)
        and (cat_filter == "ALL" or e["category"] == cat_filter)
    ]

    for exp in filtered:
        meta = CATEGORIES[exp["category"]]
        title = exp["note"] if exp["note"] else meta["label"]
        c_txt, c_val, c_ed, c_rm = st.columns([4.2, 2.0, 1.1, 0.9])
        with c_txt:
            st.markdown(
                f"<div class='exp-row'><b>{meta['icon']} {title}</b><br>"
                f"<span style='font-size:0.68rem; color:#9ca3af;'>D{exp['day']} • {exp['timestamp']}</span></div>",
                unsafe_allow_html=True,
            )
        with c_val:
            st.markdown(f"<div style='padding-top:11px; font-weight:700; font-size:0.88rem;'>-{fmt_money(exp['amount'])}</div>", unsafe_allow_html=True)
        with c_ed:
            if st.button("✎", key=f"ed_{exp['id']}", use_container_width=True):
                st.session_state.editing_id = exp["id"]
                st.session_state.preset_amount = float(exp["amount"])
                st.rerun()
        with c_rm:
            if st.button("✕", key=f"rm_{exp['id']}", use_container_width=True):
                st.session_state.expenses = [i for i in st.session_state.expenses if i["id"] != exp["id"]]
                if st.session_state.editing_id == exp["id"]:
                    st.session_state.editing_id = None
                    st.session_state.preset_amount = 0.0
                save_state()
                st.rerun()

# Compact Export & Reset Row
exp_df = get_sorted_expenses_df()
safe_slug = "".join(ch.lower() if ch.isalnum() else "_" for ch in st.session_state.trip_name).strip("_") or "trip_expenses"
excel_bytes = build_excel_bytes(summary_df, exp_df)

ex1, ex2, ex3 = st.columns([1.4, 1.4, 1])
with ex1:
    st.download_button(
        "CSV",
        data=build_csv_bytes(summary_df, exp_df),
        file_name=f"{safe_slug}.csv",
        mime="text/csv",
        use_container_width=True,
    )
with ex2:
    if excel_bytes is not None:
        st.download_button(
            "Excel",
            data=excel_bytes,
            file_name=f"{safe_slug}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    else:
        st.button("Excel N/A", disabled=True, use_container_width=True, help="Install openpyxl for .xlsx")
with ex3:
    with st.popover("Reset"):
        if st.button("Clear Expenses", use_container_width=True):
            st.session_state.expenses = []
            st.session_state.editing_id = None
            st.session_state.preset_amount = 0.0
            save_state()
            st.rerun()
        if st.button("New Trip", use_container_width=True):
            st.session_state.expenses = []
            st.session_state.editing_id = None
            st.session_state.preset_amount = 0.0
            st.session_state.configured = False
            st.session_state.show_setup = True
            save_state()
            st.rerun()
