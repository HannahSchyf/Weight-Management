from datetime import date, timedelta
import pandas as pd
import streamlit as st
import altair as alt
from streamlit_gsheets import GSheetsConnection

KCAL_PER_KG = 7716.0

COLUMNS = [
    "Date",
    "Weight (kg)",
    "Goal (kg)",
    "Goal Date",
    "BMR",
    "TDEE",
    "Calories Eaten (kcal)",
    "Exercise Burn (kcal)",
    "Extra Steps",
    "Daily Deficit (kcal)",
    "Est. Daily Change (kg)"
]

MULTIPLIERS = {
    "Sedentary (Desk job, mostly sitting ~4,000 steps/day)": 1.2,
    "Lightly Active (Light walking/standing during the day)": 1.375,
    "Moderately Active (On your feet most of the day)": 1.55,
    "Very Active (Physically demanding daily job)": 1.725,
    "Extra Active (Heavy physical labor)": 1.9
}


def get_connection() -> GSheetsConnection:
    return st.connection("gsheets", type=GSheetsConnection)


def load_log() -> pd.DataFrame:
    """Fetches and cleans the daily weight log from Google Sheets."""
    conn = get_connection()
    df = conn.read(ttl=0)
    if df is None or df.empty:
        return pd.DataFrame(columns=COLUMNS)

    df = df.dropna(how="all")
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None

    numeric_cols = [c for c in COLUMNS if c not in ("Date", "Goal Date")]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["Date"] = pd.to_datetime(df["Date"])
    df["Goal Date"] = pd.to_datetime(df["Goal Date"])
    return df[COLUMNS].sort_values("Date").reset_index(drop=True)


def save_log(df: pd.DataFrame):
    """Overwrites the Google Sheet with the updated DataFrame."""
    conn = get_connection()
    export_df = df.copy()
    export_df["Date"] = pd.to_datetime(export_df["Date"]).dt.strftime("%Y-%m-%d")
    export_df["Goal Date"] = pd.to_datetime(export_df["Goal Date"]).dt.strftime("%Y-%m-%d")
    conn.update(data=export_df[COLUMNS])


def upsert_daily_entry(
    entry_date: date,
    weight_kg: float,
    goal_kg: float,
    goal_date: date,
    daily_calories: int,
    daily_exercise: int,
    daily_steps: int,
    results: dict
):
    """Adds a new daily entry or overwrites the existing row if the Date already exists."""
    df = load_log()
    date_str = str(entry_date)

    new_row = pd.DataFrame([{
        "Date": pd.to_datetime(date_str),
        "Weight (kg)": round(weight_kg, 2),
        "Goal (kg)": round(goal_kg, 2),
        "Goal Date": str(goal_date),
        "BMR": round(results["bmr"]),
        "TDEE": round(results["tdee"]),
        "Calories Eaten (kcal)": daily_calories,
        "Exercise Burn (kcal)": daily_exercise,
        "Extra Steps": daily_steps,
        "Daily Deficit (kcal)": round(results["daily_deficit"]),
        "Est. Daily Change (kg)": round(-results["daily_weight_change"], 3)
    }])

    if not df.empty:
        df = df[df["Date"].dt.strftime("%Y-%m-%d") != date_str]

    df = pd.concat([df, new_row], ignore_index=True)
    df = df.sort_values("Date").reset_index(drop=True)
    save_log(df)


