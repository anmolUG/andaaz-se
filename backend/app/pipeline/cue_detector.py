from __future__ import annotations
import re
from app.models.schemas import DetectedCue, TranscriptWord


# Hinglish (Latin), Hindi (Devanagari), and English vague measurement triggers
MEASURE_PATTERNS: list[tuple[str, str]] = [
    (r"\b(thod[ai]|थोड़ा|थोड़ी|थोडे)\b", "thoda sa (vague quantity)"),
    (r"\b(andaaz|andaz|अंदाज़|अंदाज)\b", "andaaz se (eyeballed measure)"),
    (r"\b(itn[ai]|इतना|इतनी)\b", "itna (deictic hand/spoon gesture)"),
    (r"\b(chammach|chamach|चम्मच|karchi|करछी)\b", "spoon/ladle scoop"),
    (r"\b(katori|कटोरी|cup|कप|glass|गिलास)\b", "vessel pour"),
    (r"\b(mutthi|मुट्ठी|handful)\b", "ek mutthi (handful)"),
    (r"\b(chutki|चुटकी|pinch)\b", "chutki bhar (pinch)"),
    (r"\b(dal|daal|daalo|डाल|डालो|pour|add)\b", "addition action"),
    (r"\b(little|some|bit|splash|drizzle)\b", "imprecise English measure"),
]

# Visual/sensory state cues indicating doneness, texture, or heat transitions
SENSORY_PATTERNS: list[tuple[str, str]] = [
    (r"\b(dekho|dekhiye|देखो|देखिए|aisa|ऐसा|aisi|ऐसी)\b", "dekho aisa (visual pointer)"),
    (r"\b(rang|रंग|color|colour|laal|लाल|golden|सुनहरा|brown)\b", "color shift checkpoint"),
    (r"\b(sookh|सूख|paani|पानी|moisture|evaporat|dry)\b", "moisture reduction cue"),
    (r"\b(ghee|घी|kinare|किनारे|chhod|छोड़|glossy|shine)\b", "fat separation / sheen cue"),
    (r"\b(gaadh[ai]|गाढ़ा|गाढ़ी|thick|rabdi|khoya|मावा)\b", "reduction / thickening cue"),
    (r"\b(khushboo|खुशबू|महक|aroma|bhun|भून|भुन)\b", "roasting aroma & texture cue"),
    (r"\b(bubble|उबाल|boil|simmer)\b", "simmer / bubble state"),
]


def _normalize_token(token: str) -> str:
    return re.sub(r"[^\w\u0900-\u097F]", "", token.lower())


def detect_multimodal_cues(
    words: list[TranscriptWord],
    video_duration_sec: float,
    min_gap_sec: float | None = None,
    max_cues: int = 6,
) -> list[DetectedCue]:
    """
    Scans word-level timestamps to locate exact moments where the cook uses deictic gestures
    ('thoda sa', 'itna', 'andaaz se') or points out visual doneness states ('dekho jab paani sookh jaye').
    Spreads cues proportionally across longer videos so timeline pins cover start-to-finish cleanly.
    """
    effective_gap = min_gap_sec if min_gap_sec is not None else max(4.0, round(video_duration_sec / (max_cues + 1.5), 1))
    raw_hits: list[tuple[float, str, str, int]] = []

    for idx, item in enumerate(words):
        norm = _normalize_token(item.word)
        if not norm:
            continue

        # Build a 3-word lookahead phrase for compound triggers like 'thoda sa' or 'ghee chhodne'
        phrase_tokens = [_normalize_token(w.word) for w in words[idx : min(len(words), idx + 3)]]
        phrase = " ".join(t for t in phrase_tokens if t)

        matched_sensory = False
        for pattern, label in SENSORY_PATTERNS:
            if re.search(pattern, norm) or re.search(pattern, phrase):
                raw_hits.append((item.start_sec, "SENSORY_CUE", f"{item.word} ({label})", idx))
                matched_sensory = True
                break

        if matched_sensory:
            continue

        for pattern, label in MEASURE_PATTERNS:
            if re.search(pattern, norm) or re.search(pattern, phrase):
                raw_hits.append((item.start_sec, "MEASURE_CUE", f"{item.word} ({label})", idx))
                break

    # Merge nearby hits so a sentence like 'ab andaaz se thoda sa ghee daalo' creates one focused burst
    merged: list[DetectedCue] = []
    for ts, cue_type, label, word_idx in raw_hits:
        if merged and abs(ts - merged[-1].timestamp_sec) < effective_gap:
            # Upgrade ACTION_ANCHOR/MEASURE_CUE specificity if needed
            if cue_type == "SENSORY_CUE" and merged[-1].cue_type != "SENSORY_CUE":
                merged[-1].cue_type = "SENSORY_CUE"
            if label.split(" ")[0].lower() not in merged[-1].trigger_phrase.lower():
                merged[-1].trigger_phrase += f" + {label.split(' ')[0]}"
            continue

        ctx_start = max(0, word_idx - 7)
        ctx_end = min(len(words), word_idx + 12)
        context_str = " ".join(w.word for w in words[ctx_start:ctx_end])

        win_start = round(max(0.0, ts - 1.2), 2)
        win_end = round(min(max(video_duration_sec, ts + 1.0), ts + 2.8), 2)

        merged.append(
            DetectedCue(
                cue_id=f"cue_{len(merged) + 1:02d}",
                cue_type=cue_type,  # type: ignore[arg-type]
                trigger_phrase=label,
                context_transcript=context_str,
                timestamp_sec=round(ts, 2),
                window_start_sec=win_start,
                window_end_sec=win_end,
            )
        )

    # Ensure silent visual transitions are never missed by adding baseline anchors every ~14s where sparse
    covered_times = [c.timestamp_sec for c in merged]
    anchor_step = max(12.0, round(video_duration_sec / max_cues, 1))
    anchor_t = min(6.0, max(1.0, video_duration_sec * 0.15))
    while anchor_t < max(video_duration_sec - 2.0, 5.0) and len(merged) < max_cues:
        if all(abs(anchor_t - ct) > (effective_gap * 0.9) for ct in covered_times):
            nearby_words = [w.word for w in words if abs(w.start_sec - anchor_t) <= 5.0]
            merged.append(
                DetectedCue(
                    cue_id=f"cue_{len(merged) + 1:02d}",
                    cue_type="ACTION_ANCHOR",
                    trigger_phrase="visual cooking transition",
                    context_transcript=" ".join(nearby_words) or "(cooking action)",
                    timestamp_sec=round(anchor_t, 2),
                    window_start_sec=round(max(0.0, anchor_t - 1.2), 2),
                    window_end_sec=round(min(video_duration_sec, anchor_t + 2.4), 2),
                )
            )
            covered_times.append(anchor_t)
        anchor_t += anchor_step

    merged.sort(key=lambda c: c.timestamp_sec)
    selected = merged[:max_cues]
    for i, cue in enumerate(selected, start=1):
        cue.cue_id = f"cue_{i:02d}"
    return selected
