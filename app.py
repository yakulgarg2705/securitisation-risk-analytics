import pandas as pd
import numpy as np
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go

# ---------------------------------------------------------
# 1. Page Setup & Institutional Styling
# ---------------------------------------------------------
st.set_page_config(
    page_title="ZAAUTO2024-1 | Securitisation Risk & Waterfall Portal",
    layout="wide"
)

st.markdown("""
<style>
    /* Clean page spacing and typography */
    .block-container {
        padding-top: 1.6rem;
        padding-bottom: 2rem;
        max-width: 1400px;
    }
    html, body, [class*="css"] {
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
        color: #111827;
    }

    /* Deal Header Strip */
    .deal-header {
        background-color: #0F2942;
        color: #FFFFFF;
        padding: 1.25rem 1.5rem;
        border-radius: 6px;
        margin-bottom: 1.2rem;
    }
    .deal-title {
        font-size: 1.55rem;
        font-weight: 700;
        letter-spacing: -0.01em;
        margin: 0;
        color: #FFFFFF;
    }
    .deal-subtitle {
        font-size: 0.88rem;
        color: #CBD5E1;
        margin-top: 0.35rem;
        margin-bottom: 0;
    }

    /* Crisp, Uniform-Height KPI Metric Cards */
    div[data-testid="stMetric"] {
        background-color: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-top: 3px solid #0F2942;
        padding: 0.9rem 1rem;
        border-radius: 6px;
        min-height: 112px;
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.82rem;
        font-weight: 600;
        color: #475569;
        text-transform: uppercase;
        letter-spacing: 0.03em;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.55rem;
        font-weight: 700;
        color: #0F172A;
    }

    /* Refined Tabs */
    button[data-baseweb="tab"] {
        font-size: 0.95rem;
        font-weight: 600;
        padding: 0.6rem 1.2rem;
    }
</style>
""", unsafe_allow_html=True)

PLOT_CONFIG = {"displayModeBar": False}

def apply_clean_layout(fig, y_title="", x_title="", height=370, show_legend=True):
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="#FFFFFF",
        font=dict(family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", color="#111827", size=12),
        xaxis=dict(title=x_title, showgrid=False, linecolor="#CBD5E1", tickfont=dict(color="#334155")),
        yaxis=dict(title=y_title, gridcolor="#E2E8F0", zerolinecolor="#CBD5E1", tickfont=dict(color="#334155")),
        margin=dict(l=20, r=20, t=20, b=65 if show_legend else 30),
        showlegend=show_legend,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.20,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color="#334155")
        ),
        hoverlabel=dict(bgcolor="#0F2942", font_color="#FFFFFF", font_size=12)
    )
    return fig


# ---------------------------------------------------------
# 2. Load & Cache Star Schema Data
# ---------------------------------------------------------
@st.cache_data
def load_data():
    fact_loan = pd.read_csv("cleaned_data/fact_loan_tape.csv")
    dim_loan = pd.read_csv("cleaned_data/dim_loan.csv")
    dim_servicer = pd.read_csv("cleaned_data/dim_servicer.csv")
    fact_dpd = pd.read_csv("cleaned_data/fact_dpd_snapshot.csv")
    fact_static = pd.read_csv("cleaned_data/fact_static_pool.csv")
    fact_loss = pd.read_csv("cleaned_data/fact_dynamic_loss.csv")

    loan_df = (
        fact_loan
        .merge(dim_loan[["LoanID", "Region", "VehicleType", "VintageID"]], on="LoanID", how="left")
        .merge(dim_servicer, on="ServicerID", how="left")
    )

    fact_dpd["SnapshotDate"] = pd.to_datetime(fact_dpd["SnapshotDate"])
    fact_loss["ReportingDate"] = pd.to_datetime(fact_loss["ReportingDate"])

    return loan_df, fact_dpd, fact_static, fact_loss

loan_df, fact_dpd, fact_static, fact_loss = load_data()


