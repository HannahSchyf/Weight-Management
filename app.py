from datetime import date, timedelta
import streamlit as st
import pandas as pd
import streamlit.components.v1 as components
from utils import (
    MULTIPLIERS,
    calculate_daily_metrics,
    calculate_body_metrics,
    get_current_week_insights,
    get_latest_defaults,
    get_progress_summary,
    get_weekly_aggregated_df,
    load_log,
    save_log,
    upsert_daily_entry,
    build_weight_vs_goal_chart,
    build_deficit_scatter_chart,
    aggregate_monthly,
    build_weight_projection_chart,
)

st.set_page_config(
    page_title="Daily Weight & Goal Tracker",
    page_icon="⚖️",
    layout="centered"
)

def show_scrollable_chart(chart, height=200):
    html = f"""
    <style>
      body {{
        margin: 0;
        padding: 0;
        background: transparent;
      }}
      .scroll-wrap {{
        width: 100%;
        overflow-x: scroll;
        overflow-y: hidden;
        -webkit-overflow-scrolling: touch;
        padding-bottom: 8px;
      }}
      .scroll-wrap::-webkit-scrollbar {{
        height: 10px;
      }}
      .scroll-wrap::-webkit-scrollbar-track {{
        background: #f0f2f6;
        border-radius: 5px;
      }}
      .scroll-wrap::-webkit-scrollbar-thumb {{
        background: #9aa4b2;
        border-radius: 5px;
      }}
    </style>
    <div class="scroll-wrap">
      {chart.to_html()}
    </div>
    """
    components.html(html, height=height, scrolling=False)

# st.markdown(
#     """
#     <style>
#     /* Keep vertical page scrolling smooth over charts */
#     .vega-embed, .vega-embed canvas, .vega-embed svg {
#         touch-action: pan-x pan-y !important;
#     }

#     /* Always-visible horizontal scrollbar under every Altair chart */
#     div[data-testid="stVegaLiteChart"] {
#         overflow-x: scroll !important;
#         overflow-y: hidden !important;
#         -webkit-overflow-scrolling: touch;
#         padding-bottom: 10px;
#     }

#     /* Style the scrollbar so it stays visible */
#     div[data-testid="stVegaLiteChart"]::-webkit-scrollbar {
#         height: 10px;
#         -webkit-appearance: none;
#     }
#     div[data-testid="stVegaLiteChart"]::-webkit-scrollbar-track {
#         background: #f0f2f6;
#         border-radius: 5px;
#     }
#     div[data-testid="stVegaLiteChart"]::-webkit-scrollbar-thumb {
#         background: #9aa4b2;
#         border-radius: 5px;
#     }
#     </style>
#     """,
#     unsafe_allow_html=True,
# )

st.title("⚖️ Daily Weight & Goal Tracker")

df_log = load_log()
defaults = get_latest_defaults(df_log)
summary = get_progress_summary(df_log) if not df_log.empty else None

tab_log, tab_progress = st.tabs(["Log & Insights", "Trends & Charts"])

