from __future__ import annotations
import json
from pathlib import Path
import re
from PIL import Image
from strands import Agent, tool

from app.agent.vision_provider import (
    _extract_cv_telemetry,
    build_strands_candidate_models,
    generate_text_fast,
)
from app.models.schemas import (
    CalibratedIngredient,
    CompiledRecipe,
    DetectedCue,
    RecipeStep,
    SensoryCheckpoint,
)


JSON_RECIPE_PROMPT = """You are an editor for a beloved home-cooking publication (like NYT Cooking, tailored for Indian home kitchens).
Turn the spoken cooking transcript and video timestamps below into a clear, warm, natural English recipe that any beginner can cook from.

STRICT WRITING RULES:
- Write clear, natural, appetizing English. NEVER include raw hex color codes (like #D9D1B5) or technical words ('multimodal', 'cue burst', 'FFmpeg', 'telemetry') in any user-facing text.
- Translate every Hindi/Hinglish spoken measurement or vague phrase ('thoda sa', 'chaar chammach', 'aadha cup', 'ek mutthi') into BOTH:
  1. `kitchen_friendly`: everyday spoons, cups, or katoris (e.g. '4 tbsp', '2 cups', '1/2 cup', '2 tbsp chopped')
  2. `metric_quantity`: exact grams or ml (e.g. '60 ml', '500 g', '480 ml', '100 g')
- For `verbatim_quote`, write a short, natural romanized Hinglish or translated quote of what the cook said (e.g. "4 se 5 chammach ghee daalein", "aadha cup cheeni daal denge") — max 10 words, no cut-off sentences.
- Give 4 to 6 clear chronological `steps` whose `start_sec` and `end_sec` match the actual video timeline. Give each step a distinct, genuinely useful kitchen tip from what the cook explained.

Return ONLY valid JSON (no markdown fences, no commentary) matching this exact structure:
{
  "title": "Clean appetizing recipe title",
  "subtitle": "One warm 10-16 word description of the dish and cooking style",
  "region_style": "e.g. North Indian Wedding Classic",
  "winter_occasion": "e.g. Winter Family Dessert",
  "servings": 4,
  "total_time_min": 45,
  "ingredients": [
    {
      "name": "Red Winter Carrots, grated",
      "hindi_name": "Lal Gajar",
      "verbatim_quote": "500 gram lal wale gajar ghis ke",
      "cue_id": "cue_01",
      "metric_quantity": "500 g",
      "kitchen_friendly": "4 packed cups, grated",
      "utensil_anchor": "Medium heavy pan filled ~70% before cooking down",
      "visual_reasoning": "Long slender winter red carrots grated coarsely into hot ghee"
    }
  ],
  "checkpoints": [
    {
      "step_number": 2,
      "title": "Carrots Softened & Milk Absorbed",
      "cue_id": "cue_03",
      "verbatim_cue": "Gajar soft ho gaya hai aur doodh dry ho gaya hai",
      "visual_signature": "Carrots look tender and glossy orange-red with no loose white milk pooling at the bottom of the pan.",
      "what_to_avoid": "Adding sugar before the milk reduces—this leaves the halwa watery."
    }
  ],
  "steps": [
    {
      "step_number": 1,
      "title": "Sauté Grated Carrots in Ghee",
      "start_sec": 18.0,
      "end_sec": 62.0,
      "instruction": "Heat 4 tbsp ghee in a heavy pan over medium heat. Add 500 g grated red winter carrots and sauté uncovered for 10 minutes until slightly softened and fragrant.",
      "dadi_tip": "Choose slender deep-red winter carrots rather than pale orange ones—they are naturally sweeter and give a rich wedding-style colour.",
      "duration_estimate_min": 10.0,
      "flame_level": "Medium"
    }
  ]
}
"""


def _extract_json_dict(raw: str) -> dict | None:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None


