"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Camera,
  Clock,
  Mic,
  Plus,
  Scale,
  Trash2,
  Users,
  Volume2,
} from "lucide-react";
import CompileVideoModal from "@/components/CompileVideoModal";
import { deleteRecipe, fetchRecipes } from "@/lib/api";
import { CompiledRecipe } from "@/lib/types";

export default function AndaazSeLandingPage() {
  const router = useRouter();
  const [recipes, setRecipes] = useState<CompiledRecipe[]>([]);
  const [loading, setLoading] = useState(true);
  const [compileModalOpen, setCompileModalOpen] = useState(false);

  const loadRecipes = () => {
    setLoading(true);
    fetchRecipes()
      .then((list) => setRecipes(list))
      .catch(() => setRecipes([]))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadRecipes();
  }, []);

  const handleDelete = async (e: React.MouseEvent, recipeId: string) => {
    e.preventDefault();
    e.stopPropagation();
    try {
      await deleteRecipe(recipeId);
      setRecipes((prev) => prev.filter((r) => r.recipe_id !== recipeId));
    } catch {}
  };

  return (
    <div className="min-h-screen bg-[#FAF8F5] text-stone-900 flex flex-col">
      {/* Minimal Top Navigation */}
      <header className="bg-white/90 backdrop-blur border-b border-stone-200/80 sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-halwa-500 text-white flex items-center justify-center font-serif font-bold text-base">
              अं
            </div>
            <span className="font-serif text-lg font-bold tracking-tight">
              Andaaz Se
            </span>
          </Link>

          <div className="flex items-center gap-6">
            <a
              href="#recipes"
              className="hidden sm:inline text-xs font-semibold text-stone-600 hover:text-stone-900 transition"
            >
              Recipe Library
            </a>
            <button
              type="button"
              onClick={() => setCompileModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-xs font-semibold transition"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>Create Recipe</span>
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1">
        {/* Editorial Hero Section */}
        <section className="max-w-6xl mx-auto px-4 sm:px-6 pt-16 pb-16 sm:pt-24 sm:pb-20">
          <div className="grid lg:grid-cols-12 gap-12 items-center">
            <div className="lg:col-span-7 space-y-6">
              <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-stone-200/70 text-stone-700 text-xs font-medium">
                <span>अंदाज़ से · Preserving heirloom home cooking</span>
              </div>

              <h1 className="font-serif text-4xl sm:text-5xl lg:text-[54px] font-bold text-stone-900 tracking-tight leading-[1.12]">
                Turn family cooking videos into recipes anyone can follow.
              </h1>

              <p className="text-base sm:text-lg text-stone-600 leading-relaxed max-w-xl">
                Grandmothers rarely measure in grams—they say{" "}
                <span className="italic text-stone-800">
                  &ldquo;put a little ghee&rdquo;
                </span>{" "}
                or{" "}
                <span className="italic text-stone-800">
                  &ldquo;stir until it looks like this.&rdquo;
                </span>{" "}
                Andaaz Se watches their video alongside their words to write
                exact spoon &amp; gram quantities, clear steps, and visual pan
                checks.
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setCompileModalOpen(true)}
                  className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-halwa-500 hover:bg-halwa-600 text-white text-sm font-semibold shadow-sm transition"
                >
                  <span>Convert a Cooking Video</span>
                  <ArrowRight className="w-4 h-4" />
                </button>
                <a
                  href="#recipes"
                  className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-white border border-stone-200 hover:bg-stone-50 text-stone-800 text-sm font-semibold transition"
                >
                  Explore Recipes
                </a>
              </div>
            </div>

            {/* Clean Visual Preview Card (Right Hero Showcase) */}
            <div className="lg:col-span-5">
              <div className="rounded-2xl bg-white border border-stone-200/90 shadow-lg p-6 space-y-5">
                <div className="flex items-center justify-between border-b border-stone-100 pb-4">
                  <div>
                    <div className="text-[11px] font-medium text-halwa-600">
                      Translated Measurement Preview
                    </div>
                    <div className="font-serif text-lg font-bold text-stone-900">
                      Winter Gajar ka Halwa
                    </div>
                  </div>
                  <span className="text-xs px-2.5 py-1 rounded-md bg-stone-100 text-stone-600 font-medium">
                    45 mins
                  </span>
                </div>

                <div className="space-y-3 text-sm">
                  <div className="rounded-xl bg-stone-50 p-3.5 flex items-center justify-between gap-3">
                    <div>
                      <div className="font-medium text-stone-900">
                        Pure Desi Ghee
                      </div>
                      <div className="text-xs italic text-stone-500">
                        &ldquo;andaaz se thoda sa ghee…&rdquo;
                      </div>
                    </div>
                    <span className="font-semibold text-stone-900 bg-white px-3 py-1 rounded-lg border border-stone-200 text-xs shrink-0">
                      3 tbsp · 45 ml
                    </span>
                  </div>

                  <div className="rounded-xl bg-stone-50 p-3.5 flex items-center justify-between gap-3">
                    <div>
                      <div className="font-medium text-stone-900">
                        Full-Cream Milk
                      </div>
                      <div className="text-xs italic text-stone-500">
                        &ldquo;itna doodh ki gajar doob jaye…&rdquo;
                      </div>
                    </div>
                    <span className="font-semibold text-stone-900 bg-white px-3 py-1 rounded-lg border border-stone-200 text-xs shrink-0">
                      2 cups · 500 ml
                    </span>
                  </div>

                  <div className="rounded-xl bg-stone-50 p-3.5 flex items-center justify-between gap-3">
                    <div>
                      <div className="font-medium text-stone-900">
                        Cardamom &amp; Nuts
                      </div>
                      <div className="text-xs italic text-stone-500">
                        &ldquo;chutki bhar elaichi, ek mutthi kaju…&rdquo;
                      </div>
                    </div>
                    <span className="font-semibold text-stone-900 bg-white px-3 py-1 rounded-lg border border-stone-200 text-xs shrink-0">
                      5 pods · 32 g
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* 3-Column Feature Strip */}
        <section className="border-y border-stone-200/80 bg-white">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-14 grid md:grid-cols-3 gap-8">
            <div className="space-y-2.5">
              <div className="w-9 h-9 rounded-xl bg-stone-100 text-stone-800 flex items-center justify-center">
                <Scale className="w-4 h-4" />
              </div>
              <h3 className="font-serif text-lg font-bold text-stone-900">
                Exact Everyday Quantities
              </h3>
              <p className="text-sm text-stone-600 leading-relaxed">
                Converts casual pours, pinches, and handfuls into spoons, cups,
                and gram weights—while keeping the elder&apos;s original words
                one tap away.
              </p>
            </div>

            <div className="space-y-2.5">
              <div className="w-9 h-9 rounded-xl bg-stone-100 text-stone-800 flex items-center justify-center">
                <Camera className="w-4 h-4" />
              </div>
              <h3 className="font-serif text-lg font-bold text-stone-900">
                Visual Pan Checkpoints
              </h3>
              <p className="text-sm text-stone-600 leading-relaxed">
                Captures key visual turning points—like when carrot moisture
                dries or ghee separates at the rim—so you can snap a photo of
                your pan to check readiness.
              </p>
            </div>

            <div className="space-y-2.5">
              <div className="w-9 h-9 rounded-xl bg-stone-100 text-stone-800 flex items-center justify-center">
                <Volume2 className="w-4 h-4" />
              </div>
              <h3 className="font-serif text-lg font-bold text-stone-900">
                Hands-Free Kitchen Voice
              </h3>
              <p className="text-sm text-stone-600 leading-relaxed">
                Reads steps aloud and responds to voice commands when your hands
                are busy stirring or kneading, so you never have to touch your
                screen.
              </p>
            </div>
          </div>
        </section>

        {/* Recipe Collection Grid */}
        <section
          id="recipes"
          className="max-w-6xl mx-auto px-4 sm:px-6 py-16 space-y-8"
        >
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
            <div>
              <h2 className="font-serif text-2xl sm:text-3xl font-bold text-stone-900">
                Kitchen Library
              </h2>
              <p className="text-sm text-stone-500 mt-1">
                Select a compiled recipe to watch the video, check ingredients,
                and cook along.
              </p>
            </div>

            <button
              type="button"
              onClick={() => setCompileModalOpen(true)}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl border border-stone-200 bg-white hover:bg-stone-50 text-stone-800 text-xs font-semibold transition self-start sm:self-auto"
            >
              <Plus className="w-3.5 h-3.5" />
              Add from Video
            </button>
          </div>

          {loading ? (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
              {[1, 2, 3].map((n) => (
                <div
                  key={n}
                  className="h-72 rounded-2xl bg-white border border-stone-200 animate-pulse"
                />
              ))}
            </div>
          ) : recipes.length === 0 ? (
            <div className="rounded-2xl bg-white border border-stone-200 p-12 text-center space-y-3">
              <p className="text-sm text-stone-600">
                No recipes loaded yet—make sure the backend server is running.
              </p>
              <button
                type="button"
                onClick={loadRecipes}
                className="px-4 py-2 rounded-xl bg-stone-900 text-white text-xs font-semibold"
              >
                Reload Library
              </button>
            </div>
          ) : (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
              {recipes.map((r) => {
                const coverImg =
                  r.sensory_checkpoints[r.sensory_checkpoints.length - 1]
                    ?.reference_frame_url ||
                  r.detected_cues[r.detected_cues.length - 1]?.peak_frame_url ||
                  null;

                return (
                  <Link
                    key={r.recipe_id}
                    href={`/recipes/${r.recipe_id}`}
                    className="group rounded-2xl bg-white border border-stone-200/90 overflow-hidden shadow-2xs hover:shadow-md hover:border-stone-300 transition flex flex-col justify-between"
                  >
                    <div>
                      <div className="relative h-44 bg-stone-100 overflow-hidden">
                        {coverImg ? (
                          <img
                            src={coverImg}
                            alt={r.title}
                            className="w-full h-full object-cover group-hover:scale-[1.03] transition duration-300"
                          />
                        ) : (
                          <div className="w-full h-full bg-gradient-to-br from-[#FBF5EC] to-[#EFE0C9] flex flex-col items-center justify-center gap-2 text-halwa-600">
                            <div className="w-10 h-10 rounded-full bg-white/80 flex items-center justify-center shadow-2xs">
                              <Mic className="w-4 h-4" />
                            </div>
                            <span className="text-[11px] font-semibold tracking-wide text-stone-600">
                              Voice Recipe
                            </span>
                          </div>
                        )}
                        {!r.is_featured && (
                          <button
                            type="button"
                            title="Delete recipe"
                            onClick={(e) => handleDelete(e, r.recipe_id)}
                            className="absolute top-3 right-3 p-1.5 rounded-lg bg-white/90 hover:bg-white text-stone-500 hover:text-red-600 shadow-xs transition"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        )}
                      </div>

                      <div className="p-5 space-y-2">
                        <div className="text-xs font-medium text-halwa-600">
                          {r.storyteller_name}
                        </div>
                        <h3 className="font-serif text-lg font-bold text-stone-900 group-hover:text-halwa-600 transition line-clamp-2">
                          {r.title}
                        </h3>
                        {r.subtitle && (
                          <p className="text-xs text-stone-500 line-clamp-2 leading-relaxed">
                            {r.subtitle}
                          </p>
                        )}
                      </div>
                    </div>

                    <div className="px-5 py-3.5 border-t border-stone-100 flex items-center justify-between text-xs text-stone-500">
                      <div className="flex items-center gap-3.5">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="w-3.5 h-3.5" />
                          {r.total_time_min}m
                        </span>
                        <span className="inline-flex items-center gap-1">
                          <Users className="w-3.5 h-3.5" />
                          {r.servings}
                        </span>
                      </div>
                      <span className="font-semibold text-stone-800 group-hover:translate-x-0.5 transition-transform inline-flex items-center gap-1">
                        Open
                        <ArrowRight className="w-3.5 h-3.5" />
                      </span>
                    </div>
                  </Link>
                );
              })}
            </div>
          )}
        </section>
      </main>

      {/* Subtle Footer */}
      <footer className="border-t border-stone-200/70 bg-white py-6">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 flex items-center justify-between text-xs text-stone-400">
          <span>Andaaz Se · Heirloom family recipes made repeatable</span>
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
    </div>
  );
}