# ==========================================
# TAB 1: DAILY ENTRY & CURRENT WEEK INSIGHTS
# ==========================================
with tab_log:
    with st.expander("Body Profile", expanded=False):
        col1, col2 = st.columns(2)
        with col1:
            sex = st.selectbox("Biological Sex", ["Female", "Male"])
            height_cm = st.number_input("Height (cm)", min_value=100.0, max_value=250.0, value=158.0, step=0.5)
        with col2:
            age = st.number_input("Age (years)", min_value=10, max_value=110, value=28, step=1)
            activity_label = st.selectbox(
                "Baseline Activity (Outside of dedicated exercise)",
                list(MULTIPLIERS.keys())
            )
        st.caption("Keep Baseline Activity on **Sedentary** if you have a desk job so your logged exercise and extra steps below aren't double-counted.")

    d_col1, d_col2 = st.columns(2)
    with d_col1:
        entry_date = st.date_input("Entry Date", value=date.today())
    with d_col2:
        goal_date = st.date_input(
            "Target Goal Date",
            value=defaults["goal_date"]
        )

    goal_weight = st.number_input("Goal Weight (kg)", min_value=30.0, max_value=300.0, value=defaults["goal"], step=0.1)

    st.subheader("Today's Numbers")

    t_col1, t_col2 = st.columns(2)
    with t_col1:
        current_weight = st.number_input("Weight (kg)", min_value=30.0, max_value=300.0, value=defaults["weight"], step=0.1)
    with t_col2:
        daily_calories = st.number_input("Calories Eaten Today (kcal)", min_value=0, max_value=15000, value=defaults["intake"], step=5000)

    a_col1, a_col2 = st.columns(2)
    with a_col1:
        daily_exercise = st.number_input("Exercise Burn Today (kcal)", min_value=0, max_value=10000, value=defaults["exercise"], step=100)
    with a_col2:
        daily_steps = st.number_input("Extra Steps Today", min_value=0, max_value=100000, value=defaults["steps"], step=500)

    body_metrics = calculate_body_metrics(
        sex=sex,
        weight_kg=current_weight,
        height_cm=height_cm,
        age=age,
        activity_label=activity_label
    )

    p1, p2, p3 = st.columns(3)
    p1.metric("BMR", f"{body_metrics['bmr']:,.0f} kcal")
    p2.metric("Baseline TDEE", f"{body_metrics['tdee']:,.0f} kcal")
    p3.metric("BMI", f"{body_metrics['bmi']:.1f}")

    bmi_msg = f"**BMI:** {body_metrics['bmi_category']} ({body_metrics['bmi']:.1f})"
    if body_metrics["bmi"] < 18.5:
        bmi_msg += f" · Min healthy weight: **{body_metrics['min_healthy_weight']:.1f} kg**"
    elif body_metrics["bmi"] >= 25.0:
        bmi_msg += f" · Max healthy weight: **{body_metrics['max_healthy_weight']:.1f} kg**"

    if body_metrics["bmi_status"] == "info":
        st.info(bmi_msg)
    elif body_metrics["bmi_status"] == "success":
        st.success(bmi_msg)
    elif body_metrics["bmi_status"] == "warning":
        st.warning(bmi_msg)
    else:
        st.error(bmi_msg)

    daily_res = calculate_daily_metrics(
        sex=sex,
        weight_kg=current_weight,
        goal_kg=goal_weight,
        height_cm=height_cm,
        age=age,
        activity_label=activity_label,
        daily_calories=daily_calories,
        daily_exercise=daily_exercise,
        daily_steps=daily_steps
    )

    in_maintenance = abs(current_weight - goal_weight) <= 0.5

    # --- TODAY'S SNAPSHOT ---
    if in_maintenance:
        cals_remaining = daily_res["total_daily_burn"] - daily_calories
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("Daily Intake", f"{daily_calories:,.0f} kcal")
        d2.metric("Total Daily Burn", f"{daily_res['total_daily_burn']:,.0f} kcal")
        d3.metric("Net Daily Deficit", f"{daily_res['daily_deficit']:+,.0f} kcal")
        d4.metric(
            "Calories Still to Eat",
            f"{max(0.0, cals_remaining):,.0f} kcal",
            delta="Maintenance hit!" if cals_remaining <= 0 else None,
            delta_color="normal",
        )
        with st.container(border=True):
            st.markdown(f"#### Maintenance Mode — You've reached your goal weight.")
    else:
        d1, d2, d3 = st.columns(3)
        d1.metric("Daily Intake", f"{daily_calories:,.0f} kcal")
        d2.metric("Total Daily Burn", f"{daily_res['total_daily_burn']:,.0f} kcal")
        d3.metric("Net Daily Deficit", f"{daily_res['daily_deficit']:+,.0f} kcal")

    # --- CURRENT WEEK INSIGHTS (MONDAY TO ENTRY DATE) ---
    wk = get_current_week_insights(
        df_log=df_log,
        target_date=entry_date,
        current_entry={
            "weight_kg": current_weight,
            "goal_kg": goal_weight,
            "daily_calories": daily_calories,
            "daily_exercise": daily_exercise,
            "daily_steps": daily_steps,
            "daily_deficit": daily_res["daily_deficit"]
        },
        goal_date=goal_date
    )

