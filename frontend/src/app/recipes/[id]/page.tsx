"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  ArrowLeft,
  Camera,
  Check,
  Clock,
  Loader2,
  Play,
  Plus,
  RotateCcw,
  Users,
  Volume2,
} from "lucide-react";
import CheckMyKadhaiModal from "@/components/CheckMyKadhaiModal";
import CompileVideoModal from "@/components/CompileVideoModal";
import GheeHandsCookMode from "@/components/GheeHandsCookMode";
import VideoTimelineStudio, {
  formatSec,
} from "@/components/VideoTimelineStudio";
import { fetchRecipe, retryRecipeCompilation } from "@/lib/api";
import {
  CompiledRecipe,
  MeasureMode,
  SensoryCheckpoint,
} from "@/lib/types";

export default function RecipeDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const recipeId = params?.id || "";

  const [recipe, setRecipe] = useState<CompiledRecipe | null>(null);
  const [measureMode, setMeasureMode] = useState<MeasureMode>("kitchen");
  const [checkedIngs, setCheckedIngs] = useState<Record<string, boolean>>({});
  const [seekTimestamp, setSeekTimestamp] = useState<{
    ts: number;
    nonce: number;
  } | null>(null);

  const [compileModalOpen, setCompileModalOpen] = useState(false);
  const [cookModeOpen, setCookModeOpen] = useState(false);
  const [panCheckTarget, setPanCheckTarget] =
    useState<SensoryCheckpoint | null>(null);
  const [loading, setLoading] = useState(true);
  const [retrying, setRetrying] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRecipe = () => {
    if (!recipeId) return;
    setLoading(true);
    setError(null);
    fetchRecipe(recipeId)
      .then((data) => setRecipe(data))
      .catch(() => setError("Could not load this recipe."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadRecipe();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recipeId]);

  useEffect(() => {
    if (!recipe || recipe.status === "READY" || recipe.status === "FAILED") {
      return;
    }
    const timer = setInterval(() => {
      fetchRecipe(recipe.recipe_id)
        .then((latest) => {
          setRecipe(latest);
          if (latest.status === "READY" || latest.status === "FAILED") {
            setRetrying(false);
          }
        })
        .catch(() => {});
    }, 2500);
    return () => clearInterval(timer);
  }, [recipe]);

  const handleRebuild = async () => {
    if (!recipe) return;
    setRetrying(true);
    try {
      await retryRecipeCompilation({
        recipeId: recipe.recipe_id,
        storytellerName: recipe.storyteller_name,
        dishHint: recipe.title,
      });
      const latest = await fetchRecipe(recipe.recipe_id);
      setRecipe(latest);
    } catch {
      setRetrying(false);
    }
  };

  const jumpToVideoTime = (ts: number) => {
    setSeekTimestamp({ ts, nonce: Date.now() });
  };

  const toggleIngCheck = (id: string) => {
    setCheckedIngs((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <div className="min-h-screen bg-[#FAF8F5] text-stone-900 flex flex-col">
      {/* Top Bar */}
      <header className="bg-white/95 backdrop-blur border-b border-stone-200/80 sticky top-0 z-30">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-4">
            <Link
              href="/"
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-stone-600 hover:text-stone-900 transition"
            >
              <ArrowLeft className="w-4 h-4" />
              All Recipes
            </Link>
            <span className="h-4 w-px bg-stone-200" />
            <Link href="/" className="flex items-center gap-2">
              <div className="w-7 h-7 rounded-lg bg-halwa-500 text-white flex items-center justify-center font-serif font-bold text-sm">
                अं
              </div>
              <span className="font-serif text-base font-bold tracking-tight">
                Andaaz Se
              </span>
            </Link>
          </div>

          <button
            type="button"
            onClick={() => setCompileModalOpen(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-xs font-semibold transition"
          >
            <Plus className="w-3.5 h-3.5" />
            <span>New Recipe</span>
          </button>
        </div>
      </header>

      <main className="flex-1 max-w-5xl w-full mx-auto px-4 sm:px-6 py-8 sm:py-10">
        {loading ? (
          <div className="py-24 text-center text-sm text-stone-400">
            Loading recipe…
          </div>
        ) : error || !recipe ? (
          <div className="rounded-2xl bg-white border border-stone-200 p-10 text-center max-w-md mx-auto space-y-4">
            <p className="text-sm text-stone-600">
              {error || "Recipe not found."}
            </p>
            <div className="flex items-center justify-center gap-3">
              <button
                type="button"
                onClick={loadRecipe}
                className="px-4 py-2 rounded-xl bg-stone-900 text-white text-xs font-semibold"
              >
                Retry
              </button>
              <Link
                href="/"
                className="px-4 py-2 rounded-xl border border-stone-200 text-xs font-semibold text-stone-700"
              >
                Back Home
              </Link>
            </div>
          </div>
        ) : (
          <div className="space-y-8">
            {/* Editorial Title Header */}
            <div className="border-b border-stone-200 pb-6 flex flex-col sm:flex-row sm:items-end justify-between gap-4">
              <div className="space-y-2 max-w-2xl">
                <div className="text-xs font-medium text-halwa-600">
                  By {recipe.storyteller_name} · {recipe.region_style}
                </div>
                <h1 className="font-serif text-3xl sm:text-4xl font-bold text-stone-900 tracking-tight">
                  {recipe.title}
                </h1>
                {recipe.subtitle && (
                  <p className="text-sm sm:text-base text-stone-600 leading-relaxed">
                    {recipe.subtitle}
                  </p>
                )}
                <div className="flex items-center gap-5 pt-1 text-xs text-stone-500">
                  <span className="inline-flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5" />
                    {recipe.total_time_min} mins
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Users className="w-3.5 h-3.5" />
                    {recipe.servings} servings
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => setCookModeOpen(true)}
                className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-halwa-500 hover:bg-halwa-600 text-white text-sm font-semibold shadow-xs transition shrink-0"
              >
                <Volume2 className="w-4 h-4" />
                Start Voice Guide
              </button>
            </div>

            {/* 2-Column Editorial Recipe Layout */}
            <div className="grid lg:grid-cols-12 gap-10 items-start">
              {/* Left: Video + Ingredients */}
              <div className="lg:col-span-5 min-w-0 space-y-8">
                <VideoTimelineStudio
                  recipe={recipe}
                  seekTimestamp={seekTimestamp}
                />

                <section className="space-y-4">
                  <div className="flex items-center justify-between gap-2">
                    <h2 className="font-serif text-xl font-bold text-stone-900">
                      Ingredients
                    </h2>

                    <div className="inline-flex rounded-lg bg-stone-200/70 p-0.5 text-[11px] font-semibold">
                      {(
                        [
                          ["kitchen", "Spoons & Cups"],
                          ["metric", "Grams"],
                          ["dadi", "Spoken"],
                        ] as [MeasureMode, string][]
                      ).map(([mode, label]) => (
                        <button
                          key={mode}
                          type="button"
                          onClick={() => setMeasureMode(mode)}
                          className={`px-2.5 py-1 rounded-md transition ${
                            measureMode === mode
                              ? "bg-white text-stone-900 shadow-2xs"
                              : "text-stone-600 hover:text-stone-900"
                          }`}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <ul className="divide-y divide-stone-200/70 border-t border-b border-stone-200/70">
                    {recipe.ingredients.map((ing) => {
                      const checked = Boolean(checkedIngs[ing.id]);
                      const qty =
                        measureMode === "kitchen"
                          ? ing.kitchen_friendly
                          : measureMode === "metric"
                          ? ing.metric_quantity
                          : ing.verbatim_quote;

                      return (
                        <li key={ing.id} className="py-3 text-sm">
                          <div className="flex items-start justify-between gap-3">
                            <button
                              type="button"
                              onClick={() => toggleIngCheck(ing.id)}
                              className="flex items-start gap-2.5 text-left group min-w-0 flex-1"
                            >
                              <span
                                className={`mt-0.5 w-4 h-4 rounded border flex items-center justify-center shrink-0 transition ${
                                  checked
                                    ? "bg-stone-900 border-stone-900 text-white"
                                    : "border-stone-300 group-hover:border-stone-500"
                                }`}
                              >
                                {checked && <Check className="w-3 h-3" />}
                              </span>
                              <span
                                className={`break-words ${
                                  checked
                                    ? "line-through text-stone-400"
                                    : "text-stone-800 font-medium"
                                }`}
                              >
                                {ing.name}
                              </span>
                            </button>

                            <div className="text-right flex items-center gap-1.5 max-w-[52%]">
                              {measureMode !== "dadi" && (
                                <span
                                  className={`text-xs sm:text-sm break-words ${
                                    checked
                                      ? "text-stone-400"
                                      : "text-stone-600 font-semibold"
                                  }`}
                                >
                                  {qty}
                                </span>
                              )}
                              <button
                                type="button"
                                title={`Jump to ${formatSec(ing.timestamp_sec)} in video`}
                                onClick={() =>
                                  jumpToVideoTime(ing.timestamp_sec)
                                }
                                className="p-1 rounded-md text-stone-400 hover:text-halwa-600 hover:bg-stone-100 transition shrink-0"
                              >
                                <Play className="w-3 h-3" />
                              </button>
                            </div>
                          </div>

                          {measureMode === "dadi" && (
                            <p className="mt-1 pl-6.5 text-xs italic text-stone-500 break-words leading-relaxed">
                              {ing.verbatim_quote}
                            </p>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </section>
              </div>

              {/* Right: Preparation Steps */}
              <section className="lg:col-span-7 min-w-0 space-y-6">
                <h2 className="font-serif text-xl font-bold text-stone-900">
                  Preparation
                </h2>

                {recipe.steps.length === 0 && (
                  <div className="rounded-2xl bg-white border border-stone-200 p-6 space-y-3">
                    {recipe.status !== "READY" && recipe.status !== "FAILED" ? (
                      <div className="flex items-start gap-3">
                        <Loader2 className="w-5 h-5 text-halwa-500 animate-spin shrink-0 mt-0.5" />
                        <div className="space-y-2 flex-1">
                          <div className="text-sm font-semibold text-stone-900">
                            Writing ingredients &amp; preparation steps…
                          </div>
                          <p className="text-xs text-stone-500 leading-relaxed">
                            Listening to {recipe.storyteller_name}&apos;s recording and translating measurements. This page updates automatically in a few seconds.
                          </p>
                          <button
                            type="button"
                            disabled={retrying}
                            onClick={handleRebuild}
                            className="inline-flex items-center gap-1.5 text-xs font-semibold text-halwa-600 hover:text-halwa-700 pt-1"
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                            {retrying ? "Restarting…" : "Taking too long? Restart"}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="space-y-3">
                        <div className="text-sm font-semibold text-stone-900">
                          This recording didn&apos;t finish compiling
                        </div>
                        <p className="text-xs text-stone-500 leading-relaxed">
                          {recipe.error_message ||
                            "Tap below to process this voice recording again and generate the full ingredients and step-by-step guide."}
                        </p>
                        <button
                          type="button"
                          disabled={retrying}
                          onClick={handleRebuild}
                          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-halwa-500 hover:bg-halwa-600 disabled:opacity-50 text-white text-xs font-semibold transition"
                        >
                          <RotateCcw className="w-3.5 h-3.5" />
                          {retrying ? "Processing recording…" : "Generate Steps Now"}
                        </button>
                      </div>
                    )}
                  </div>
                )}

                <ol className="space-y-8">
                  {recipe.steps.map((st) => {
                    const cp = recipe.sensory_checkpoints.find(
                      (c) =>
                        c.id === st.checkpoint_id ||
                        c.step_number === st.step_number
                    );

                    return (
                      <li key={st.step_number} className="space-y-3">
                        <div className="flex items-baseline justify-between gap-4">
                          <h3 className="font-serif text-lg font-bold text-stone-900">
                            <span className="text-halwa-600 mr-2">
                              Step {st.step_number}
                            </span>
                            {st.title}
                          </h3>
                          <button
                            type="button"
                            onClick={() => jumpToVideoTime(st.start_sec)}
                            className="text-xs tabular-nums text-stone-400 hover:text-halwa-600 inline-flex items-center gap-1 shrink-0 transition"
                          >
                            <Play className="w-3 h-3" />
                            {formatSec(st.start_sec)}
                          </button>
                        </div>

                        <p className="text-sm sm:text-[15px] text-stone-700 leading-relaxed">
                          {st.instruction}
                        </p>

                        {st.dadi_tip && (
                          <p className="text-xs text-stone-500 italic pl-3 border-l-2 border-stone-300">
                            {st.dadi_tip}
                          </p>
                        )}

                        {cp && (
                          <div className="pt-1">
                            <div className="rounded-xl bg-white border border-stone-200 p-3 flex items-center justify-between gap-3">
                              <div className="flex items-center gap-3 min-w-0">
                                {cp.reference_frame_url && (
                                  <img
                                    src={cp.reference_frame_url}
                                    alt={cp.title}
                                    onClick={() =>
                                      jumpToVideoTime(cp.timestamp_sec)
                                    }
                                    className="w-14 h-11 rounded-lg object-cover border border-stone-200 shrink-0 cursor-pointer"
                                  />
                                )}
                                <div className="min-w-0">
                                  <div className="text-xs font-semibold text-stone-800 truncate">
                                    {cp.title}
                                  </div>
                                  <p className="text-xs text-stone-500 line-clamp-1">
                                    {cp.visual_signature}
                                  </p>
                                </div>
                              </div>

                              <button
                                type="button"
                                onClick={() => setPanCheckTarget(cp)}
                                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-stone-200 hover:bg-stone-50 text-stone-800 text-xs font-semibold shrink-0 transition"
                              >
                                <Camera className="w-3.5 h-3.5 text-stone-500" />
                                Check Pan
                              </button>
                            </div>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ol>
              </section>
            </div>
          </div>
        )}
      </main>

      <footer className="border-t border-stone-200/70 py-6 mt-12">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 flex items-center justify-between text-xs text-stone-400">
          <span>Andaaz Se · Family recipes made repeatable</span>
          <Link
            href="/architecture"
            className="hover:text-stone-700 transition"
          >
            System Architecture →
          </Link>
        </div>
      </footer>

      <CompileVideoModal
        isOpen={compileModalOpen}
        onClose={() => setCompileModalOpen(false)}
        onCompiled={(newRec) => {
          router.push(`/recipes/${newRec.recipe_id}`);
        }}
      />

      {recipe && (
        <>
          <GheeHandsCookMode
            isOpen={cookModeOpen}
            onClose={() => setCookModeOpen(false)}
            recipe={recipe}
            onOpenPanCheck={(cp) => setPanCheckTarget(cp)}
          />
          <CheckMyKadhaiModal
            isOpen={Boolean(panCheckTarget)}
            onClose={() => setPanCheckTarget(null)}
            recipeId={recipe.recipe_id}
            recipeTitle={recipe.title}
            storytellerName={recipe.storyteller_name}
            checkpoint={panCheckTarget}
          />
        </>
      )}
    </div>
  );
}
