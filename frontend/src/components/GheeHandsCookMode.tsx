"use client";

import React, { useEffect, useState } from "react";
import {
  Camera,
  ChevronLeft,
  ChevronRight,
  Loader2,
  Mic,
  MicOff,
  Send,
  Volume2,
  X,
} from "lucide-react";
import { askKitchenVoice } from "@/lib/api";
import { CompiledRecipe, SensoryCheckpoint } from "@/lib/types";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  recipe: CompiledRecipe;
  onOpenPanCheck: (cp: SensoryCheckpoint) => void;
}

export default function GheeHandsCookMode({
  isOpen,
  onClose,
  recipe,
  onOpenPanCheck,
}: Props) {
  const [stepIdx, setStepIdx] = useState(0);
  const [handsFreeListening, setHandsFreeListening] = useState(false);
  const [question, setQuestion] = useState("");
  const [qaLoading, setQaLoading] = useState(false);
  const [qaAnswer, setQaAnswer] = useState<string | null>(null);

  const steps = recipe.steps;
  const currentStep = steps[stepIdx] || steps[0];
  const linkedCheckpoint = recipe.sensory_checkpoints.find(
    (cp) =>
      cp.id === currentStep?.checkpoint_id ||
      cp.step_number === currentStep?.step_number
  );

  const speakCurrentStep = (idx: number) => {
    const st = steps[idx];
    if (!st) return;
    if (st.voice_audio_url) {
      new Audio(st.voice_audio_url).play().catch(() => {});
      return;
    }
    if (typeof window !== "undefined" && "speechSynthesis" in window) {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(
        `Step ${st.step_number}: ${st.title}. ${st.instruction}`
      );
      utter.lang = "en-IN";
      utter.rate = 0.96;
      window.speechSynthesis.speak(utter);
    }
  };

  useEffect(() => {
    if (!isOpen || !handsFreeListening || typeof window === "undefined") return;
    const SpeechRec =
      (window as unknown as Record<string, unknown>).SpeechRecognition ||
      (window as unknown as Record<string, unknown>).webkitSpeechRecognition;
    if (!SpeechRec) return;

    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const recognition = new (SpeechRec as any)();
    recognition.continuous = true;
    recognition.lang = "en-IN";
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    recognition.onresult = (ev: any) => {
      const last = ev.results[ev.results.length - 1];
      const phrase = String(last[0]?.transcript || "").toLowerCase();
      if (phrase.includes("next") || phrase.includes("aage")) {
        setStepIdx((prev) => {
          const nxt = Math.min(steps.length - 1, prev + 1);
          speakCurrentStep(nxt);
          return nxt;
        });
      } else if (phrase.includes("back") || phrase.includes("peeche")) {
        setStepIdx((prev) => {
          const prv = Math.max(0, prev - 1);
          speakCurrentStep(prv);
          return prv;
        });
      } else if (phrase.includes("repeat") || phrase.includes("dobara")) {
        speakCurrentStep(stepIdx);
      }
    };
    recognition.start();
    return () => {
      try {
        recognition.stop();
      } catch {}
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen, handsFreeListening, stepIdx]);

  if (!isOpen || !currentStep) return null;

  const handleAsk = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!question.trim()) return;
    setQaLoading(true);
    try {
      const res = await askKitchenVoice({
        recipeId: recipe.recipe_id,
        question,
        currentStep: currentStep.step_number,
      });
      setQaAnswer(res.answer);
      if (res.audio_url) {
        new Audio(res.audio_url).play().catch(() => {});
      } else if ("speechSynthesis" in window) {
        const u = new SpeechSynthesisUtterance(res.answer);
        u.lang = "en-IN";
        window.speechSynthesis.speak(u);
      }
    } catch {
      setQaAnswer("Sorry, couldn't answer right now.");
    } finally {
      setQaLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-40 bg-stone-950 text-white flex flex-col">
      <div className="px-6 py-4 border-b border-white/10 flex items-center justify-between gap-3">
        <div>
          <div className="text-xs text-stone-400">{recipe.title}</div>
          <div className="text-sm font-semibold">
            Step {currentStep.step_number} of {steps.length}
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <button
            type="button"
            onClick={() => setHandsFreeListening((v) => !v)}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border transition ${
              handsFreeListening
                ? "bg-emerald-500/20 border-emerald-400 text-emerald-200"
                : "bg-white/5 border-white/15 text-stone-300"
            }`}
          >
            {handsFreeListening ? (
              <>
                <Mic className="w-3.5 h-3.5 text-emerald-400" />
                Voice On (&ldquo;Next&rdquo; / &ldquo;Repeat&rdquo;)
              </>
            ) : (
              <>
                <MicOff className="w-3.5 h-3.5" />
                Voice Control
              </>
            )}
          </button>

          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl bg-white/10 hover:bg-white/15 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-10 max-w-3xl w-full mx-auto flex flex-col justify-between gap-8">
        <div className="space-y-6">
          <div className="flex items-center gap-3 text-xs text-stone-400">
            <span>{currentStep.flame_level} heat</span>
            <span>•</span>
            <span>About {currentStep.duration_estimate_min} min</span>
          </div>

          <h3 className="font-serif text-3xl sm:text-4xl font-bold leading-tight">
            {currentStep.title}
          </h3>

          <p className="text-lg sm:text-2xl text-stone-200 leading-relaxed">
            {currentStep.instruction}
          </p>

          {currentStep.dadi_tip && (
            <p className="text-sm text-amber-200/90 bg-amber-500/10 border border-amber-400/20 rounded-xl px-4 py-3">
              <strong>Tip:</strong> {currentStep.dadi_tip}
            </p>
          )}

          {linkedCheckpoint && (
            <button
              type="button"
              onClick={() => onOpenPanCheck(linkedCheckpoint)}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/10 hover:bg-white/15 text-white text-xs font-semibold transition"
            >
              <Camera className="w-4 h-4" />
              Compare My Pan ({linkedCheckpoint.title})
            </button>
          )}
        </div>

        <div className="space-y-4 pt-4 border-t border-white/10">
          <form onSubmit={handleAsk} className="flex gap-2">
            <input
              type="text"
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask a quick question about this recipe…"
              className="flex-1 rounded-xl bg-white/10 border border-white/10 px-4 py-2.5 text-sm text-white placeholder:text-stone-400 focus:outline-none focus:border-white/30"
            />
            <button
              type="submit"
              disabled={qaLoading}
              className="px-4 py-2.5 rounded-xl bg-white text-stone-900 text-xs font-semibold transition"
            >
              {qaLoading ? (
                <Loader2 className="w-4 h-4 animate-spin" />
              ) : (
                <Send className="w-4 h-4" />
              )}
            </button>
          </form>

          {qaAnswer && (
            <div className="rounded-xl bg-white/10 px-4 py-3 text-sm text-stone-200">
              {qaAnswer}
            </div>
          )}

          <div className="grid grid-cols-3 gap-3">
            <button
              type="button"
              disabled={stepIdx === 0}
              onClick={() => {
                const prv = Math.max(0, stepIdx - 1);
                setStepIdx(prv);
                speakCurrentStep(prv);
              }}
              className="py-3.5 rounded-xl bg-white/10 hover:bg-white/15 disabled:opacity-30 flex items-center justify-center gap-1.5 font-semibold text-sm transition"
            >
              <ChevronLeft className="w-4 h-4" />
              Back
            </button>

            <button
              type="button"
              onClick={() => speakCurrentStep(stepIdx)}
              className="py-3.5 rounded-xl bg-halwa-500 hover:bg-halwa-600 flex items-center justify-center gap-2 font-semibold text-sm transition"
            >
              <Volume2 className="w-4 h-4" />
              Read Aloud
            </button>

            <button
              type="button"
              disabled={stepIdx === steps.length - 1}
              onClick={() => {
                const nxt = Math.min(steps.length - 1, stepIdx + 1);
                setStepIdx(nxt);
                speakCurrentStep(nxt);
              }}
              className="py-3.5 rounded-xl bg-white/10 hover:bg-white/15 disabled:opacity-30 flex items-center justify-center gap-1.5 font-semibold text-sm transition"
            >
              Next
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