# --- GOAL DATE PACE & WEEKLY DEFICIT ALIGNMENT ---
    if not in_maintenance:
        gt = wk["goal_timeline"]
        diff = wk["diff"]

        st.divider()
        if gt is not None and not gt.get("expired"):
            days_left_wk = gt["days_left_in_week"]
            rem_wk_kcal = gt["rem_week_deficit_needed"]
            rem_day_kcal = gt["rem_week_daily_needed"]

            r1, r2, r3 = st.columns(3)
            r1.metric(
                "Deficit So Far This Week",
                f"{gt['week_deficit_so_far']:,.0f} kcal",
                delta=f"{wk['days_logged']} of 7 days logged",
                delta_color="off",
            )
            r2.metric(
                "Still to Burn This Week",
                f"{max(0.0, rem_wk_kcal):,.0f} kcal",
                delta="Weekly target hit!" if rem_wk_kcal <= 0 else f"{days_left_wk} day{'s' if days_left_wk != 1 else ''} left in week",
                delta_color="normal" if rem_wk_kcal <= 0 else "off",
            )
            r3.metric(
                "Remaining Daily Deficit Needed",
                f"{max(0.0, rem_day_kcal):,.0f} kcal/day" if days_left_wk > 0 else "Last day of week",
                delta=f"vs {gt['req_daily_deficit']:,.0f} kcal/day baseline" if days_left_wk > 0 else f"{rem_wk_kcal:+,.0f} kcal vs target",
                delta_color="off" if days_left_wk > 0 else ("normal" if rem_wk_kcal <= 0 else "inverse"),
            )

        if gt is not None and gt.get("expired"):
            with st.container(border=True):
                st.markdown(f"### Target goal date has passed, with **{abs(diff):.1f} kg** remaining.")
        elif gt is not None:
            on_track = gt["on_time"]
            with st.container(border=True):
                if current_weight < goal_weight - 0.5:
                    st.markdown(f"#### Below Goal Weight")
                elif gt["projected_finish_date"] is None:
                    st.markdown("#### ⚠️ Behind Schedule · Not currently trending down")
                elif on_track:
                    finish_str = gt["projected_finish_date"].strftime("%b %d, %Y")
                    st.markdown(f"#### On Track · Expected to reach target on {finish_str}")
                else:
                    finish_str = gt["projected_finish_date"].strftime("%b %d, %Y")
                    st.markdown(f"#### ⚠️ Behind Schedule · Expected to reach target on {finish_str}")
            # with st.expander("See More", expanded=False):
            #     c1, c2, c3 = st.columns(3)
            #     c1.metric(
            #         "Current Weekly Deficit",
            #         f"{wk['projected_weekly_deficit']:,.0f} kcal",
            #         delta=f"Required: {gt['req_weekly_deficit']:,.0f} kcal/wk",
            #         delta_color="off",
            #     )
            #     c2.metric(
            #         "Weekly Shortfall" if gap_wk < 0 else "Weekly Buffer",
            #         f"{abs(gap_wk):,.0f} kcal/wk",
            #         delta=f"{gap_wk:+,.0f} kcal/wk",
            #         delta_color="normal",  # Negative = red, Positive = green
            #     )
            #     c3.metric(
            #         "Daily Adjustment Needed" if gap_day < 0 else "Daily Buffer",
            #         f"{abs(gap_day):,.0f} kcal/day",
            #         delta=f"{gap_day:+,.0f} kcal/day",
            #         delta_color="normal",  # Negative = red, Positive = green
            #     )


    # with st.expander("Current Week Insights", expanded=False):
    #     st.caption(f"Live averages from Monday through **{entry_date.strftime('%A, %b %d')}** ({wk['days_logged']} day{'s' if wk['days_logged'] != 1 else ''} included).")

    #     w1, w2, w3 = st.columns(3)
    #     w1.metric("Avg. Weight", f"{wk['avg_weight']:.2f} kg")
    #     w2.metric("Avg. Daily Calories", f"{wk['avg_calories']:,.0f} kcal")
    #     w3.metric("Avg. Daily Deficit", f"{wk['avg_deficit']:+,.0f} kcal")

    #     w4, w5, w6 = st.columns(3)
    #     w4.metric("Week Exercise Total", f"{wk['total_exercise']:,.0f} kcal")
    #     w5.metric("Week Extra Steps", f"{wk['total_steps']:,.0f}")
    #     w6.metric("Days Tracked", f"{wk['days_logged']} / 7")

    # --- THEORETICAL VS. ACTUAL WEIGHT METRICS ---
    if summary is not None:
        exp_w = summary["expected_weight"]
        act_w = summary["latest_weight"]
        var_w = summary["scale_variance"]

        m1, m2, m3 = st.columns(3)
        m1.metric("Expected Weight", f"{exp_w:.2f} kg", border=True)
        m2.metric("Actual Weight", f"{act_w:.2f} kg", border=True)
        m3.metric(
            "Difference",
            f"{var_w:+.2f} kg",
            delta="On track" if abs(var_w) <= 0.5 else ("Lower than expected" if var_w < 0 else "Higher than expected"),
            delta_color="normal" if abs(var_w) <= 0.5 else ("normal" if var_w < 0 else "inverse"),
            border=True
        )

    # --- SAVE BUTTON ---
    if st.button(f"☁️ Save {entry_date.strftime('%b %d')} to Google Sheets", type="primary", width="stretch"):
        with st.spinner("Saving to Google Sheets..."):
            upsert_daily_entry(
                entry_date=entry_date,
                weight_kg=current_weight,
                goal_kg=goal_weight,
                goal_date=goal_date,
                daily_calories=daily_calories,
                daily_exercise=daily_exercise,
                daily_steps=daily_steps,
                results=daily_res
            )
        st.toast(f"Saved entry for {entry_date}!", icon="✅")
        st.rerun()