def get_latest_defaults(df_log: pd.DataFrame) -> dict:
    """Extracts the most recent row values to pre-fill UI inputs."""
    defaults = {
        "weight": 70.0,
        "goal": 60.0,
        "goal_date": date.today() + timedelta(weeks=12),
        "intake": 1500,
        "exercise": 250,
        "steps": 5000
    }
    if df_log.empty:
        return defaults

    latest = df_log.iloc[-1]
    parsed_goal_date = pd.to_datetime(latest.get("Goal Date"), errors="coerce")

    return {
        "weight": float(latest["Weight (kg)"]) if pd.notna(latest["Weight (kg)"]) else defaults["weight"],
        "goal": float(latest["Goal (kg)"]) if pd.notna(latest["Goal (kg)"]) else defaults["goal"],
        "goal_date": parsed_goal_date.date() if pd.notna(parsed_goal_date) else defaults["goal_date"],
        "intake": int(latest["Calories Eaten (kcal)"]) if pd.notna(latest["Calories Eaten (kcal)"]) else defaults["intake"],
        "exercise": int(latest["Exercise Burn (kcal)"]) if pd.notna(latest["Exercise Burn (kcal)"]) else defaults["exercise"],
        "steps": int(latest["Extra Steps"]) if pd.notna(latest["Extra Steps"]) else defaults["steps"]
    }


def calculate_body_metrics(
    sex: str,
    weight_kg: float,
    height_cm: float,
    age: int,
    activity_label: str
) -> dict:
    """Calculates BMR, baseline TDEE, and BMI with category."""
    if sex == "Male":
        bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + 5
    else:
        bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) - 161

    tdee = bmr * MULTIPLIERS[activity_label]
    height_m = height_cm / 100.0
    bmi = weight_kg / (height_m ** 2)

    if bmi < 18.5:
        bmi_category = "Underweight"
        bmi_status = "info"      # Blue banner
    elif bmi < 25.0:
        bmi_category = "Normal weight"
        bmi_status = "success"   # Green banner
    elif bmi < 30.0:
        bmi_category = "Overweight"
        bmi_status = "warning"   # Yellow/Orange banner
    else:
        bmi_category = "Obesity"
        bmi_status = "error"     # Red banner

    return {
        "bmr": bmr,
        "tdee": tdee,
        "bmi": bmi,
        "bmi_category": bmi_category,
        "bmi_status": bmi_status
    }


def calculate_daily_metrics(
    sex: str,
    weight_kg: float,
    goal_kg: float,
    height_cm: float,
    age: int,
    activity_label: str,
    daily_calories: int,
    daily_exercise: int,
    daily_steps: int
) -> dict:
    """Calculates daily BMR, TDEE, step burn, net deficit, and weight change."""
    if sex == "Male":
        bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + 5
    else:
        bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) - 161

    tdee = bmr * MULTIPLIERS[activity_label]
    steps_burn = daily_steps * (weight_kg * 0.00057)

    total_daily_burn = tdee + daily_exercise + steps_burn
    daily_deficit = total_daily_burn - daily_calories
    daily_weight_change = daily_deficit / KCAL_PER_KG  # Positive = weight lost

    return {
        "bmr": bmr,
        "tdee": tdee,
        "steps_burn": steps_burn,
        "total_daily_burn": total_daily_burn,
        "daily_deficit": daily_deficit,
        "daily_weight_change": daily_weight_change,
        "diff": weight_kg - goal_kg
    }