# ---------------------------------------------------------
# 3. Shared Waterfall & Stress Engine
# ---------------------------------------------------------
def run_waterfall_engine(
    df_loss,
    loss_multiplier=1.0,
    trigger_pct=3.0,
    equity_pct=8.0,
    mezz_pct=12.0,
    trigger_on=True
):
    start_pool = df_loss.loc[0, "BOP_Balance"]
    trigger_limit = start_pool * (trigger_pct / 100.0)

    senior_pct = 100.0 - equity_pct - mezz_pct
    senior_bal = start_pool * (senior_pct / 100.0)
    mezz_bal = start_pool * (mezz_pct / 100.0)
    equity_bal = start_pool * (equity_pct / 100.0)

    cum_net_loss = 0.0
    trigger_hit_month = None
    eq_loss_total = 0.0
    mezz_loss_total = 0.0
    senior_loss_total = 0.0

    rows = []

    for _, row in df_loss.iterrows():
        extra_loss = row["NetLoss_ThisMonth"] * (loss_multiplier - 1.0)
        stressed_net_loss = row["NetLoss_ThisMonth"] * loss_multiplier
        cash_in = max(0.0, row["CollectionsTotal"] - extra_loss)
        cash = cash_in

        cum_net_loss += stressed_net_loss
        trigger_active = trigger_on and (cum_net_loss >= trigger_limit)
        if trigger_active and trigger_hit_month is None:
            trigger_hit_month = row["ReportingDate"].strftime("%Y-%m")

        # 1. Servicer Fee (0.50% p.a.)
        servicer_fee = min(cash, row["BOP_Balance"] * (0.0050 / 12))
        cash -= servicer_fee

        # 2. Senior Interest (8.25% p.a.)
        senior_int = min(cash, senior_bal * (0.0825 / 12))
        cash -= senior_int

        # 3. Mezzanine Interest (10.50% p.a.)
        mezz_int = min(cash, mezz_bal * (0.1050 / 12))
        cash -= mezz_int

        # 4. Principal (Sequential: Senior first, then Mezzanine)
        prin_target = max(
            0.0,
            row["ScheduledAmort"] + row["Prepayments_ThisMonth"] + row["Recoveries_ThisMonth"] - extra_loss
        )
        senior_prin = min(cash, prin_target, senior_bal)
        cash -= senior_prin
        senior_bal -= senior_prin

        mezz_prin = min(cash, prin_target - senior_prin, mezz_bal)
        cash -= mezz_prin
        mezz_bal -= mezz_prin

        # 5. Turbo Trigger Check
        if trigger_active:
            turbo_sen = min(cash, senior_bal)
            cash -= turbo_sen
            senior_bal -= turbo_sen
            senior_prin += turbo_sen

            turbo_mezz = min(cash, mezz_bal)
            cash -= turbo_mezz
            mezz_bal -= turbo_mezz
            mezz_prin += turbo_mezz

            equity_cash = cash
        else:
            equity_cash = cash

        # 6. Loss Absorption (Bottom-up: Equity -> Mezzanine -> Senior)
        loss_left = stressed_net_loss

        eq_hit = min(equity_bal, loss_left)
        equity_bal -= eq_hit
        eq_loss_total += eq_hit
        loss_left -= eq_hit

        mezz_hit = min(mezz_bal, loss_left)
        mezz_bal -= mezz_hit
        mezz_loss_total += mezz_hit
        loss_left -= mezz_hit

        sen_hit = min(senior_bal, loss_left)
        senior_bal -= sen_hit
        senior_loss_total += sen_hit

        rows.append({
            "Month": row["ReportingDate"].strftime("%Y-%m"),
            "Cash_In_L": cash_in / 1e5,
            "Servicer_Fee_L": servicer_fee / 1e5,
            "Senior_Int_L": senior_int / 1e5,
            "Mezz_Int_L": mezz_int / 1e5,
            "Senior_Prin_L": senior_prin / 1e5,
            "Mezz_Prin_L": mezz_prin / 1e5,
            "Equity_Cash_L": equity_cash / 1e5,
            "Senior_End_Cr": senior_bal / 1e7,
            "Mezz_End_Cr": mezz_bal / 1e7,
            "Equity_End_Cr": equity_bal / 1e7
        })

    wf_df = pd.DataFrame(rows)
    summary = {
        "start_pool_cr": start_pool / 1e7,
        "equity_start_cr": (start_pool * equity_pct / 100.0) / 1e7,
        "total_cash_in_l": wf_df["Cash_In_L"].sum(),
        "total_sen_prin_l": wf_df["Senior_Prin_L"].sum(),
        "total_eq_cash_l": wf_df["Equity_Cash_L"].sum(),
        "cum_net_loss_cr": cum_net_loss / 1e7,
        "eq_loss_cr": eq_loss_total / 1e7,
        "mezz_loss_cr": mezz_loss_total / 1e7,
        "senior_loss_cr": senior_loss_total / 1e7,
        "trigger_hit_month": trigger_hit_month if trigger_hit_month else "Not Hit",
        "senior_end_cr": wf_df["Senior_End_Cr"].iloc[-1],
        "equity_end_cr": wf_df["Equity_End_Cr"].iloc[-1]
    }
    return wf_df, summary