# ==========================================
# TAB 2: DAILY & WEEKLY PLOTS
# ==========================================
with tab_progress:
    if summary is None:
        st.info("Your Google Sheet is empty. Save your first day in the **Log & Insights** tab to see charts.")
    else:
        k1, k2, k3 = st.columns(3)
        k1.metric("Latest Weight", f"{summary['latest_weight']:.1f} kg", f"{summary['total_change']:+.1f} kg total", delta_color="inverse")
        k2.metric("Remaining to Goal", f"{summary['remaining']:.1f} kg")
        k3.metric("Total Days Logged", f"{summary['days_logged']}")

        view_mode = st.radio(
            "Chart View",
            ["Daily", "Weekly", "Monthly"],
            horizontal=True
        )

        if view_mode == "Daily":
            daily_df = df_log.copy()
            daily_df["Estimated Daily Loss (kg)"] = daily_df["Daily Deficit (kcal)"] / 7716.0

            st.markdown("#### Daily Weight vs. Goal (kg)")
            st.caption("Blue dots = logged daily weight; solid green = current goal; dashed = previous goals.")
            show_scrollable_chart(
                build_weight_vs_goal_chart(daily_df, "Date", "Weight (kg)", "Goal (kg)"),
                height=260
            )

            st.markdown("#### Estimated Daily Weight Loss / Gain (kg)")
            st.caption("Above 0 = estimated weight loss (kg); below 0 = estimated weight gain (kg).")
            show_scrollable_chart(
                build_deficit_scatter_chart(
                    daily_df,
                    x_col="Date",
                    value_col="Estimated Daily Loss (kg)",
                    y_title="Estimated Daily Loss (kg)",
                    val_format="+.3f"
                ),
                height=260
            )

        elif view_mode == "Weekly":
            weekly_df = get_weekly_aggregated_df(df_log).reset_index()

            st.markdown("#### Weekly Average Weight vs. Goal (kg)")
            st.caption("Blue dots = weekly average weight; solid green = current goal; dashed = previous goals.")
            show_scrollable_chart(
                build_weight_vs_goal_chart(weekly_df, "Week Starting", "Avg Weight (kg)", "Goal (kg)"),
                height=260
            )

            st.markdown("#### Estimated Weekly Weight Loss / Gain (kg)")
            st.caption("Above 0 = estimated weight loss (kg); below 0 = estimated weight gain (kg).")
            show_scrollable_chart(
                build_deficit_scatter_chart(
                    weekly_df,
                    x_col="Week Starting",
                    value_col="Estimated Weekly Loss (kg)",
                    y_title="Estimated Weekly Loss (kg)",
                    val_format="+.2f"
                ),
                height=260
            )

            st.markdown("#### Weekly Summary Table")
            display_wk = weekly_df.copy()
            display_wk["Week Starting"] = display_wk["Week Starting"].dt.strftime("%Y-%m-%d")
            st.dataframe(display_wk.round(2), width="stretch", hide_index=True)

        else:
            monthly_df = aggregate_monthly(df_log)
            monthly_df["Estimated Monthly Loss (kg)"] = monthly_df["Daily Deficit (kcal)"] / 7716.0

            st.markdown("#### Monthly Average Weight vs. Goal (kg)")
            st.caption("Blue dots = monthly average weight; solid green = current goal; dashed = previous goals.")
            show_scrollable_chart(
                build_weight_vs_goal_chart(monthly_df, "Date", "Weight (kg)", "Goal (kg)"),
                height=260
            )

            st.markdown("#### Estimated Monthly Weight Loss / Gain (kg)")
            st.caption("Above 0 = estimated weight loss (kg); below 0 = estimated weight gain (kg).")
            show_scrollable_chart(
                build_deficit_scatter_chart(
                    monthly_df,
                    x_col="Date",
                    value_col="Estimated Monthly Loss (kg)",
                    y_title="Estimated Monthly Loss (kg)",
                    val_format="+.2f"
                ),
                height=260
            )

            st.markdown("#### Monthly Summary Table")
            display_mo = monthly_df.copy()
            display_mo["Date"] = display_mo["Date"].dt.strftime("%Y-%m")
            st.dataframe(display_mo.round(2), width="stretch", hide_index=True)

        # --- WEIGHT PROJECTION CHART (Always visible below the active view) ---
        st.divider()
        st.markdown("#### 30-Day Trend & Goal Projection")
        st.caption("Dashed orange = linear trend from the last 30 days; plateaus once within 0.5 kg of goal.")
        proj_chart = build_weight_projection_chart(df_log, "Date", "Weight (kg)", "Goal (kg)")
        if proj_chart is not None:
            show_scrollable_chart(proj_chart, height=280)
        else:
            st.info("Log at least 2 days to generate a weight projection.")

        # --- EDITABLE DAILY LOG ---
        st.divider()
        with st.expander("Daily Google Sheet History", expanded=False):
            st.caption("Edit any day's numbers or delete rows directly, then tap **Sync Changes to Sheet**.")
            display_df = df_log.copy()
            display_df.insert(1, "Day", display_df["Date"].dt.strftime("%a"))
            display_df["Date"] = display_df["Date"].dt.strftime("%Y-%m-%d")

            # Strip timestamps from the Goal Date column (adjust the name if your sheet uses a different header)
            for col in ["Goal Date", "Target Goal Date"]:
                if col in display_df.columns:
                    display_df[col] = pd.to_datetime(display_df[col], errors="coerce").dt.strftime("%Y-%m-%d")

            # Put columns in whatever order you want to SEE them here:
            preferred_order = [
                "Day",
                "Date",
                "Weight (kg)",
                "Calories Eaten (kcal)",
                "Exercise Burn (kcal)",
                "Daily Deficit (kcal)",
                "Goal (kg)",
            ]
            # Keep any other columns at the end automatically
            remaining_cols = [c for c in display_df.columns if c not in preferred_order]
            final_order = [c for c in preferred_order if c in display_df.columns] + remaining_cols

            edited_df = st.data_editor(
                display_df[final_order],
                num_rows="dynamic",
                width="stretch",
                disabled=["Day"],
                key="gsheet_editor"
            )

            if st.button("🔄 Sync Changes to Sheet"):
                with st.spinner("Updating Google Sheet..."):
                    # Restore the original Google Sheet column order before saving
                    save_log(edited_df.drop(columns=["Day"])[df_log.columns])
                st.success("Google Sheet updated!")
                st.rerun()