def get_current_week_insights(
    df_log: pd.DataFrame,
    target_date: date,
    current_entry: dict,
    goal_date: date | None = None
) -> dict:
    """
    Computes week-to-date insights from the Monday of target_date's week up through target_date,
    combining saved entries with the live unsaved values for target_date, plus goal-date alignment.
    """
    monday = target_date - timedelta(days=target_date.weekday())
    monday_ts = pd.to_datetime(monday)
    target_ts = pd.to_datetime(target_date)

    if not df_log.empty:
        week_df = df_log[
            (df_log["Date"] >= monday_ts) &
            (df_log["Date"] < target_ts)
        ].copy()
    else:
        week_df = pd.DataFrame(columns=COLUMNS)

    live_row = pd.DataFrame([{
        "Date": target_ts,
        "Weight (kg)": current_entry["weight_kg"],
        "Goal (kg)": current_entry["goal_kg"],
        "Calories Eaten (kcal)": current_entry["daily_calories"],
        "Exercise Burn (kcal)": current_entry["daily_exercise"],
        "Extra Steps": current_entry["daily_steps"],
        "Daily Deficit (kcal)": current_entry["daily_deficit"]
    }])

    combined = pd.concat([week_df, live_row], ignore_index=True).sort_values("Date")

    days_logged = len(combined)
    avg_weight = float(combined["Weight (kg)"].mean())
    avg_calories = float(combined["Calories Eaten (kcal)"].mean())
    avg_deficit = float(combined["Daily Deficit (kcal)"].mean())
    avg_deficit = float(combined["Daily Deficit (kcal)"].mean())
    week_deficit_so_far = float(combined["Daily Deficit (kcal)"].sum())
    total_exercise = float(combined["Exercise Burn (kcal)"].sum())
    total_steps = float(combined["Extra Steps"].sum())

    # Projected 7-day weekly change if the Monday-to-date daily average continues
    projected_weekly_deficit = avg_deficit * 7.0
    projected_weekly_change = projected_weekly_deficit / KCAL_PER_KG  # Positive = loss

    # Remaining weight calculated from today's entered weight (not weekly average)
    today_weight = float(current_entry["weight_kg"])
    goal_weight = float(current_entry["goal_kg"])
    diff = today_weight - goal_weight  # Positive = kg to lose, negative = kg to gain

    weeks_to_goal = None
    months_to_goal = None
    projected_finish_date = None
    if diff > 0 and projected_weekly_change > 0.001:
        weeks_to_goal = diff / projected_weekly_change
        months_to_goal = weeks_to_goal / 4.345
        projected_finish_date = target_date + timedelta(days=round(weeks_to_goal * 7))
    elif diff < 0 and projected_weekly_change < -0.001:
        weeks_to_goal = abs(diff) / abs(projected_weekly_change)
        months_to_goal = weeks_to_goal / 4.345
        projected_finish_date = target_date + timedelta(days=round(weeks_to_goal * 7))
    elif abs(diff) < 0.05:
        weeks_to_goal = 0.0
        months_to_goal = 0.0
        projected_finish_date = target_date

    # --- GOAL DATE ALIGNMENT CALCULATIONS ---
    goal_timeline = None
    if goal_date is not None:
        days_remaining = (goal_date - target_date).days
        if days_remaining > 0:
            weeks_remaining = days_remaining / 7.0
            total_kcal_needed = diff * KCAL_PER_KG
            req_daily_deficit = total_kcal_needed / days_remaining
            req_weekly_deficit = req_daily_deficit * 7.0
            req_weekly_kg = diff / weeks_remaining

            weekly_deficit_gap = projected_weekly_deficit - req_weekly_deficit
            daily_deficit_gap = avg_deficit - req_daily_deficit
            on_time = (
                projected_finish_date is not None
                and projected_finish_date <= goal_date
            )

            # Remaining calories needed for the rest of the current Mon–Sun week
            days_left_in_week = 6 - target_date.weekday()  # 0 on Sunday, 6 on Monday
            rem_week_deficit_needed = req_weekly_deficit - week_deficit_so_far
            rem_week_daily_needed = (
                rem_week_deficit_needed / days_left_in_week
                if days_left_in_week > 0
                else 0.0
            )

            goal_timeline = {
                "goal_date": goal_date,
                "days_remaining": days_remaining,
                "weeks_remaining": weeks_remaining,
                "req_daily_deficit": req_daily_deficit,
                "req_weekly_deficit": req_weekly_deficit,
                "req_weekly_kg": req_weekly_kg,
                "weekly_deficit_gap": weekly_deficit_gap,
                "daily_deficit_gap": daily_deficit_gap,
                "week_deficit_so_far": week_deficit_so_far,
                "days_left_in_week": days_left_in_week,
                "rem_week_deficit_needed": rem_week_deficit_needed,
                "rem_week_daily_needed": rem_week_daily_needed,
                "projected_finish_date": projected_finish_date,
                "on_time": on_time,
            }
        else:
            goal_timeline = {
                "goal_date": goal_date,
                "days_remaining": days_remaining,
                "expired": True,
            }

    return {
        "monday": monday,
        "target_date": target_date,
        "days_logged": days_logged,
        "avg_weight": avg_weight,
        "avg_calories": avg_calories,
        "avg_deficit": avg_deficit,
        "week_deficit_so_far": week_deficit_so_far,
        "total_exercise": total_exercise,
        "total_steps": total_steps,
        "projected_weekly_deficit": projected_weekly_deficit,
        "projected_weekly_change": projected_weekly_change,
        "diff": diff,
        "weeks_to_goal": weeks_to_goal,
        "months_to_goal": months_to_goal,
        "projected_finish_date": projected_finish_date,
        "goal_timeline": goal_timeline,
    }