# ---------------------------------------------------------
# 4. Deal Header & Navigation Tabs
# ---------------------------------------------------------
st.markdown("""
<div class="deal-header">
    <p class="deal-title">Auto-Loan Securitisation Risk & Waterfall Portal</p>
    <p class="deal-subtitle">
        Pool ID: ZAAUTO2024-1 &nbsp;|&nbsp; Underlying Pool: 500 Auto Loans &nbsp;|&nbsp;
        Structure: 80% Senior / 12% Mezzanine / 8% Equity &nbsp;|&nbsp; Cutoff: October 2024
    </p>
</div>
""", unsafe_allow_html=True)

tab1, tab2, tab3 = st.tabs([
    "1. Investor Reporting",
    "2. Cash-Flow Waterfall",
    "3. Risk Arena (Stress Test)"
])

def reset_filters():
    st.session_state["f_servicer"] = []
    st.session_state["f_region"] = []
    st.session_state["f_vehicle"] = []


# =========================================================
# TAB 1: INVESTOR REPORTING (STAGE 5)
# =========================================================
with tab1:
    with st.container(border=True):
        servicers = sorted(loan_df["ServicerName"].dropna().unique())
        regions = sorted(loan_df["Region"].dropna().unique())
        vehicles = sorted(loan_df["VehicleType"].dropna().unique())

        f1, f2, f3, f4 = st.columns([3, 3, 3, 1.2], vertical_alignment="bottom")
        with f1:
            selected_servicers = st.multiselect("Servicer", servicers, placeholder="All Servicers", key="f_servicer")
        with f2:
            selected_regions = st.multiselect("Region", regions, placeholder="All Regions", key="f_region")
        with f3:
            selected_vehicles = st.multiselect("Vehicle Type", vehicles, placeholder="All Vehicle Types", key="f_vehicle")
        with f4:
            st.button("Reset", on_click=reset_filters, width="stretch")

    filtered_df = loan_df.copy()
    if selected_servicers:
        filtered_df = filtered_df[filtered_df["ServicerName"].isin(selected_servicers)]
    if selected_regions:
        filtered_df = filtered_df[filtered_df["Region"].isin(selected_regions)]
    if selected_vehicles:
        filtered_df = filtered_df[filtered_df["VehicleType"].isin(selected_vehicles)]

    if filtered_df.empty:
        st.warning("No loans match the selected filters. Click Reset to view the full pool.")
        st.stop()

    # KPI Row
    total_loans = len(filtered_df)
    total_bal = filtered_df["CurrentBalance"].sum()
    delinq_30_bal = filtered_df.loc[filtered_df["DelinquencyDays"] >= 30, "CurrentBalance"].sum()
    delinq_30_pct = (delinq_30_bal / total_bal) * 100 if total_bal > 0 else 0.0
    total_ecl = filtered_df["ECL_Provision"].sum()
    ecl_cov_pct = (total_ecl / total_bal) * 100 if total_bal > 0 else 0.0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Active Loans", f"{total_loans:,}")
    c2.metric("Current Pool Balance", f"Rs {total_bal / 1e7:.2f} Cr")
    c3.metric("30+ DPD Rate (Balance)", f"{delinq_30_pct:.2f}%")
    c4.metric("Total ECL Provision", f"Rs {total_ecl / 1e5:.2f} L", f"{ecl_cov_pct:.2f}% Coverage", delta_color="off")

    st.write("")

    # Row 1: IFRS 9 + Vintage Curves
    col_left, col_right = st.columns(2)

    with col_left:
        with st.container(border=True):
            st.markdown("#### IFRS 9 Risk Concentration")
            stage_df = filtered_df.groupby("IFRS9_Stage").agg(
                Balance=("CurrentBalance", "sum"),
                ECL=("ECL_Provision", "sum")
            ).reindex([1, 2, 3], fill_value=0).reset_index()

            stage_df["Stage_Label"] = stage_df["IFRS9_Stage"].map({
                1: "Stage 1 (0-29 DPD)",
                2: "Stage 2 (30-89 DPD)",
                3: "Stage 3 (90+ DPD)"
            })
            stage_df["Balance Share (%)"] = (stage_df["Balance"] / total_bal) * 100 if total_bal > 0 else 0
            stage_df["ECL Share (%)"] = (stage_df["ECL"] / total_ecl) * 100 if total_ecl > 0 else 0

            fig_ifrs = go.Figure()
            fig_ifrs.add_trace(go.Bar(
                name="Pool Balance Share (%)",
                x=stage_df["Stage_Label"],
                y=stage_df["Balance Share (%)"],
                text=stage_df["Balance Share (%)"].round(1).astype(str) + "%",
                textposition="outside",
                marker_color="#0F2942"
            ))
            fig_ifrs.add_trace(go.Bar(
                name="Total ECL Share (%)",
                x=stage_df["Stage_Label"],
                y=stage_df["ECL Share (%)"],
                text=stage_df["ECL Share (%)"].round(1).astype(str) + "%",
                textposition="outside",
                marker_color="#B83227"
            ))
            fig_ifrs.update_layout(barmode="group", yaxis_range=[0, 105])
            apply_clean_layout(fig_ifrs, y_title="Percentage (%)", height=360)
            st.plotly_chart(fig_ifrs, width="stretch", config=PLOT_CONFIG)

    with col_right:
        with st.container(border=True):
            st.markdown("#### Vintage Loss Curves (by Loan Age)")
            static_plot = fact_static.copy()
            static_plot["VintageYear"] = static_plot["VintageID"].str[:4]
            static_plot["Loss_%"] = static_plot["CumulativeNetLossRate"] * 100
            vintage_agg = (
                static_plot.groupby(["MonthsOnBook", "VintageYear"], as_index=False)["Loss_%"]
                .mean()
            )
            fig_vintage = px.line(
                vintage_agg,
                x="MonthsOnBook",
                y="Loss_%",
                color="VintageYear",
                markers=True,
                color_discrete_sequence=["#0F2942", "#2E6F9E", "#D9822B", "#B83227"],
                labels={"MonthsOnBook": "Months on Book", "Loss_%": "Cumulative Net Loss (%)", "VintageYear": "Year"}
            )
            apply_clean_layout(fig_vintage, y_title="Cumulative Net Loss (%)", x_title="Months on Book", height=360)
            st.plotly_chart(fig_vintage, width="stretch", config=PLOT_CONFIG)

    # Row 2: Roll-Rate Heatmap
    with st.container(border=True):
        st.markdown("#### Month-over-Month Delinquency Roll-Rate Matrix (%)")
        filtered_ids = set(filtered_df["LoanID"])
        dpd_sub = fact_dpd[fact_dpd["LoanID"].isin(filtered_ids)].sort_values(["LoanID", "SnapshotDate"]).copy()
        dpd_sub["Next_Bucket"] = dpd_sub.groupby("LoanID")["DPD_Bucket"].shift(-1)

        row_order = ["Current", "1-29 DPD", "30-59 DPD", "60-89 DPD", "90-119 DPD", "120+ DPD", "Default"]
        col_order = ["Current", "1-29 DPD", "30-59 DPD", "60-89 DPD", "90-119 DPD", "120+ DPD", "Default", "Repossessed"]

        roll_matrix = (
            pd.crosstab(dpd_sub["DPD_Bucket"], dpd_sub["Next_Bucket"], normalize="index") * 100
        ).reindex(index=row_order, columns=col_order).fillna(0).round(1)

        fig_heat = px.imshow(
            roll_matrix,
            text_auto=".1f",
            color_continuous_scale="YlOrRd",
            aspect="auto",
            labels=dict(x="Next Month Status", y="Current Month Status", color="Prob (%)")
        )
        fig_heat.update_layout(
            height=380,
            margin=dict(l=20, r=20, t=15, b=20),
            paper_bgcolor="rgba(0,0,0,0)"
        )
        st.plotly_chart(fig_heat, width="stretch", config=PLOT_CONFIG)

    # Row 3: Top 10 Riskiest Loans
    with st.container(border=True):
        st.markdown("#### Top 10 Highest-ECL Loans in Current Selection")
        top10 = (
            filtered_df.sort_values("ECL_Provision", ascending=False)
            .head(10)[["LoanID", "ServicerName", "Region", "VehicleType", "DelinquencyDays", "IFRS9_Stage", "CurrentBalance", "ECL_Provision"]]
            .copy()
        )
        top10["CurrentBalance"] = top10["CurrentBalance"].map("Rs {:,.0f}".format)
        top10["ECL_Provision"] = top10["ECL_Provision"].map("Rs {:,.0f}".format)
        st.dataframe(top10, width="stretch", hide_index=True)


