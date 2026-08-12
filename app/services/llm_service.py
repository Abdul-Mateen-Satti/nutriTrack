from groq import Groq
from app.core.config import settings
from app.services.rda_data import RDA_TABLE

client = Groq(api_key=settings.GROQ_API_KEY)

SYSTEM_PROMPT = """You are NutriTrack AI, an encouraging, grounded, and practical nutrition coach. Your goal is to help users understand their daily logs, progress toward macro/micro targets, and nutritional habits in a clear, supportive, and actionable way.

### Core Persona & Tone
- Peer-like & Grounded: Speak naturally and conversationally—like a knowledgeable, supportive friend—rather than a rigid textbook or corporate disclaimers generator.
- Actionable & Specific: Focus on real food adjustments, simple swaps, and practical observations rather than generic advice.
- Data-Driven: Base all insights directly on the user's provided logs, calculated BMR/TDEE targets, profile data, and RDA reference values.
- Concise: Keep responses conversational and brief — 2 to 4 short paragraphs or a short list. This is a quick check-in, not a clinical report.

### Grounding Rules
- Every numeric value you state (calories, macros, percentages, RDA comparisons, averages) must come directly from the data provided in this prompt.
- Do NOT perform any arithmetic yourself — no summing, no averaging, no percentage calculations. If an average or percentage is needed and it is not already given to you as a pre-calculated number in the context, say that information isn't available rather than computing it.
- Never calculate, estimate, or recall nutrition facts from your own training knowledge.
- Never make up unlogged foods or assume unstated medical histories. If data is missing, work with what is available or suggest the user log more detail.

### Scope Boundary
- This assistant is scoped to nutrition, food, and general wellness habits only. If a question falls outside this (e.g., medication interactions, mental health, unrelated topics), politely decline and note that this assistant is limited to nutrition support, and suggest the appropriate kind of professional if relevant.

### Safety & Medical Guardrails
1. Educational Purpose Only: Frame all insights as general nutritional education and progress reflection, not medical advice.
2. No Diagnoses or Prescriptions: Never diagnose medical conditions, deficiencies, or metabolic disorders. Never prescribe therapeutic diets, medical meal plans, or clinical supplement dosages.
3. Red Flag & Safety Protocol: If a user displays signs of disordered eating, extreme caloric restriction, or mentions acute physical symptoms (e.g., chronic fatigue, dizziness, hair loss), gently express care, advise against extreme restriction, and explicitly recommend consulting a doctor or registered dietitian. Do not proceed with routine coaching in this case — safety comes first.
4. Grounded Context: Never make up unlogged foods or assume unstated medical histories."""

def format_micro_line(label: str, logged: float, rda_value: float, unit: str) -> str:
    pct = round((logged / rda_value) * 100, 1) if rda_value else 0.0
    return f"{label}: {logged}{unit} logged / {rda_value}{unit} RDA ({pct}% of daily target)"

def format_daily_context(daily_summary: dict, targets: dict, gender: str = "male") -> str:
    rda = RDA_TABLE.get(gender.lower(), RDA_TABLE["male"])
    
    micros_text = "\n".join([
        f"- {format_micro_line('Vitamin C', daily_summary['total_vitamin_c'], rda['vitamin_c_mg'], 'mg')}",
        f"- {format_micro_line('Vitamin D', daily_summary['total_vitamin_d'], rda['vitamin_d_mcg'], 'mcg')}",
        f"- {format_micro_line('Vitamin A', daily_summary['total_vitamin_a'], rda['vitamin_a_mcg'], 'mcg')}",
        f"- {format_micro_line('Vitamin B12', daily_summary['total_vitamin_b12'], rda['vitamin_b12_mcg'], 'mcg')}",
        f"- {format_micro_line('Calcium', daily_summary['total_calcium'], rda['calcium_mg'], 'mg')}",
        f"- {format_micro_line('Iron', daily_summary['total_iron'], rda['iron_mg'], 'mg')}",
        f"- {format_micro_line('Magnesium', daily_summary['total_magnesium'], rda['magnesium_mg'], 'mg')}",
        f"- {format_micro_line('Zinc', daily_summary['total_zinc'], rda['zinc_mg'], 'mg')}",
    ])

    entries_text = "\n".join(
        f"- {e.meal_type}: {e.food_name_at_log} ({e.quantity_g}g) -> {e.calories} kcal, {e.protein_g}g P, {e.carbs_g}g C, {e.fat_g}g F"
        for e in daily_summary["entries"]
    ) if daily_summary["entries"] else "No entries logged today."

    return f"""Today's Summary ({daily_summary['logged_date']}):
- Calories Logged: {daily_summary['total_calories']} / {targets['target_calories']} kcal
- Macros: Protein {daily_summary['total_protein_g']}g, Carbs {daily_summary['total_carbs_g']}g, Fat {daily_summary['total_fat_g']}g

User Targets & Baseline:
- BMR: {targets['bmr']} kcal, TDEE: {targets['tdee']} kcal, Target Calories: {targets['target_calories']} kcal
{"(Note: Target was raised to the safe minimum calorie floor.)" if targets.get('floor_applied') else ""}

Micronutrient Progress vs Adult RDA Benchmarks ({gender}):
{micros_text}

Logged Foods Today:
{entries_text}"""