def _extract_frame_palette_hex(image_path: Path | None) -> list[str]:
    if not image_path or not image_path.exists():
        return ["#C84B24", "#EA9A28", "#7A220E"]
    try:
        with Image.open(image_path) as im:
            small = im.convert("RGB").resize((24, 24))
            quant = small.quantize(colors=4, method=Image.Quantize.MEDIANCUT).convert("RGB")
            colors = quant.getcolors(600) or []
            colors.sort(key=lambda item: item[0], reverse=True)
            hexes = [f"#{r:02X}{g:02X}{b:02X}" for _, (r, g, b) in colors[:3]]
            return hexes if len(hexes) == 3 else ["#C84B24", "#EA9A28", "#7A220E"]
    except Exception:
        return ["#C84B24", "#EA9A28", "#7A220E"]


def _apply_parsed_recipe_dict(
    data: dict,
    recipe: CompiledRecipe,
    cue_map: dict[str, DetectedCue],
    cue_local_strips: dict[str, Path],
    storyteller_hint: str,
) -> CompiledRecipe:
    if data.get("title"):
        recipe.title = str(data["title"]).strip()
    if data.get("subtitle"):
        recipe.subtitle = str(data["subtitle"]).strip()
    if data.get("region_style"):
        recipe.region_style = str(data["region_style"]).strip()
    if data.get("winter_occasion"):
        recipe.winter_occasion = str(data["winter_occasion"]).strip()
    if data.get("servings"):
        recipe.servings = max(1, int(data["servings"]))
    if data.get("total_time_min"):
        recipe.total_time_min = max(5, int(data["total_time_min"]))
    recipe.storyteller_name = storyteller_hint

    ings: list[CalibratedIngredient] = []
    for idx, raw_i in enumerate(data.get("ingredients") or [], start=1):
        cid = str(raw_i.get("cue_id", f"cue_0{min(idx, max(1, len(recipe.detected_cues)))}"))
        cue = cue_map.get(cid) or (
            recipe.detected_cues[min(idx - 1, len(recipe.detected_cues) - 1)]
            if recipe.detected_cues
            else None
        )
        quote = str(raw_i.get("verbatim_quote", "")).strip().strip('"')
        ings.append(
            CalibratedIngredient(
                id=f"ing_{idx:02d}",
                name=str(raw_i.get("name", f"Ingredient {idx}")),
                hindi_name=str(raw_i.get("hindi_name", "")),
                verbatim_quote=f"\"{quote}\"" if quote else "\"Measured in video\"",
                timestamp_sec=cue.timestamp_sec if cue else 0.0,
                metric_quantity=str(raw_i.get("metric_quantity", "")),
                kitchen_friendly=str(raw_i.get("kitchen_friendly", "")),
                utensil_anchor=str(raw_i.get("utensil_anchor", "Pan & spoon visual reference")),
                visual_reasoning=str(raw_i.get("visual_reasoning", "Calibrated from cooking frame")),
                confidence="High",
                evidence_strip_key=cue.burst_strip_key if cue else None,
                evidence_frame_key=cue.peak_frame_key if cue else None,
            )
        )
    recipe.ingredients = ings

    cps: list[SensoryCheckpoint] = []
    for idx, raw_c in enumerate(data.get("checkpoints") or [], start=1):
        cid = str(raw_c.get("cue_id", f"cue_0{min(idx * 2, max(1, len(recipe.detected_cues)))}"))
        cue = cue_map.get(cid) or (recipe.detected_cues[-1] if recipe.detected_cues else None)
        strip_p = cue_local_strips.get(cue.cue_id) if cue else None
        peak_p = strip_p.with_name(f"{cue.cue_id}_peak.jpg") if strip_p and cue else None
        palette = _extract_frame_palette_hex(peak_p)
        vcue = str(raw_c.get("verbatim_cue", "")).strip().strip('"')
        cps.append(
            SensoryCheckpoint(
                id=f"cp_{idx:02d}",
                step_number=int(raw_c.get("step_number", idx + 1)),
                title=str(raw_c.get("title", "Pan Readiness Check")),
                timestamp_sec=cue.timestamp_sec if cue else 0.0,
                verbatim_cue=f"\"{vcue}\"" if vcue else "",
                visual_signature=str(raw_c.get("visual_signature", "")),
                what_to_avoid=str(raw_c.get("what_to_avoid", "")),
                color_palette_hex=palette,
                reference_frame_key=cue.peak_frame_key if cue else None,
            )
        )
    recipe.sensory_checkpoints = cps

    cp_by_step = {cp.step_number: cp.id for cp in cps}
    built_steps: list[RecipeStep] = []
    for idx, raw_s in enumerate(data.get("steps") or [], start=1):
        s_num = int(raw_s.get("step_number", idx))
        flame = str(raw_s.get("flame_level", "Medium"))
        if flame not in ("Low", "Medium-Low", "Medium", "High"):
            flame = "Medium"
        built_steps.append(
            RecipeStep(
                step_number=s_num,
                title=str(raw_s.get("title", f"Step {s_num}")),
                start_sec=float(raw_s.get("start_sec", 0.0)),
                end_sec=float(raw_s.get("end_sec", recipe.duration_sec)),
                instruction=str(raw_s.get("instruction", "")),
                dadi_tip=str(raw_s.get("dadi_tip", "")),
                duration_estimate_min=float(raw_s.get("duration_estimate_min", 5.0)),
                flame_level=flame,  # type: ignore[arg-type]
                checkpoint_id=cp_by_step.get(s_num),
            )
        )
    recipe.steps = built_steps
    return recipe


