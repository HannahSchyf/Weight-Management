from datetime import date
import streamlit as st
from utils import (
    MULTIPLIERS,
    calculate_daily_metrics,
    calculate_body_metrics,
    get_current_week_insights,
    get_latest_defaults,
    get_progress_summary,
    get_weekly_aggregated_df,
    load_log,
    upsert_daily_entry,
    build_weight_vs_goal_chart,
    build_deficit_scatter_chart,
    get_progress_summary
)

st.set_page_config(
    page_title="Daily Weight & Goal Tracker",
    page_icon="⚖️",
    layout="centered"
)

st.title("⚖️ Daily Weight & Goal Tracker")

df_log = load_log()
defaults = get_latest_defaults(df_log)

tab_log, tab_progress = st.tabs(["Log & Insights", "Trends & Charts"])

df_log = load_log()
defaults = get_latest_defaults(df_log)
summary = get_progress_summary(df_log) if not df_log.empty else None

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

    body_metrics = calculate_body_metrics(
        sex=sex,
        weight_kg=defaults["weight"],
        height_cm=height_cm,
        age=age,
        activity_label=activity_label
    )

    p1, p2, p3 = st.columns(3)
    p1.metric("BMR", f"{body_metrics['bmr']:,.0f} kcal")
    p2.metric("Baseline TDEE", f"{body_metrics['tdee']:,.0f} kcal")
    p3.metric("BMI", f"{body_metrics['bmi']:.1f}")

    bmi_msg = f"**BMI:** {body_metrics['bmi_category']} ({body_metrics['bmi']:.1f})"
    if body_metrics["bmi_status"] == "info":
        st.info(bmi_msg)
    elif body_metrics["bmi_status"] == "success":
        st.success(bmi_msg)
    elif body_metrics["bmi_status"] == "warning":
        st.warning(bmi_msg)
    else:
        st.error(bmi_msg)

    st.divider()

    st.subheader("Today's Numbers")
    entry_date = st.date_input("Entry Date", value=date.today())

    w_col1, w_col2 = st.columns(2)
    with w_col1:
        current_weight = st.number_input("Weight (kg)", min_value=30.0, max_value=300.0, value=defaults["weight"], step=0.1)
    with w_col2:
        goal_weight = st.number_input("Goal Weight (kg)", min_value=30.0, max_value=300.0, value=defaults["goal"], step=0.1)

    daily_calories = st.number_input("Calories Eaten Today (kcal)", min_value=0, max_value=15000, value=defaults["intake"], step=25)

    a_col1, a_col2 = st.columns(2)
    with a_col1:
        daily_exercise = st.number_input("Exercise Burn Today (kcal)", min_value=0, max_value=10000, value=defaults["exercise"], step=25)
    with a_col2:
        daily_steps = st.number_input("Extra Steps Today", min_value=0, max_value=100000, value=defaults["steps"], step=250)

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

    # --- TODAY'S SNAPSHOT ---
    st.divider()
    st.subheader("Today's Breakdown")

    d1, d2, d3 = st.columns(3)
    d1.metric("Daily Intake", f"{daily_calories:,.0f} kcal")
    d2.metric("Total Daily Burn", f"{daily_res['total_daily_burn']:,.0f} kcal")
    d3.metric("Net Daily Deficit", f"{daily_res['daily_deficit']:+,.0f} kcal")

    # --- CURRENT WEEK INSIGHTS (MONDAY TO ENTRY DATE) ---
    st.divider()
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
        }
    )

    proj_change = wk["projected_weekly_change"]
    if wk["projected_weekly_deficit"] > 0:
        st.success(f"**Weekly Pace:** -{proj_change:.2f} kg/week  |  **Projected Weekly Deficit:** {wk['projected_weekly_deficit']:,.0f} kcal")
    elif wk["projected_weekly_deficit"] < 0:
        st.warning(f"**Weekly Pace:** +{abs(proj_change):.2f} kg/week  |  **Projected Weekly Surplus:** {abs(wk['projected_weekly_deficit']):,.0f} kcal")
    else:
        st.info("**Weekly Pace:** 0.00 kg/week (Maintenance)")

    diff = wk["diff"]
    if abs(diff) < 0.05:
        st.balloons()
        st.success("🎉 Your weekly average weight is right at your goal!")
    elif diff > 0:
        if wk["weeks_to_goal"] is None:
            st.error(f"You have **{diff:.1f} kg** to lose, but your current weekly average will not produce weight loss.")
        else:
            st.info(f"🎯 **{diff:.1f} kg** to lose → At this week's pace, estimated **{wk['weeks_to_goal']:.1f} weeks** (~{wk['months_to_goal']:.1f} months) to goal.")
    else:
        to_gain = abs(diff)
        if wk["weeks_to_goal"] is None:
            st.error(f"You have **{to_gain:.1f} kg** to gain, but your current weekly average will not produce weight gain.")
        else:
            st.info(f"🎯 **{to_gain:.1f} kg** to gain → At this week's pace, estimated **{wk['weeks_to_goal']:.1f} weeks** (~{wk['months_to_goal']:.1f} months) to goal.")

    with st.expander("Current Week Insights", expanded=False):
        st.caption(f"Live averages from Monday through **{entry_date.strftime('%A, %b %d')}** ({wk['days_logged']} day{'s' if wk['days_logged'] != 1 else ''} included).")

        w1, w2, w3 = st.columns(3)
        w1.metric("Avg. Weight", f"{wk['avg_weight']:.2f} kg")
        w2.metric("Avg. Daily Calories", f"{wk['avg_calories']:,.0f} kcal")
        w3.metric("Avg. Daily Deficit", f"{wk['avg_deficit']:+,.0f} kcal")

        w4, w5, w6 = st.columns(3)
        w4.metric("Week Exercise Total", f"{wk['total_exercise']:,.0f} kcal")
        w5.metric("Week Extra Steps", f"{wk['total_steps']:,.0f}")
        w6.metric("Days Tracked", f"{wk['days_logged']} / 7")

        # --- THEORETICAL VS. ACTUAL WEIGHT BANNER ---
        st.divider()
        exp_w = summary["expected_weight"]
        act_w = summary["latest_weight"]
        var_w = summary["scale_variance"]

        banner_text = (
            f"**Cumulative Deficit Check (from {summary['first_weight']:.1f} kg start):** "
            f"Expected Weight: **{exp_w:.2f} kg** ({summary['expected_loss_kg']:+.2f} kg net deficit)  |  "
            f"Actual Scale Weight: **{act_w:.2f} kg** ({var_w:+.2f} kg difference)"
        )

        if abs(var_w) <= 0.5:
            st.success(f"✅ {banner_text} — Tracking closely with your logged calorie math!")
        elif var_w < -0.5:
            st.info(f"📉 {banner_text} — Scale is **{abs(var_w):.2f} kg lower** than predicted by your deficits.")
        else:
            st.warning(f"💧 {banner_text} — Scale is **{var_w:.2f} kg higher** than predicted (often normal water retention, sodium, or unlogged snacks).")

    # --- SAVE BUTTON ---
    st.divider()
    if st.button(f"☁️ Save {entry_date.strftime('%b %d')} to Google Sheets", type="primary", use_container_width=True):
        with st.spinner("Saving to Google Sheets..."):
            upsert_daily_entry(
                entry_date=entry_date,
                weight_kg=current_weight,
                goal_kg=goal_weight,
                daily_calories=daily_calories,
                daily_exercise=daily_exercise,
                daily_steps=daily_steps,
                results=daily_res
            )
        st.toast(f"Saved entry for {entry_date}!", icon="✅")
        st.rerun()
