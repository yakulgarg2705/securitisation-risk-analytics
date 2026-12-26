# Auto-Loan Securitisation Risk & Cash-Flow Waterfall Portal (Pool ZAAUTO2024-1)

**Live Interactive Dashboard:**  [Open Streamlit Portal]( https://securitisation-risk-analytics.streamlit.app/ )

An end-to-end credit risk, IFRS 9 Expected Credit Loss (ECL), and structured finance cash-flow waterfall analytics platform built on a 500-loan Indian auto-loan securitisation pool (Rs 31.78 Cr current balance). The project transforms raw servicer extracts into an 8-table Star Schema, audits 12 months of sequential tranche payments with zero-paisa reconciliation, and provides a live stress-testing portal for institutional investors.

---

## Key Analytical Findings

| Metric / Area | Verified Result | Business Implication |
| :--- | :--- | :--- |
| **Pool Size & Delinquency** | 500 loans, Rs 31.78 Cr balance, 14.11% 30+ DPD | Early-stage arrears require targeted intervention before accounts cross Day 30. |
| **IFRS 9 Risk Concentration** | Rs 116.63 L Total ECL (3.67% coverage); Stage 3 is 5.6% of balance but 61.9% of ECL | Credit loss reserves are heavily concentrated in 90+ DPD accounts. |
| **Roll-Rate Recovery Cliff** | 53.2% cure rate in 1-29 DPD, dropping to 0% past 30 DPD | Collections teams achieve the highest ROI by intervening within the first 29 days of missed payment. |
| **12M Cash-Flow Waterfall** | Rs 22.43 Cr collected, Rs 16.86 Cr Senior principal paid (38.8% paydown), Rs 0.0000 L tie-out variance | Confirms strict legal priority compliance with zero cash leakage across all 12 periods. |
| **Stress-Test Resilience** | 8% Equity cushion (Rs 4.34 Cr) absorbs up to 5x losses; Senior suffers Rs 0.00 loss even at 8x | Senior tranche remains 100% protected under extreme macro stress, aided by the 3% Turbo Trigger. |

---

## End-to-End Pipeline Architecture

1. **Stage 0 (Data Audit):** Audited raw servicer extracts across four files, identifying duplicate reporting dates and cross-file balance discrepancies.
2. **Stage 1 (Star Schema Modeling):** Cleaned raw tables in Python, reconstructed the 12-month calendar timeline (Nov 2023 to Oct 2024), and exported an 8-table Star Schema (`dim_date`, `dim_loan`, `dim_servicer`, `dim_vintage`, `fact_loan_tape`, `fact_dpd_snapshot`, `fact_dynamic_loss`, `fact_static_pool`).
3. **Stage 2 (Credit Risk & IFRS 9 Engine):** Built loan-level IFRS 9 staging (Stage 1: 0-29 DPD, Stage 2: 30-89 DPD, Stage 3: 90+ DPD), PD x LGD x EAD provisioning, vintage loss curves by Months on Book, and a month-over-month delinquency roll-rate matrix.
4. **Stage 3 (Sequential Cash-Flow Waterfall):** Engineered a 12-month priority-of-payments model for an 80% Senior (8.25% p.a.) / 12% Mezzanine (10.50% p.a.) / 8% Equity structure with a 0.50% servicing fee and 3% cumulative net loss Turbo Trigger.
5. **Stage 4 (Stress Testing & Executive Visuals):** Simulated 1x to 8x loss multipliers and generated publication-grade risk and waterfall charts.
6. **Stages 5 & 6 (Interactive Streamlit Portal):** Deployed a 3-tab web application featuring:
   * **Investor Reporting:** Dynamic Servicer, Region, and Vehicle Type filters, live KPI cards, IFRS 9 concentration, vintage curves, dynamic roll-rate heatmap, and Top 10 highest-ECL accounts.
   * **Cash-Flow Waterfall:** 12-month baseline cash distribution, tranche paydown trajectory, and auditable monthly schedule.
   * **Risk Arena:** Live sliders for Loss Multiplier (1x to 10x), Turbo Trigger threshold (1% to 8%), Equity Cushion (4% to 15%), and a Turbo Trigger toggle with real-time tranche safety verdicts.

---

## Repository Structure

```text
securitisation-risk-analytics/
├── .streamlit/
│   └── config.toml                 # Custom institutional navy theme
├── charts/                         # Saved high-resolution executive charts
├── cleaned_data/                   # 8-table Star Schema CSVs (Single Source of Truth)
├── app.py                          # Multi-tab Streamlit Investor & Risk Arena portal
├── requirements.txt                # Python dependencies for deployment
├── stage0.ipynb                    # Raw data audit
├── stage1_data_cleaning.ipynb      # Cleaning & Star Schema engineering
├── stage2_portfolio_analysis.ipynb # IFRS 9 ECL, vintage curves & roll-rate matrix
├── stage3_waterfall_model.ipynb    # Sequential waterfall & stress-testing engine
└── stage4_visuals.ipynb            # Executive chart generation