def get_weekly_aggregated_df(df_log: pd.DataFrame) -> pd.DataFrame:
    """Groups daily logs into Monday-starting weeks for weekly progress plots."""
    df = df_log.copy()
    df["Week Starting"] = df["Date"] - pd.to_timedelta(df["Date"].dt.weekday, unit="D")

    weekly = (
        df.groupby("Week Starting", as_index=True)
        .agg(
            **{
                "Avg Weight (kg)": ("Weight (kg)", "mean"),
                "Goal (kg)": ("Goal (kg)", "last"),
                "Avg Daily Intake (kcal)": ("Calories Eaten (kcal)", "mean"),
                "Total Weekly Deficit (kcal)": ("Daily Deficit (kcal)", "sum"),
                "Total Exercise Burn (kcal)": ("Exercise Burn (kcal)", "sum"),
                "Total Extra Steps": ("Extra Steps", "sum"),
                "Days Logged": ("Date", "count")
            }
        )
        .sort_index()
    )
    weekly["Estimated Weekly Loss (kg)"] = weekly["Total Weekly Deficit (kcal)"] / KCAL_PER_KG
    return weekly

def aggregate_monthly(df):
    d = df.copy()
    d["Date"] = pd.to_datetime(d["Date"])
    d["Month"] = d["Date"].dt.to_period("M").dt.to_timestamp()

    agg_rules = {}
    for col in d.columns:
        if col in ["Date", "Month", "Day", "Goal Date", "Target Goal Date"]:
            continue
        if any(k in col.lower() for k in ["weight", "goal", "expected"]):
            agg_rules[col] = "mean"   # average weight for the month
        elif pd.api.types.is_numeric_dtype(d[col]):
            agg_rules[col] = "sum"    # total calories, exercise, deficit, steps

    monthly = d.groupby("Month", as_index=False).agg(agg_rules)
    monthly = monthly.rename(columns={"Month": "Date"})
    return monthly


def get_progress_summary(df_log: pd.DataFrame) -> dict:
    """Calculates overall progress and cumulative theoretical weight from first entry."""
    df_sorted = df_log.sort_values("Date").reset_index(drop=True)

    first_weight = float(df_sorted["Weight (kg)"].iloc[0])
    latest_weight = float(df_sorted["Weight (kg)"].iloc[-1])
    latest_goal = float(df_sorted["Goal (kg)"].iloc[-1])

    total_change = latest_weight - first_weight
    remaining = latest_weight - latest_goal
    days_logged = len(df_sorted)

    # Sum all logged daily deficits (kcal) -> convert to kg -> subtract from starting weight
    total_deficit_kcal = float(df_sorted["Daily Deficit (kcal)"].sum())
    expected_loss_kg = total_deficit_kcal / KCAL_PER_KG
    expected_weight = first_weight - expected_loss_kg
    scale_variance = latest_weight - expected_weight  # Negative = ahead of math; Positive = water retention/variance

    return {
        "first_weight": first_weight,
        "latest_weight": latest_weight,
        "latest_goal": latest_goal,
        "total_change": total_change,
        "remaining": remaining,
        "days_logged": days_logged,
        "expected_loss_kg": expected_loss_kg,
        "expected_weight": expected_weight,
        "scale_variance": scale_variance
    }