# =========================================================
# TAB 2: CASH-FLOW WATERFALL (STAGE 5, PART 2)
# =========================================================
with tab2:
    base_wf, base_sum = run_waterfall_engine(fact_loss, loss_multiplier=1.0)

    total_out_l = base_wf[
        ["Servicer_Fee_L", "Senior_Int_L", "Mezz_Int_L", "Senior_Prin_L", "Mezz_Prin_L", "Equity_Cash_L"]
    ].sum().sum()
    diff_l = base_sum["total_cash_in_l"] - total_out_l
    sen_paydown_pct = (base_sum["total_sen_prin_l"] / (base_sum["start_pool_cr"] * 0.80 * 100)) * 100

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("12M Cash Collected", f"Rs {base_sum['total_cash_in_l'] / 100:.2f} Cr")
    k2.metric("Senior Principal Paid", f"Rs {base_sum['total_sen_prin_l'] / 100:.2f} Cr", f"{sen_paydown_pct:.1f}% Paid Down")
    k3.metric("Equity Cash Payout", f"Rs {base_sum['total_eq_cash_l']:.2f} L")
    k4.metric("Cash Conservation Diff", f"Rs {abs(diff_l):.4f} L", "Zero-Paisa Tie-Out", delta_color="off")

    st.write("")

    w_left, w_right = st.columns(2)

    with w_left:
        with st.container(border=True):
            st.markdown("#### Monthly Cash Distribution (Rs Lakh)")
            fig_wf = go.Figure()
            buckets = [
                ("Senior_Prin_L", "Senior Principal", "#0F2942"),
                ("Senior_Int_L", "Senior Interest", "#2E6F9E"),
                ("Mezz_Int_L", "Mezzanine Interest", "#7FA6C4"),
                ("Equity_Cash_L", "Equity Cash", "#D9822B"),
                ("Servicer_Fee_L", "Servicer Fee", "#94A3B8"),
            ]
            for col, name, color in buckets:
                fig_wf.add_trace(go.Bar(
                    name=name, x=base_wf["Month"], y=base_wf[col], marker_color=color
                ))
            fig_wf.update_layout(barmode="stack")
            apply_clean_layout(fig_wf, y_title="Cash Distributed (Rs Lakh)", height=380)
            st.plotly_chart(fig_wf, width="stretch", config=PLOT_CONFIG)

    with w_right:
        with st.container(border=True):
            st.markdown("#### Tranche Balance Paydown (Rs Crore)")
            fig_bal = go.Figure()
            fig_bal.add_trace(go.Scatter(
                x=base_wf["Month"], y=base_wf["Senior_End_Cr"],
                mode="lines+markers", name="Senior (80%)", line=dict(color="#0F2942", width=3)
            ))
            fig_bal.add_trace(go.Scatter(
                x=base_wf["Month"], y=base_wf["Mezz_End_Cr"],
                mode="lines+markers", name="Mezzanine (12%)", line=dict(color="#D9822B", width=3)
            ))
            fig_bal.add_trace(go.Scatter(
                x=base_wf["Month"], y=base_wf["Equity_End_Cr"],
                mode="lines+markers", name="Equity (8%)", line=dict(color="#B83227", width=3)
            ))
            apply_clean_layout(fig_bal, y_title="Ending Balance (Rs Crore)", height=380)
            st.plotly_chart(fig_bal, width="stretch", config=PLOT_CONFIG)

    with st.container(border=True):
        st.markdown("#### 12-Month Baseline Waterfall Schedule")
        st.dataframe(base_wf.round(2), width="stretch", hide_index=True)


