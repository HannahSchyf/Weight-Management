import streamlit as st

# Page config for clean mobile layout
st.set_page_config(
    page_title="Weight & Goal Estimator",
    page_icon="⚖️",
    layout="centered"
)

st.title("⚖️ Weight & Goal Estimator")
st.caption("Auto-calculates TDEE, step burn, weekly weight change, and goal timeline (kg).")

KCAL_PER_KG = 7716.0

# --- 1. BODY PROFILE ---
with st.expander("1. Body Profile (for TDEE)", expanded=True):
    col1, col2 = st.columns(2)
    with col1:
        sex = st.selectbox("Biological Sex", ["Male", "Female"])
        height_cm = st.number_input("Height (cm)", min_value=100.0, max_value=250.0, value=175.0, step=0.5)
    with col2:
        age = st.number_input("Age (years)", min_value=10, max_value=110, value=30, step=1)
        activity_label = st.selectbox(
            "Baseline Activity",
            [
                "Sedentary (1.2x - Best)",
                "Lightly Active (1.375x)",
                "Moderately Active (1.55x)",
                "Very Active (1.725x)",
                "Extra Active (1.9x)"
            ]
        )
    st.caption("Keep Baseline Activity on **Sedentary** so your logged exercise and extra steps below aren't double-counted.")

multipliers = {
    "Sedentary (1.2x - Best)": 1.2,
    "Lightly Active (1.375x)": 1.375,
    "Moderately Active (1.55x)": 1.55,
    "Very Active (1.725x)": 1.725,
    "Extra Active (1.9x)": 1.9
}
activity_mult = multipliers[activity_label]

# --- 2. CURRENT WEEK NUMBERS ---
st.subheader("2. Current Week Numbers")

w_col1, w_col2 = st.columns(2)
with w_col1:
    current_weight = st.number_input("Current Weight (kg)", min_value=30.0, max_value=300.0, value=80.0, step=0.1)
with w_col2:
    goal_weight = st.number_input("Goal Weight (kg)", min_value=30.0, max_value=300.0, value=72.0, step=0.1)

daily_calories = st.number_input("Avg. Daily Calories Eaten (kcal/day)", min_value=500, max_value=10000, value=2000, step=25)

a_col1, a_col2 = st.columns(2)
with a_col1:
    weekly_exercise = st.number_input("Weekly Exercise Burn (kcal)", min_value=0, max_value=20000, value=1200, step=50)
with a_col2:
    weekly_steps = st.number_input("Extra Steps This Week", min_value=0, max_value=200000, value=5000, step=500)

# --- CALCULATIONS ---
if sex == "Male":
    bmr = (10 * current_weight) + (6.25 * height_cm) - (5 * age) + 5
else:
    bmr = (10 * current_weight) + (6.25 * height_cm) - (5 * age) - 161

tdee = bmr * activity_mult
steps_burn = weekly_steps * (current_weight * 0.00057)

weekly_intake = daily_calories * 7
total_weekly_burn = (tdee * 7) + weekly_exercise + steps_burn
net_deficit = total_weekly_burn - weekly_intake  # Positive = deficit, Negative = surplus
weekly_weight_change = net_deficit / KCAL_PER_KG  # Positive = weight lost

# --- 3. RESULTS & PROJECTION ---
st.divider()
st.subheader("3. Weekly Estimate & Projection")

m1, m2, m3 = st.columns(3)
m1.metric("BMR", f"{bmr:,.0f} kcal")
m2.metric("Baseline TDEE", f"{tdee:,.0f} kcal")
m3.metric("Extra Steps Burn", f"{steps_burn:,.0f} kcal")

b1, b2 = st.columns(2)
b1.metric("Weekly Intake", f"{weekly_intake:,.0f} kcal")
b2.metric("Total Weekly Burn", f"{total_weekly_burn:,.0f} kcal")

# Highlight weekly weight change & timeline
diff = current_weight - goal_weight  # Positive = want to lose, Negative = want to gain

if net_deficit > 0:
    st.success(f"**Estimated Weekly Loss:** -{weekly_weight_change:.2f} kg  |  **Deficit:** {net_deficit:,.0f} kcal/week")
elif net_deficit < 0:
    st.warning(f"**Estimated Weekly Gain:** +{abs(weekly_weight_change):.2f} kg  |  **Surplus:** {abs(net_deficit):,.0f} kcal/week")
else:
    st.info("**Maintenance:** 0.00 kg change (0 kcal net balance)")

if abs(diff) < 0.05:
    st.balloons()
    st.success("🎉 You are at your goal weight!")
elif diff > 0:
    if weekly_weight_change <= 0.001:
        st.error(f"You have **{diff:.1f} kg** to lose, but your current intake and burn will not produce weight loss.")
    else:
        weeks = diff / weekly_weight_change
        months = weeks / 4.345
        st.info(f"🎯 **{diff:.1f} kg** to lose → Estimated **{weeks:.1f} weeks** (~{months:.1f} months) at this week's pace.")
else:
    to_gain = abs(diff)
    if weekly_weight_change >= -0.001:
        st.error(f"You have **{to_gain:.1f} kg** to gain, but your current intake and burn will not produce weight gain.")
    else:
        weeks = to_gain / abs(weekly_weight_change)
        months = weeks / 4.345
        st.info(f"🎯 **{to_gain:.1f} kg** to gain → Estimated **{weeks:.1f} weeks** (~{months:.1f} months) at this week's pace.")