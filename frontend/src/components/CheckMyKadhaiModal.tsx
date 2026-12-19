"use client";

import React, { useState } from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  Clock,
  Loader2,
  Volume2,
  X,
} from "lucide-react";
import { verifyPanPhoto } from "@/lib/api";
import { PanVerifyResult, SensoryCheckpoint } from "@/lib/types";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  recipeId: string;
  recipeTitle: string;
  storytellerName: string;
  checkpoint: SensoryCheckpoint | null;
}

export default function CheckMyKadhaiModal({
  isOpen,
  onClose,
  recipeId,
  storytellerName,
  checkpoint,
}: Props) {
  const [userFile, setUserFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<PanVerifyResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen || !checkpoint) return null;

  const onSelectFile = (f: File | null) => {
    setUserFile(f);
    setResult(null);
    setError(null);
    setPreviewUrl(f ? URL.createObjectURL(f) : null);
  };

  const runVerification = async () => {
    if (!userFile) return;
    setLoading(true);
    setError(null);
    try {
      const verdict = await verifyPanPhoto({
        recipeId,
        checkpointId: checkpoint.id,
        photo: userFile,
      });
      setResult(verdict);
      if (verdict.voice_feedback_url) {
        new Audio(verdict.voice_feedback_url).play().catch(() => {});
      } else if (
        typeof window !== "undefined" &&
        "speechSynthesis" in window &&
        verdict.voice_feedback_text
      ) {
        const u = new SpeechSynthesisUtterance(verdict.voice_feedback_text);
        u.lang = "en-IN";
        window.speechSynthesis.speak(u);
      }
    } catch (err: unknown) {
      setError(
        err instanceof Error ? err.message : "Could not check your photo."
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-white border border-stone-200 rounded-2xl max-w-2xl w-full shadow-2xl overflow-hidden">
        <div className="px-6 py-4 border-b border-stone-100 flex items-center justify-between">
          <div>
            <h2 className="font-serif text-lg font-bold text-stone-900">
              {checkpoint.title}
            </h2>
            <p className="text-xs text-stone-500">
              Compare your pan with {storytellerName}&apos;s video
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-stone-400 hover:text-stone-700 hover:bg-stone-100 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5">
          <div className="grid sm:grid-cols-2 gap-4">
            <div className="space-y-2">
              <div className="text-xs font-medium text-stone-500">
                Target look
              </div>
              {checkpoint.reference_frame_url ? (
                <img
                  src={checkpoint.reference_frame_url}
                  alt={checkpoint.title}
                  className="w-full h-44 object-cover rounded-xl border border-stone-200"
                />
              ) : (
                <div className="w-full h-44 rounded-xl bg-stone-100 flex items-center justify-center text-xs text-stone-400">
                  Reference photo
                </div>
              )}
              <p className="text-xs text-stone-600 leading-relaxed">
                {checkpoint.visual_signature}
              </p>
            </div>

            <div className="space-y-2 flex flex-col justify-between">
              <div>
                <div className="text-xs font-medium text-stone-500 mb-2">
                  Your pan
                </div>
                {previewUrl ? (
                  <img
                    src={previewUrl}
                    alt="Your pan"
                    className="w-full h-44 object-cover rounded-xl border border-stone-200"
                  />
                ) : (
                  <label className="cursor-pointer w-full h-44 rounded-xl border border-dashed border-stone-300 bg-stone-50 hover:bg-stone-100 transition flex flex-col items-center justify-center gap-2 p-4 text-center">
                    <Camera className="w-6 h-6 text-stone-400" />
                    <span className="text-xs font-semibold text-stone-700">
                      Upload a photo of your pan
                    </span>
                    <input
                      type="file"
                      accept="image/*"
                      capture="environment"
                      className="hidden"
                      onChange={(e) =>
                        onSelectFile(e.target.files?.[0] || null)
                      }
                    />
                  </label>
                )}
              </div>

              <div className="flex items-center justify-between pt-2">
                <label className="cursor-pointer text-xs font-medium text-stone-500 hover:text-stone-900">
                  {previewUrl ? "Change photo" : ""}
                  <input
                    type="file"
                    accept="image/*"
                    className="hidden"
                    onChange={(e) => onSelectFile(e.target.files?.[0] || null)}
                  />
                </label>
                <button
                  type="button"
                  disabled={!userFile || loading}
                  onClick={runVerification}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-stone-900 hover:bg-stone-800 disabled:opacity-40 text-white text-xs font-semibold transition"
                >
                  {loading ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      Checking…
                    </>
                  ) : (
                    "Check Readiness"
                  )}
                </button>
              </div>
            </div>
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">
              {error}
            </div>
          )}

          {result && (
            <div className="rounded-xl bg-stone-50 border border-stone-200 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  {result.verdict === "READY" ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                  ) : result.verdict === "WATCH_HEAT" ? (
                    <AlertTriangle className="w-5 h-5 text-amber-600" />
                  ) : (
                    <Clock className="w-5 h-5 text-halwa-500" />
                  )}
                  <span className="font-semibold text-sm text-stone-900">
                    {result.headline}
                  </span>
                </div>
                {result.voice_feedback_url && (
                  <button
                    type="button"
                    onClick={() =>
                      new Audio(result.voice_feedback_url!).play().catch(() => {})
                    }
                    className="inline-flex items-center gap-1 text-xs font-medium text-stone-600 hover:text-stone-900"
                  >
                    <Volume2 className="w-3.5 h-3.5" />
                    Listen
                  </button>
                )}
              </div>

              <p className="text-xs text-stone-700 leading-relaxed">
                <strong>What to do next:</strong> {result.next_action}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
