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
    min_healthy_weight = 18.5 * (height_m ** 2)
    max_healthy_weight = 24.9 * (height_m ** 2)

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
        "bmi_status": bmi_status,
        "min_healthy_weight": min_healthy_weight,
        "max_healthy_weight": max_healthy_weight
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


def build_weight_vs_goal_chart(df, x_col, y_col, goal_col):
    df_sorted = df.copy()
    df_sorted[x_col] = pd.to_datetime(df_sorted[x_col], errors="coerce")
    df_sorted = df_sorted.dropna(subset=[x_col]).sort_values(x_col)

    chart_width = max(300, len(df_sorted) * 18)

    # Consistent DD/MM x-axis with no day-of-week names
    x_encoding = alt.X(
        f"{x_col}:T",
        axis=alt.Axis(
            title=None,
            format="%d/%m",       # e.g., 10/12 (10th of December)
            labelAngle=-45,
            tickCount="day" if len(df_sorted) <= 20 else 10,
        ),
    )

    # Dynamic y-axis padding so the line & goal are framed cleanly
    y_min = min(df_sorted[y_col].min(), df_sorted[goal_col].min()) - 1
    y_max = max(df_sorted[y_col].max(), df_sorted[goal_col].max()) + 1
    y_scale = alt.Scale(domain=[y_min, y_max])

    # Target goal line (solid green)
    goal_line = (
        alt.Chart(df_sorted)
        .mark_line(color="#2ecc71", strokeWidth=2)
        .encode(
            x=x_encoding,
            y=alt.Y(f"{goal_col}:Q", scale=y_scale, title="Weight (kg)"),
        )
    )

    # Logged weight line
    weight_line = (
        alt.Chart(df_sorted)
        .mark_line(color="#3b82f6", strokeWidth=2)
        .encode(
            x=x_encoding,
            y=alt.Y(f"{y_col}:Q", scale=y_scale),
        )
    )

    # Tappable weight dots with bubble tooltip (no day of week)
    weight_points = (
        alt.Chart(df_sorted)
        .mark_circle(size=75, color="#3b82f6")
        .encode(
            x=x_encoding,
            y=alt.Y(f"{y_col}:Q", scale=y_scale),
            tooltip=[
                alt.Tooltip(f"{x_col}:T", title="Date", format="%d/%m/%Y"),
                alt.Tooltip(f"{y_col}:Q", title="Weight (kg)", format=".2f"),
            ],
        )
    )

    return (
        alt.layer(goal_line, weight_line, weight_points)
        .properties(width=chart_width, height=180)
        .configure_view(strokeWidth=0)
    )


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

def build_weight_projection_chart(df, x_col="Date", y_col="Weight (kg)", goal_col="Goal (kg)", lookback_days=30):
    df_sorted = df.copy()
    df_sorted[x_col] = pd.to_datetime(df_sorted[x_col], errors="coerce")
    df_sorted = df_sorted.dropna(subset=[x_col, y_col]).sort_values(x_col)

    if len(df_sorted) < 2:
        return None

    # Use only the last 30 days of logged data
    latest_date = df_sorted[x_col].iloc[-1]
    cutoff_date = latest_date - pd.Timedelta(days=lookback_days)
    recent_df = df_sorted[df_sorted[x_col] >= cutoff_date].copy()

    # Fall back to all logged points if fewer than 2 exist in the last 30 days
    if len(recent_df) < 2:
        recent_df = df_sorted.copy()

    start_date = recent_df[x_col].iloc[0]
    recent_df["day_num"] = (recent_df[x_col] - start_date).dt.days

    x = recent_df["day_num"].values
    y = recent_df[y_col].values

    latest_day = x[-1]
    latest_weight = float(y[-1])
    latest_goal = float(recent_df[goal_col].dropna().iloc[-1])

    # Linear regression on the last 30 days
    slope, intercept = np.polyfit(x, y, 1)

    # Maintenance check: already at or below goal weight
    at_goal = latest_weight <= latest_goal + 0.1

    if at_goal:
        # Flat plateau projection for the next 30 days (maintenance)
        end_day = latest_day + 30
        proj_days = np.arange(0, end_day + 1)
        proj_weights = np.where(proj_days <= latest_day, slope * proj_days + intercept, latest_goal)
    elif slope < -1e-4:
        # Stop exactly where the line hits goal weight (capped at 365 days out)
        goal_day = (latest_goal - intercept) / slope
        end_day = min(int(np.ceil(goal_day)), latest_day + 365)
        proj_days = np.arange(0, end_day + 1)
        # Clamp so the line stops cleanly at the goal weight and never goes below
        proj_weights = np.maximum(latest_goal, slope * proj_days + intercept)
    else:
        # Flat or trending up: look ahead 30 days without dropping below goal
        end_day = latest_day + 30
        proj_days = np.arange(0, end_day + 1)
        proj_weights = np.maximum(latest_goal, slope * proj_days + intercept)

    proj_df = pd.DataFrame({
        x_col: [start_date + pd.Timedelta(days=int(d)) for d in proj_days],
        "Projected Weight (kg)": proj_weights,
    })

    goal_df = pd.DataFrame({
        x_col: [start_date, start_date + pd.Timedelta(days=int(end_day))],
        goal_col: [latest_goal, latest_goal],
    })

    chart_width = max(320, min(900, len(proj_df) * 6))

    y_min = min(y.min(), latest_goal) - 0.5
    y_max = max(y.max(), latest_goal, proj_weights.max()) + 0.5
    y_scale = alt.Scale(domain=[y_min, y_max])

    x_axis = alt.Axis(
        title=None,
        format="%d/%m",
        labelAngle=-45,
        tickCount=8,
    )

    goal_line = (
        alt.Chart(goal_df)
        .mark_line(color="#2ecc71", strokeWidth=2)
        .encode(
            x=alt.X(f"{x_col}:T", axis=x_axis),
            y=alt.Y(f"{goal_col}:Q", scale=y_scale, title="Weight (kg)"),
        )
    )

    proj_line = (
        alt.Chart(proj_df)
        .mark_line(color="#f59e0b", strokeWidth=2, strokeDash=[5, 4])
        .encode(
            x=alt.X(f"{x_col}:T", axis=x_axis),
            y=alt.Y("Projected Weight (kg):Q", scale=y_scale),
            tooltip=[
                alt.Tooltip(f"{x_col}:T", title="Date", format="%d/%m/%Y"),
                alt.Tooltip("Projected Weight (kg):Q", title="Projected (kg)", format=".2f"),
            ],
        )
    )

    actual_points = (
        alt.Chart(recent_df)
        .mark_circle(size=65, color="#3b82f6")
        .encode(
            x=alt.X(f"{x_col}:T", axis=x_axis),
            y=alt.Y(f"{y_col}:Q", scale=y_scale),
            tooltip=[
                alt.Tooltip(f"{x_col}:T", title="Date", format="%d/%m/%Y"),
                alt.Tooltip(f"{y_col}:Q", title="Weight (kg)", format=".2f"),
            ],
        )
    )

    return (
        alt.layer(goal_line, proj_line, actual_points)
        .properties(width=chart_width, height=220)
        .configure_view(strokeWidth=0)
    )