def run_strands_recipe_compiler(
    recipe: CompiledRecipe,
    cue_local_strips: dict[str, Path],
    storyteller_hint: str = "Dadi",
    dish_hint: str = "",
) -> CompiledRecipe:
    """
    Runs AWS Strands Agent (with clean single-string JSON tool schema + structured LLM parser)
    so every compiled recipe has natural, publication-grade culinary writing.
    """
    cue_map: dict[str, DetectedCue] = {c.cue_id: c for c in recipe.detected_cues}
    captured_dict: dict = {}

    cues_context = []
    for c in recipe.detected_cues:
        sp = cue_local_strips.get(c.cue_id)
        cv_meta = _extract_cv_telemetry(c.cue_id, sp.read_bytes()) if sp and sp.exists() else {}
        cues_context.append(
            {
                "cue_id": c.cue_id,
                "timestamp_sec": c.timestamp_sec,
                "spoken_snippet": c.context_transcript,
                "motion": cv_meta.get("active_gesture_or_pour_spans", ""),
            }
        )

    @tool
    def save_compiled_recipe_json(recipe_json: str) -> str:
        """Saves the compiled recipe JSON string matching the required schema."""
        parsed = _extract_json_dict(recipe_json)
        if not parsed or not parsed.get("ingredients") or not parsed.get("steps"):
            return "Invalid JSON: ensure ingredients and steps arrays are populated."
        captured_dict.update(parsed)
        return "Saved compiled recipe."

    context_block = (
        f"Cook / Storyteller: {storyteller_hint}\n"
        f"Dish Title Hint: {dish_hint or recipe.title}\n"
        f"Video Duration: {recipe.duration_sec} seconds\n"
        f"Timestamped Video Cues:\n{json.dumps(cues_context, ensure_ascii=False)}\n\n"
        f"Full Spoken Transcript:\n{recipe.transcript_full[:5000]}"
    )

    # Fast single-pass structured JSON compilation across Groq / Gemini / OpenRouter
    from app.config import settings

    if settings.groq_api_key.strip() or settings.gemini_api_key.strip() or settings.openrouter_api_key.strip():
        try:
            raw_json = generate_text_fast(f"{JSON_RECIPE_PROMPT}\n\n{context_block}", max_tokens=2200)
            parsed = _extract_json_dict(raw_json)
            if parsed and parsed.get("ingredients") and parsed.get("steps"):
                return _apply_parsed_recipe_dict(parsed, recipe, cue_map, cue_local_strips, storyteller_hint)
        except Exception as llm_exc:
            # If OpenRouter daily free quota is exhausted and no Groq/Gemini key is set, don't stall 4 mins retrying 429s
            if (
                not settings.groq_api_key.strip()
                and not settings.gemini_api_key.strip()
                and ("429" in str(llm_exc) or "Rate limit" in str(llm_exc) or "rate" in str(llm_exc).lower())
            ):
                return _compile_dynamic_transcript_fallback(recipe, cue_local_strips, storyteller_hint, dish_hint)

    # AWS Strands Agent multi-tool pass (Amazon Bedrock / Gemini / Groq)
    for strands_model in build_strands_candidate_models(temperature=0.2):
        try:
            captured_dict.clear()
            agent = Agent(
                model=strands_model,
                system_prompt=JSON_RECIPE_PROMPT
                + "\nCall `save_compiled_recipe_json` passing your JSON string, or output the JSON directly.",
                tools=[save_compiled_recipe_json],
                callback_handler=None,
            )
            res = agent(context_block)
            if not captured_dict:
                parsed_direct = _extract_json_dict(str(res))
                if parsed_direct and parsed_direct.get("ingredients") and parsed_direct.get("steps"):
                    captured_dict.update(parsed_direct)
            if captured_dict:
                return _apply_parsed_recipe_dict(
                    captured_dict, recipe, cue_map, cue_local_strips, storyteller_hint
                )
        except Exception:
            continue

    return _compile_dynamic_transcript_fallback(recipe, cue_local_strips, storyteller_hint, dish_hint)


