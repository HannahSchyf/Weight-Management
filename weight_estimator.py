def calculate_tdee(weight_kg, height_cm, age, sex, activity_choice):
    # Mifflin-St Jeor Equation for BMR
    if sex == "m":
        bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) + 5
    else:
        bmr = (10 * weight_kg) + (6.25 * height_cm) - (5 * age) - 161

    # Activity Multipliers
    multipliers = {
        "1": 1.2,    # Sedentary (desk job, little daily movement - best if logging exercise separately)
        "2": 1.375,  # Lightly active (light daily movement / on feet occasionally)
        "3": 1.55,   # Moderately active (active job / regular baseline movement)
        "4": 1.725,  # Very active (physically demanding job)
        "5": 1.9     # Extra active (heavy manual labor / athlete)
    }
    
    tdee = bmr * multipliers[activity_choice]
    return bmr, tdee


def weight_tracker():
    print("--- Weekly Weight Change & Goal Estimator (kg) ---")
    
    # ~7,716 kcal per kg of body fat/tissue
    kcal_per_kg = 7716.0

    # 1. Gather user profile & inputs
    try:
        print("\n[Step 1: Body Metrics for TDEE Calculation]")
        sex = input("Biological sex (M/F): ").strip().lower()
        while sex not in ["m", "f"]:
            sex = input("Please enter 'M' or 'F': ").strip().lower()
            
        age = int(input("Age (years): "))
        height_cm = float(input("Height (cm): "))
        current_weight = float(input("Current weight (kg): "))
        goal_weight = float(input("Goal weight (kg): "))

        print("\nSelect your baseline daily activity level (excluding logged workouts):")
        print("  1. Sedentary (Desk job, mostly sitting - RECOMMENDED if logging exercise below)")
        print("  2. Lightly Active (Light walking/standing during the day)")
        print("  3. Moderately Active (On your feet most of the day)")
        print("  4. Very Active (Physically demanding daily job)")
        print("  5. Extra Active (Heavy physical labor)")
        
        activity_choice = input("Choose [1-5]: ").strip()
        while activity_choice not in ["1", "2", "3", "4", "5"]:
            activity_choice = input("Please enter a number from 1 to 5: ").strip()

        print("\n[Step 2: Weekly Food & Activity]")
        daily_calories_in = float(input("Average daily calories eaten (kcal): "))
        weekly_exercise_burn = float(input("Weekly calories burned from exercise (kcal): "))
        weekly_extra_steps = int(input("Total extra steps this week (e.g., 5000): "))
    except ValueError:
        print("\nError: Please enter valid numbers only.")
        return

    # 2. Calculate BMR, TDEE, step calories, and weekly totals
    bmr, tdee = calculate_tdee(current_weight, height_cm, age, sex, activity_choice)
    
    # Standard walking burn estimate: ~0.00057 kcal per kg of body weight per step
    kcal_per_step = current_weight * 0.00057
    weekly_steps_burn = weekly_extra_steps * kcal_per_step

    weekly_intake = daily_calories_in * 7
    weekly_baseline_burn = tdee * 7
    total_weekly_burn = weekly_baseline_burn + weekly_exercise_burn + weekly_steps_burn

    # Positive = caloric deficit (weight loss), Negative = caloric surplus (weight gain)
    weekly_net_deficit = total_weekly_burn - weekly_intake
    weekly_weight_change = weekly_net_deficit / kcal_per_kg

    # 3. Output weekly summary
    print("\n" + "=" * 50)
    print("YOUR METABOLISM & WEEKLY SUMMARY")
    print("=" * 50)
    print(f"Calculated BMR:            {bmr:,.0f} kcal/day")
    print(f"Calculated Baseline TDEE:  {tdee:,.0f} kcal/day")
    print("-" * 50)
    print(f"Extra Steps Burn ({weekly_extra_steps:,}): {weekly_steps_burn:,.0f} kcal")
    print(f"Total Weekly Intake:       {weekly_intake:,.0f} kcal")
    print(f"Total Weekly Expenditure:  {total_weekly_burn:,.0f} kcal")
    
    if weekly_net_deficit > 0:
        print(f"Weekly Caloric Deficit:    {weekly_net_deficit:,.0f} kcal")
        print(f"Estimated Weight Lost:     {weekly_weight_change:.2f} kg")
    elif weekly_net_deficit < 0:
        print(f"Weekly Caloric Surplus:    {abs(weekly_net_deficit):,.0f} kcal")
        print(f"Estimated Weight Gained:   {abs(weekly_weight_change):.2f} kg")
    else:
        print("Weekly Caloric Balance:    0 kcal (Maintenance)")
        print("Estimated Weight Change:   0.00 kg")

    # 4. Goal timeline projection
    print("\n" + "=" * 50)
    print("GOAL TIMELINE PROJECTION")
    print("=" * 50)
    weight_to_lose = current_weight - goal_weight

    if weight_to_lose == 0:
        print("You are already at your goal weight!")
    elif weight_to_lose > 0:
        if weekly_weight_change <= 0:
            print("At your current intake and burn, you will not lose weight.")
            print("Increase your deficit (eat less or burn more) to move toward your goal.")
        else:
            weeks_needed = weight_to_lose / weekly_weight_change
            months_needed = weeks_needed / 4.345
            print(f"Weight to lose:            {weight_to_lose:.2f} kg")
            print(f"Estimated time to goal:    {weeks_needed:.1f} weeks (~{months_needed:.1f} months)")
    else:
        weight_to_gain = abs(weight_to_lose)
        if weekly_weight_change >= 0:
            print("At your current intake and burn, you will not gain weight.")
            print("Increase your caloric surplus to move toward your goal.")
        else:
            weeks_needed = weight_to_gain / abs(weekly_weight_change)
            months_needed = weeks_needed / 4.345
            print(f"Weight to gain:            {weight_to_gain:.2f} kg")
            print(f"Estimated time to goal:    {weeks_needed:.1f} weeks (~{months_needed:.1f} months)")

if __name__ == "__main__":
    weight_tracker()