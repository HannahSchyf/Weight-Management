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

    numeric_cols = [c for c in COLUMNS if c != "Date"]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["Date"] = pd.to_datetime(df["Date"])
    return df[COLUMNS].sort_values("Date").reset_index(drop=True)


def save_log(df: pd.DataFrame):
    """Overwrites the Google Sheet with the updated DataFrame."""
    conn = get_connection()
    export_df = df.copy()
    export_df["Date"] = pd.to_datetime(export_df["Date"]).dt.strftime("%Y-%m-%d")
    conn.update(data=export_df[COLUMNS])


def upsert_daily_entry(
    entry_date: date,
    weight_kg: float,
    goal_kg: float,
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
        "weight": 80.0,
        "goal": 72.0,
        "intake": 2000,
        "exercise": 250,
        "steps": 1500
    }
    if df_log.empty:
        return defaults

    latest = df_log.iloc[-1]
    return {
        "weight": float(latest["Weight (kg)"]) if pd.notna(latest["Weight (kg)"]) else defaults["weight"],
        "goal": float(latest["Goal (kg)"]) if pd.notna(latest["Goal (kg)"]) else defaults["goal"],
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
    current_entry: dict
) -> dict:
    """
    Computes week-to-date insights from the Monday of target_date's week up through target_date,
    combining saved entries with the live unsaved values for target_date.
    """
    monday = target_date - timedelta(days=target_date.weekday())
    monday_ts = pd.to_datetime(monday)
    target_ts = pd.to_datetime(target_date)

    # Filter saved entries in [Monday, target_date) excluding target_date itself (replaced by live input)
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
    avg_weight = combined["Weight (kg)"].mean()
    avg_calories = combined["Calories Eaten (kcal)"].mean()
    avg_deficit = combined["Daily Deficit (kcal)"].mean()
    total_exercise = combined["Exercise Burn (kcal)"].sum()
    total_steps = combined["Extra Steps"].sum()

    # Projected 7-day weekly change if the Monday-to-date daily average continues
    projected_weekly_deficit = avg_deficit * 7
    projected_weekly_change = projected_weekly_deficit / KCAL_PER_KG  # Positive = loss

    # Goal timeline based on current week's average daily pace
    diff = avg_weight - current_entry["goal_kg"]
    weeks_to_goal = None
    months_to_goal = None
    if diff > 0 and projected_weekly_change > 0.001:
        weeks_to_goal = diff / projected_weekly_change
        months_to_goal = weeks_to_goal / 4.345
    elif diff < 0 and projected_weekly_change < -0.001:
        weeks_to_goal = abs(diff) / abs(projected_weekly_change)
        months_to_goal = weeks_to_goal / 4.345

    return {
        "monday": monday,
        "target_date": target_date,
        "days_logged": days_logged,
        "avg_weight": avg_weight,
        "avg_calories": avg_calories,
        "avg_deficit": avg_deficit,
        "total_exercise": total_exercise,
        "total_steps": total_steps,
        "projected_weekly_deficit": projected_weekly_deficit,
        "projected_weekly_change": projected_weekly_change,
        "diff": diff,
        "weeks_to_goal": weeks_to_goal,
        "months_to_goal": months_to_goal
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

def get_progress_summary(df_log: pd.DataFrame) -> dict:
    """Computes top-level KPI metrics from the historical log."""
    start_w = df_log.iloc[0]["Weight (kg)"]
    latest_w = df_log.iloc[-1]["Weight (kg)"]
    return {
        "latest_weight": latest_w,
        "total_change": latest_w - start_w,
        "remaining": abs(latest_w - df_log.iloc[-1]["Goal (kg)"]),
        "days_logged": len(df_log)
    }

def build_weight_vs_goal_chart(
    df: pd.DataFrame,
    x_col: str,
    weight_col: str,
    goal_col: str
) -> alt.Chart:
    """Builds a scatter plot of logged weight with a dashed goal reference line."""
    y_min = float(df[goal_col].min()) - 2.0
    y_max = float(max(df[weight_col].max(), df[goal_col].max())) + 2.0

    points = (
        alt.Chart(df)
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

    target_line = (
        alt.Chart(df)
        .mark_rule(color="#2ECC71", strokeDash=[6, 4], size=2)
        .encode(y=alt.Y(f"{goal_col}:Q"))
    )

    return (points + target_line).interactive()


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

    return (points + zero_line).interactive()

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