def build_weight_vs_goal_chart(
    df: pd.DataFrame,
    x_col: str,
    weight_col: str,
    goal_col: str
) -> alt.Chart:
    """Builds a scatter plot of logged weight with dashed old goals and a solid latest goal line."""
    y_min = float(df[goal_col].min()) - 2.0
    y_max = float(max(df[weight_col].max(), df[goal_col].max())) + 2.0

    df_sorted = df.sort_values(x_col)
    latest_goal = float(df_sorted[goal_col].dropna().iloc[-1])
    old_goals = [
        float(g) for g in df_sorted[goal_col].dropna().unique()
        if round(float(g), 2) != round(latest_goal, 2)
    ]

    points = (
        alt.Chart(df_sorted)
        .mark_circle(size=90, color="#2E86DE")
        .encode(
            x=alt.X(f"{x_col}:T", title=x_col),
            y=alt.Y(
                f"{weight_col}:Q",
                scale=alt.Scale(domain=[y_min, y_max]),
                title="Weight (kg)"
            ),
            tooltip=[
                alt.Tooltip(f"{x_col}:T", title=x_col),
                alt.Tooltip(f"{weight_col}:Q", format=".2f", title="Weight (kg)"),
                alt.Tooltip(f"{goal_col}:Q", format=".2f", title="Goal (kg)")
            ]
        )
    )

    current_goal_line = (
        alt.Chart(pd.DataFrame({goal_col: [latest_goal]}))
        .mark_rule(color="#2ECC71", size=2)
        .encode(
            y=alt.Y(f"{goal_col}:Q"),
            tooltip=[alt.Tooltip(f"{goal_col}:Q", format=".2f", title="Current Goal (kg)")]
        )
    )

    layers = [points, current_goal_line]

    if old_goals:
        old_goals_line = (
            alt.Chart(pd.DataFrame({goal_col: old_goals}))
            .mark_rule(color="#2ECC71", strokeDash=[6, 4], opacity=0.55, size=1.5)
            .encode(
                y=alt.Y(f"{goal_col}:Q"),
                tooltip=[alt.Tooltip(f"{goal_col}:Q", format=".2f", title="Previous Goal (kg)")]
            )
        )
        layers.append(old_goals_line)

    chart_width = max(300, len(df_sorted) * 18)
    return alt.layer(*layers).properties(width=chart_width, height=180)


def build_deficit_scatter_chart(
    df: pd.DataFrame,
    x_col: str,
    value_col: str,
    y_title: str = "Net Calorie Deficit (kcal)",
    val_format: str = ",.0f"
) -> alt.Chart:
    """Builds a color-coded scatter plot around a 0 maintenance line."""
    plot_df = df.copy()
    plot_df["Status"] = plot_df[value_col].apply(
        lambda x: "Deficit (Loss)" if x >= 0 else "Surplus (Gain)"
    )

    points = (
        alt.Chart(plot_df)
        .mark_circle(size=90)
        .encode(
            x=alt.X(f"{x_col}:T", title=x_col),
            y=alt.Y(f"{value_col}:Q", title=y_title),
            color=alt.Color(
                "Status:N",
                scale=alt.Scale(
                    domain=["Deficit (Loss)", "Surplus (Gain)"],
                    range=["#2ECC71", "#E74C3C"]
                ),
                title=""
            ),
            tooltip=[
                alt.Tooltip(f"{x_col}:T", title=x_col),
                alt.Tooltip(f"{value_col}:Q", format=val_format, title=y_title),
                alt.Tooltip("Status:N", title="Status")
            ]
        )
    )

    zero_line = (
        alt.Chart(pd.DataFrame({"y": [0]}))
        .mark_rule(color="#888888", strokeDash=[4, 4], size=1.5)
        .encode(y="y:Q")
    )

    chart_width = max(300, len(plot_df) * 18)
    return (points + zero_line).properties(width=chart_width, height=180)