if summary is not None:
        st.divider()
        exp_w = summary["expected_weight"]
        act_w = summary["latest_weight"]
        var_w = summary["scale_variance"]

        banner_text = (
            f"**Cumulative Deficit Check (from {summary['first_weight']:.1f} kg start):** "
            f"Expected Weight: **{exp_w:.2f} kg** ({summary['expected_loss_kg']:+.2f} kg net deficit)  |  "
            f"Actual Scale Weight: **{act_w:.2f} kg** ({var_w:+.2f} kg difference)"
        )

        if abs(var_w) <= 0.5:
            st.success(f"✅ {banner_text} — Tracking closely with your logged calorie math!")
        elif var_w < -0.5:
            st.info(f"📉 {banner_text} — Scale is **{abs(var_w):.2f} kg lower** than predicted by your deficits.")
        else:
            st.warning(f"💧 {banner_text} — Scale is **{var_w:.2f} kg higher** than predicted (often normal water retention, sodium, or unlogged snacks).")


# ==========================================
# TAB 2: DAILY & WEEKLY PLOTS
# ==========================================
with tab_progress:
    if df_log.empty:
        st.info("Your Google Sheet is empty. Save your first day in the **Daily Log & Week Insights** tab to see charts.")
    else:
        summary = get_progress_summary(df_log)

        k1, k2, k3 = st.columns(3)
        k1.metric("Latest Weight", f"{summary['latest_weight']:.1f} kg", f"{summary['total_change']:+.1f} kg total", delta_color="inverse")
        k2.metric("Remaining to Goal", f"{summary['remaining']:.1f} kg")
        k3.metric("Total Days Logged", f"{summary['days_logged']}")

        view_mode = st.radio(
            "Chart View",
            ["Daily Plots", "Weekly Averages & Totals (Mon–Sun)"],
            horizontal=True
        )

        if view_mode == "Daily Plots":
            daily_df = df_log.copy()
            daily_df["Estimated Daily Loss (kg)"] = daily_df["Daily Deficit (kcal)"] / 7716.0

            st.markdown("#### Daily Weight vs. Goal (kg)")
            st.caption("Blue dots = logged daily weight; dashed green line = goal weight.")
            st.altair_chart(
                build_weight_vs_goal_chart(daily_df, "Date", "Weight (kg)", "Goal (kg)"),
                use_container_width=True
            )

            st.markdown("#### Estimated Daily Weight Loss / Gain (kg)")
            st.caption("Above 0 = estimated weight loss (kg); below 0 = estimated weight gain (kg).")
            st.altair_chart(
                build_deficit_scatter_chart(
                    daily_df,
                    x_col="Date",
                    value_col="Estimated Daily Loss (kg)",
                    y_title="Estimated Daily Loss (kg)",
                    val_format="+.3f"
                ),
                use_container_width=True
            )

            st.markdown("#### Daily Calories Eaten vs. Exercise Burn (kcal)")
            st.bar_chart(daily_df.set_index("Date")[["Calories Eaten (kcal)", "Exercise Burn (kcal)"]])

        else:
            weekly_df = get_weekly_aggregated_df(df_log).reset_index()

            st.markdown("#### Weekly Average Weight vs. Goal (kg)")
            st.caption("Blue dots = weekly average weight; dashed green line = goal weight.")
            st.altair_chart(
                build_weight_vs_goal_chart(weekly_df, "Week Starting", "Avg Weight (kg)", "Goal (kg)"),
                use_container_width=True
            )

            st.markdown("#### Estimated Weekly Weight Loss / Gain (kg)")
            st.caption("Above 0 = estimated weight loss (kg); below 0 = estimated weight gain (kg).")
            st.altair_chart(
                build_deficit_scatter_chart(
                    weekly_df,
                    x_col="Week Starting",
                    value_col="Estimated Weekly Loss (kg)",
                    y_title="Estimated Weekly Loss (kg)",
                    val_format="+.2f"
                ),
                use_container_width=True
            )

            st.markdown("#### Avg. Daily Calorie Intake (kcal)")
            st.bar_chart(weekly_df.set_index("Week Starting")[["Avg Daily Intake (kcal)"]])

            st.markdown("#### Weekly Summary Table")
            display_wk = weekly_df.copy()
            display_wk["Week Starting"] = display_wk["Week Starting"].dt.strftime("%Y-%m-%d")
            st.dataframe(display_wk.round(2), use_container_width=True, hide_index=True)

        # --- EDITABLE DAILY LOG ---
        st.divider()
        with st.expander("Daily Google Sheet History", expanded=False):
            st.caption("Edit any day's numbers or delete rows directly, then tap **Sync Changes to Sheet**.")
            display_df = df_log.copy()
            display_df["Date"] = display_df["Date"].dt.strftime("%Y-%m-%d")

            edited_df = st.data_editor(
                display_df,
                num_rows="dynamic",
                use_container_width=True,
                key="gsheet_editor"
            )

            if st.button("🔄 Sync Changes to Sheet"):
                with st.spinner("Updating Google Sheet..."):
                    save_log(edited_df)
                st.success("Google Sheet updated!")
                st.rerun()