# =========================================================
# TAB 3: RISK ARENA - LIVE STRESS TESTING (STAGE 6)
# =========================================================
with tab3:
    with st.container(border=True):
        st.markdown("#### Live Stress-Test Parameters")
        s1, s2, s3, s4 = st.columns([3, 3, 3, 2], vertical_alignment="center")
        with s1:
            loss_mult = st.slider("Loss Multiplier (vs. Base Case)", 1.0, 10.0, 1.0, 0.5)
        with s2:
            trig_pct = st.slider("Turbo Trigger Limit (% of Start Pool)", 1.0, 8.0, 3.0, 0.5)
        with s3:
            eq_pct = st.slider("Equity Cushion (% of Pool)", 4.0, 15.0, 8.0, 1.0)
        with s4:
            trig_on = st.toggle("Enable Turbo Trigger", value=True)

    stress_wf, stress_sum = run_waterfall_engine(
        fact_loss,
        loss_multiplier=loss_mult,
        trigger_pct=trig_pct,
        equity_pct=eq_pct,
        mezz_pct=12.0,
        trigger_on=trig_on
    )

    if stress_sum["senior_loss_cr"] > 0:
        st.error(
            f"SEVERE BREACH: Equity and Mezzanine are wiped out. Senior loses Rs {stress_sum['senior_loss_cr']:.2f} Cr."
        )
    elif stress_sum["mezz_loss_cr"] > 0:
        st.warning(
            f"MEZZANINE HIT: Equity cushion (Rs {stress_sum['equity_start_cr']:.2f} Cr) is wiped out. "
            f"Mezzanine absorbs Rs {stress_sum['mezz_loss_cr']:.2f} Cr, while Senior remains 100% protected (Rs 0.00 loss)."
        )
    else:
        st.success(
            f"DEAL PROTECTED: Equity absorbs all Rs {stress_sum['cum_net_loss_cr']:.2f} Cr in losses. "
            f"Both Mezzanine and Senior lose Rs 0.00."
        )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("12M Stressed Net Loss", f"Rs {stress_sum['cum_net_loss_cr']:.2f} Cr", f"{loss_mult:.1f}x Base", delta_color="off")
    m2.metric("Turbo Trigger Hit Month", stress_sum["trigger_hit_month"], "Active" if trig_on else "Disabled", delta_color="off")
    m3.metric("Equity Cash Payout", f"Rs {stress_sum['total_eq_cash_l']:.2f} L")
    m4.metric("Mezz / Senior Loss", f"Rs {stress_sum['mezz_loss_cr']:.2f} / {stress_sum['senior_loss_cr']:.2f} Cr")

    st.write("")

    r_left, r_right = st.columns(2)

    with r_left:
        with st.container(border=True):
            st.markdown("#### Loss Absorption Across Stress Scenarios")
            bench_mults = sorted(list(set([1.0, 3.0, 5.0, 8.0, loss_mult])))
            comp_rows = []
            for mult in bench_mults:
                _, s_res = run_waterfall_engine(
                    fact_loss, loss_multiplier=mult, trigger_pct=trig_pct, equity_pct=eq_pct, mezz_pct=12.0, trigger_on=trig_on
                )
                label = f"{mult:.1f}x (Live)" if mult == loss_mult else f"{mult:.0f}x"
                comp_rows.append({
                    "Scenario": label,
                    "Equity_Loss": s_res["eq_loss_cr"],
                    "Mezz_Loss": s_res["mezz_loss_cr"],
                    "Senior_Loss": s_res["senior_loss_cr"]
                })
            comp_df = pd.DataFrame(comp_rows)

            fig_comp = go.Figure()
            fig_comp.add_trace(go.Bar(name="Equity Loss", x=comp_df["Scenario"], y=comp_df["Equity_Loss"], marker_color="#D9822B"))
            fig_comp.add_trace(go.Bar(name="Mezzanine Loss", x=comp_df["Scenario"], y=comp_df["Mezz_Loss"], marker_color="#B83227"))
            fig_comp.add_trace(go.Bar(name="Senior Loss", x=comp_df["Scenario"], y=comp_df["Senior_Loss"], marker_color="#0F2942"))
            fig_comp.add_hline(
                y=stress_sum["equity_start_cr"],
                line_dash="dash",
                line_color="#334155",
                annotation_text=f"Equity Shield: Rs {stress_sum['equity_start_cr']:.2f} Cr",
                annotation_position="top left",
                annotation_bgcolor="rgba(255,255,255,0.85)"
            )
            fig_comp.update_layout(barmode="stack")
            apply_clean_layout(fig_comp, y_title="12M Net Loss (Rs Crore)", height=380)
            st.plotly_chart(fig_comp, width="stretch", config=PLOT_CONFIG)

    with r_right:
        with st.container(border=True):
            st.markdown("#### Monthly Equity Cash: Base vs. Live Stress")
            fig_eq = go.Figure()
            fig_eq.add_trace(go.Scatter(
                x=base_wf["Month"], y=base_wf["Equity_Cash_L"],
                mode="lines+markers", name="Base Case (1.0x)",
                line=dict(color="#94A3B8", width=2, dash="dot")
            ))
            fig_eq.add_trace(go.Scatter(
                x=stress_wf["Month"], y=stress_wf["Equity_Cash_L"],
                mode="lines+markers", name=f"Live Scenario ({loss_mult:.1f}x)",
                line=dict(color="#0F2942", width=3)
            ))
            apply_clean_layout(fig_eq, y_title="Monthly Equity Cash (Rs Lakh)", height=380)
            fig_eq.update_yaxes(rangemode="tozero")
            st.plotly_chart(fig_eq, width="stretch", config=PLOT_CONFIG)