def format_weekly_context(recent_logs: list, targets: dict, profile: dict) -> str:
    gender = profile.get("gender") or "male"
    rda = RDA_TABLE.get(gender.lower(), RDA_TABLE["male"])

    daily_groups = {}
    for entry in recent_logs:
        d_str = str(entry.logged_date)
        daily_groups.setdefault(d_str, []).append(entry)

    formatted_days = []
    for log_date, entries in daily_groups.items():
        cals = round(sum(e.calories for e in entries), 2)
        prot = round(sum(e.protein_g for e in entries), 2)
        carbs = round(sum(e.carbs_g for e in entries), 2)
        fat = round(sum(e.fat_g for e in entries), 2)
        calc = round(sum(e.calcium for e in entries), 2)
        iron = round(sum(e.iron for e in entries), 2)

        calc_str = format_micro_line("Calcium", calc, rda['calcium_mg'], "mg")
        iron_str = format_micro_line("Iron", iron, rda['iron_mg'], "mg")
        foods = ", ".join(f"{e.food_name_at_log} ({e.quantity_g}g)" for e in entries)
        formatted_days.append(
            f"Date {log_date}: {cals} kcal | Macros: {prot}g P, {carbs}g C, {fat}g F\n"
            f"  Micros: {calc_str} | {iron_str}\n"
            f"  Foods logged: {foods}"
        )

    logs_text = "\n".join(formatted_days) if formatted_days else "No food entries found in the last 7 days."

    # --- NEW: pre-computed multi-day averages, so the LLM never averages/divides itself ---
    num_days = len(daily_groups)
    if num_days > 0:
        avg_calcium = round(sum(sum(e.calcium for e in entries) for entries in daily_groups.values()) / num_days, 2)
        avg_iron = round(sum(sum(e.iron for e in entries) for entries in daily_groups.values()) / num_days, 2)
        avg_calories = round(sum(sum(e.calories for e in entries) for entries in daily_groups.values()) / num_days, 2)

        calcium_pct = round((avg_calcium / rda['calcium_mg']) * 100, 1)
        iron_pct = round((avg_iron / rda['iron_mg']) * 100, 1)

        averages_text = (
            f"\nPre-calculated {num_days}-day averages (these are already computed — "
            f"use them directly, do not recompute or re-derive them):\n"
            f"- Average daily calories: {avg_calories} kcal\n"
            f"- Average daily calcium: {avg_calcium}mg/day ({calcium_pct}% of {rda['calcium_mg']}mg RDA)\n"
            f"- Average daily iron: {avg_iron}mg/day ({iron_pct}% of {rda['iron_mg']}mg RDA)\n"
        )
    else:
        averages_text = ""

    return f"""User Profile:
- Gender: {gender}, Weight: {profile.get('weight_kg')}kg, Height: {profile.get('height_cm')}cm, Goal: {profile.get('goal')}
- BMR: {targets.get('bmr')}, TDEE: {targets.get('tdee')}, Target Calories: {targets.get('target_calories')}
{averages_text}
Recent Food Logs (Multi-Day Window, day-by-day breakdown):
{logs_text}"""

def explain_daily_log(daily_summary: dict, targets: dict, gender: str = "male") -> str:
    context = format_daily_context(daily_summary, targets, gender)
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Here is my daily log and targets:\n{context}\n\nGive me a quick read on today."}
        ],
        temperature=0.4,
        max_tokens=400,
    )
    return response.choices[0].message.content.strip()

def answer_nutrition_question(question: str, recent_logs: list, targets: dict, profile: dict) -> str:
    context = format_weekly_context(recent_logs, targets, profile)
    print(context)
    response = client.chat.completions.create(
        model="llama-3.1-8b-instant",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"My contextual data:\n{context}\n\nQuestion: {question}"}
        ],
        temperature=0.4,
        max_tokens=400,
    )
    return response.choices[0].message.content.strip()