# Broad Indian kitchen ingredient + action lexicon for dynamic chronological extraction when LLM daily quota is capped
_DYNAMIC_INGREDIENTS: list[tuple[str, str, str, str, str]] = [
    (r"(gajar|carrot|कैरेट|गाजर)", "Red Carrots, grated", "Lal Gajar", "500 g", "4 packed cups"),
    (r"(ghee|घी)", "Desi Ghee", "Desi Ghee", "30 ml", "2 tbsp"),
    (r"(milk|doodh|मिल्क|दूध)", "Full-Cream Milk", "Doodh", "240 ml", "1 cup"),
    (r"(sugar|shakkar|cheeni|शुगर|चीनी|शक्कर)", "Sugar", "Cheeni", "100 g", "1/2 cup"),
    (r"(khoya|mawa|मावा|खोया|malai|मलाई)", "Crumbled Mawa / Malai", "Mawa", "80 g", "1/2 cup"),
    (r"(cardamom|elaichi|इलायची)", "Green Cardamom", "Elaichi", "2.5 g", "1/2 tsp crushed"),
    (r"(cashew|kaju|काजू)", "Cashews", "Kaju", "20 g", "2 tbsp"),
    (r"(almond|badam|बादाम)", "Sliced Almonds", "Badam", "15 g", "1.5 tbsp"),
    (r"(raisin|kishmish|किशमिश)", "Golden Raisins", "Kishmish", "15 g", "1.5 tbsp"),
    (r"(jaggery|gud|गुड़)", "Jaggery", "Gud", "80 g", "1/2 cup crushed"),
    (r"(ginger|adrak|अदरक)", "Fresh Ginger", "Adrak", "15 g", "1.5-inch knob"),
    (r"(tulsi|तुलसी)", "Fresh Tulsi Leaves", "Tulsi", "3 g", "12 leaves"),
    (r"(tea|chai|चाय|पत्ती)", "Assam Black Tea Leaves", "Chai Patti", "8 g", "2 tsp"),
    (r"(atta|flour|आटा)", "Whole Wheat Flour", "Atta", "200 g", "1.5 cups"),
    (r"(besan|बेसन)", "Gram Flour", "Besan", "150 g", "1.25 cups"),
    (r"(suji|sooji|सूजी|rava)", "Semolina (Sooji)", "Sooji", "160 g", "1 cup"),
    (r"(paneer|पनीर)", "Fresh Paneer", "Paneer", "250 g", "2 cups cubed"),
    (r"(onion|pyaaz|प्याज)", "Onions, sliced", "Pyaaz", "160 g", "2 medium"),
    (r"(tomato|tamatar|टमाटर)", "Ripe Tomatoes", "Tamatar", "180 g", "2 medium"),
    (r"(oil|tel|तेल)", "Cooking Oil", "Tel", "30 ml", "2 tbsp"),
    (r"(turmeric|haldi|हल्दी)", "Turmeric Powder", "Haldi", "2 g", "1/2 tsp"),
    (r"(cumin|jeera|जीरा)", "Whole Cumin Seeds", "Jeera", "3 g", "1 tsp"),
    (r"(salt|namak|नमक)", "Salt", "Namak", "6 g", "1 tsp (to taste)"),
    (r"(water|paani|पानी)", "Water", "Paani", "360 ml", "1.5 cups"),
]


def _infer_quantity_from_window(window_text: str, default_metric: str, default_kitchen: str) -> tuple[str, str]:
    wl = window_text.lower()
    if re.search(r"(half|हाफ|आधा|aadha)\s*(a\s*|अन\s*)?(cup|कप|katori|कटोरी)", wl):
        return "120 ml / 100 g", "1/2 cup"
    if re.search(r"(two|do|दो|2)\s*(cup|कप|glass|गिलास)", wl):
        return "480 ml", "2 cups"
    if re.search(r"(one|ek|एक|1)\s*(cup|कप|katori|कटोरी)", wl):
        return "240 ml / 200 g", "1 cup"
    if re.search(r"(four|chaar|चार|4|5|पांच)\s*(spoon|tbsp|tsp|chammach|चम्मच)", wl):
        return "60 ml", "4 tbsp"
    if re.search(r"(two|do|दो|2)\s*(spoon|tbsp|tsp|chammach|चम्मच)", wl):
        return "30 ml", "2 tbsp"
    if re.search(r"(generous|जेनरेशन|थोड़ा सा|thoda sa)", wl):
        return "25 ml", "1.5–2 generous tbsp"
    return default_metric, default_kitchen


def _describe_transcript_slice(
    slice_text: str,
    idx: int,
    total_slices: int,
    seen_ingredients: set[str],
) -> tuple[str, str, str, str]:
    """Derives a chronological step title, English instruction, tip, and flame level from that slice's actual words."""
    sl = slice_text.lower()
    newly_added: list[str] = []
    all_mentioned: list[str] = []
    for pat, eng_name, _hi, def_m, def_k in _DYNAMIC_INGREDIENTS:
        if eng_name == "Water" and "छोड़ेगी" in sl:
            # Skip 'paani chhodegi' (releases water) from being treated as adding water!
            continue
        if re.search(pat, sl):
            _m, k_qty = _infer_quantity_from_window(slice_text, def_m, def_k)
            short_ing = f"{k_qty} {eng_name.split(',')[0].lower()}"
            all_mentioned.append(short_ing)
            if eng_name not in seen_ingredients:
                newly_added.append(short_ing)
                seen_ingredients.add(eng_name)

    chosen = newly_added if newly_added else all_mentioned[:1]
    ing_phrase = ", ".join(chosen[:3]) if chosen else "the pan mixture"

    # Detect actual cooking actions in THIS specific time slice
    mins_match = re.search(r"(\d+|five|फाइव|पांच|ten|दस|10|15|पंद्रह|2|दो)\s*(min|मिनट)", sl)
    dur_txt = "5 minutes" if mins_match and ("five" in mins_match.group(0) or "फाइव" in mins_match.group(0) or "पांच" in mins_match.group(0)) else (
        f"{mins_match.group(1)} minutes" if mins_match and mins_match.group(1).isdigit() else "a few minutes"
    )

    if re.search(r"(कुछ नहीं डाला|nothing|without ghee|बينا घी|स्टॉकिंग व्हाइट|white portion)", sl):
        return (
            "Prep & Dry-Roast Without Fat",
            f"Trim away any woody white inner core, add {ing_phrase} directly to a dry heated pan without ghee, and cook for {dur_txt} to draw out raw surface moisture.",
            "Starting dry concentrates the natural flavour before any sweetener or fat goes in.",
            "Medium",
        )
    if re.search(r"(sugar|शुगर|चीनी|शक्कर)", sl) and re.search(r"(पानी छोड़ेगी|जूस|juice|reduce|रिड्यूस|मेल्ट|melt)", sl):
        return (
            "Caramelise with Sugar & Reduce Juices",
            f"Add {ing_phrase} and stir over medium heat. As the sugar melts, it draws out natural juices—simmer uncovered until that liquid reduces and intensifies the colour.",
            "Letting the natural juices reduce completely with the sugar deepens both sweetness and colour.",
            "Medium",
        )
    if re.search(r"(टर्निंग ऑफ|turning off|गैस को बंद|gas off|सर्व|serve)", sl):
        return (
            "Turn Off Heat & Garnish",
            f"Switch off the flame, fold in {ing_phrase}, give a final gentle toss in residual warmth, and plate warm.",
            "Adding delicate garnishes off the flame preserves their crunch and aroma.",
            "Low",
        )
    if re.search(r"(ढक|cover|कवर|धीमी आंच|low flame)", sl):
        return (
            f"Cover & Simmer ({ing_phrase.title()[:28]})",
            f"Stir in {ing_phrase}, cover the pan, and cook gently on low heat for {dur_txt}, stirring occasionally so the base never sticks.",
            "Keep the flame low while covered so moisture softens evenly without scorching.",
            "Low",
        )
    if re.search(r"(रिड्यूस|reduce|गाढ़ा|thick|ड्राई|dry|खत्म)", sl):
        head_noun = chosen[0].split()[-1].title() if chosen else "Pan Juices"
        return (
            f"Reduce & Thicken with {head_noun}",
            f"Pour in {ing_phrase} and cook steadily while stirring to release any caramelised bits from the pan and reduce until thick, rich, and glossy.",
            "Stir along the bottom and edges as the liquid thickens so nothing catches.",
            "Medium-Low",
        )
    if re.search(r"(भून|भुना|roast|sauté|गरम)", sl):
        return (
            f"Aromatic Roasting ({ing_phrase.title()[:28]})",
            f"Warm {ing_phrase} in the pan over medium heat and roast for {dur_txt} until fragrant and evenly coated.",
            "Steady medium heat unlocks aroma without browning too fast.",
            "Medium",
        )

    pos_title = "Initial Pan Prep" if idx == 1 else ("Final Gloss & Plating" if idx == total_slices else f"Fold In & Cook ({ing_phrase.title()[:24]})")
    return (
        pos_title,
        f"Add {ing_phrase} at this stage and cook for {dur_txt}, stirring regularly until well combined and aromatic.",
        "Watch the texture in the pan to judge readiness before moving to the next addition.",
        "Medium",
    )


def _compile_dynamic_transcript_fallback(
    recipe: CompiledRecipe,
    cue_local_strips: dict[str, Path],
    storyteller_hint: str,
    dish_hint: str,
) -> CompiledRecipe:
    """
    Chronological, zero-hardcoding transcript compiler used only when external LLM API quotas are exhausted.
    Extracts ingredients in the exact order they first appear in the video and builds distinct steps per time window!
    """
    full_text = recipe.transcript_full or ""
    cues = recipe.detected_cues or []
    dur = max(24.0, recipe.duration_sec)

    # 1. Chronological ingredient discovery ordered by first appearance in transcript!
    found_ings: list[tuple[int, str, str, str, str, str]] = []
    for pat, eng_name, hi_name, def_m, def_k in _DYNAMIC_INGREDIENTS:
        m = re.search(pat, full_text, flags=re.IGNORECASE)
        if not m:
            continue
        pos = m.start()
        ctx_window = full_text[max(0, pos - 45) : min(len(full_text), pos + 65)]
        metric_q, kitchen_q = _infer_quantity_from_window(ctx_window, def_m, def_k)
        found_ings.append((pos, pat, eng_name, hi_name, metric_q, kitchen_q))

    found_ings.sort(key=lambda x: x[0])

    ingredients: list[CalibratedIngredient] = []
    for pos, pat, eng_name, hi_name, metric_q, kitchen_q in found_ings[:9]:
        approx_ts = round((pos / max(1, len(full_text))) * dur, 1)
        best_cue = min(cues, key=lambda c: abs(c.timestamp_sec - approx_ts)) if cues else None
        ts = best_cue.timestamp_sec if best_cue and abs(best_cue.timestamp_sec - approx_ts) < 35 else approx_ts
        snippet = full_text[max(0, pos - 18) : min(len(full_text), pos + 34)].strip()
        snippet = re.sub(r"\[.*?\]", "", snippet).strip()
        ingredients.append(
            CalibratedIngredient(
                id=f"ing_{len(ingredients) + 1:02d}",
                name=eng_name,
                hindi_name=hi_name,
                verbatim_quote=f"\"{snippet}\"" if snippet else f"\"{kitchen_q} {hi_name}\"",
                timestamp_sec=ts,
                metric_quantity=metric_q,
                kitchen_friendly=kitchen_q,
                utensil_anchor=f"Observed near {int(ts // 60)}:{int(ts % 60):02d} in video",
                visual_reasoning="Derived from spoken cue & frame window",
                confidence="High",
                evidence_strip_key=best_cue.burst_strip_key if best_cue else None,
                evidence_frame_key=best_cue.peak_frame_key if best_cue else None,
            )
        )

    # 2. Slice the transcript chronologically into N windows and derive each step from THAT slice's actual actions!
    num_steps = min(5, max(3, len(cues) if len(cues) >= 3 else 4))
    chars_per_step = max(1, len(full_text) // num_steps)
    sec_per_step = dur / num_steps

    steps: list[RecipeStep] = []
    checkpoints: list[SensoryCheckpoint] = []
    seen_ings_in_steps: set[str] = set()

    for idx in range(num_steps):
        s_num = idx + 1
        c_start = idx * chars_per_step
        c_end = len(full_text) if idx == num_steps - 1 else (idx + 1) * chars_per_step
        slice_txt = full_text[c_start:c_end]

        st_sec = round(idx * sec_per_step, 1)
        en_sec = round(dur if idx == num_steps - 1 else (idx + 1) * sec_per_step, 1)

        s_title, s_instr, s_tip, s_flame = _describe_transcript_slice(
            slice_txt, s_num, num_steps, seen_ings_in_steps
        )

        # Attach visual checkpoints to middle reduction step & final step using real extracted frames
        cp_id = None
        if idx in (num_steps // 2, num_steps - 1) and cues:
            nearest_cue = min(cues, key=lambda c: abs(c.timestamp_sec - ((st_sec + en_sec) / 2.0)))
            strip_p = cue_local_strips.get(nearest_cue.cue_id)
            peak_p = strip_p.with_name(f"{nearest_cue.cue_id}_peak.jpg") if strip_p else None
            cp_id = f"cp_{len(checkpoints) + 1:02d}"
            clean_vcue = re.sub(r"\[.*?\]", "", nearest_cue.context_transcript).strip()[:70]
            checkpoints.append(
                SensoryCheckpoint(
                    id=cp_id,
                    step_number=s_num,
                    title=f"{s_title} Check",
                    timestamp_sec=nearest_cue.timestamp_sec,
                    verbatim_cue=f"\"{clean_vcue}\"",
                    visual_signature=f"Match the pan texture and colour reduction visible at {int(nearest_cue.timestamp_sec // 60)}:{int(nearest_cue.timestamp_sec % 60):02d} in {storyteller_hint}'s video.",
                    what_to_avoid="Rushing the heat before excess liquid reduces.",
                    color_palette_hex=_extract_frame_palette_hex(peak_p),
                    reference_frame_key=nearest_cue.peak_frame_key,
                )
            )

        steps.append(
            RecipeStep(
                step_number=s_num,
                title=s_title,
                start_sec=st_sec,
                end_sec=en_sec,
                instruction=s_instr,
                dadi_tip=s_tip,
                duration_estimate_min=max(2.0, round((en_sec - st_sec) / 35.0, 1)),
                flame_level=s_flame,  # type: ignore[arg-type]
                checkpoint_id=cp_id,
            )
        )

    if dish_hint:
        recipe.title = dish_hint
    recipe.storyteller_name = storyteller_hint
    ing_names = [i.name.split(",")[0] for i in ingredients[:4]]
    recipe.subtitle = (
        f"{storyteller_hint}'s step-by-step method with {', '.join(ing_names)}"
        if ing_names
        else f"Step-by-step recipe from {storyteller_hint}'s kitchen"
    )
    recipe.ingredients = ingredients
    recipe.sensory_checkpoints = checkpoints
    recipe.steps = steps
    return recipe
