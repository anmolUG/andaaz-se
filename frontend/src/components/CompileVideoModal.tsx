"use client";

import React, { useRef, useState } from "react";
import {
  AlertCircle,
  Film,
  Link2,
  Loader2,
  Upload,
  Video,
  X,
} from "lucide-react";
import {
  fetchRecipe,
  importYoutubeAndCompile,
  uploadAndStartCompilation,
} from "@/lib/api";
import { CompiledRecipe } from "@/lib/types";

interface Props {
  isOpen: boolean;
  onClose: () => void;
  onCompiled: (recipe: CompiledRecipe) => void;
}

const FRIENDLY_STAGE_LABEL: Record<string, { label: string; pct: number }> = {
  QUEUED: { label: "Importing video…", pct: 15 },
  TRANSCRIBING: { label: "Listening to spoken instructions…", pct: 35 },
  EXTRACTING_BURSTS: { label: "Checking pan & spoon moments…", pct: 60 },
  CALIBRATING_AGENT: { label: "Writing exact measurements & steps…", pct: 82 },
  SYNTHESIZING_VOICE: { label: "Preparing voice guide…", pct: 94 },
  READY: { label: "Done!", pct: 100 },
};

export default function CompileVideoModal({
  isOpen,
  onClose,
  onCompiled,
}: Props) {
  const [sourceMode, setSourceMode] = useState<"file" | "youtube">("file");
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dishHint, setDishHint] = useState("");
  const [storytellerName, setStorytellerName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [statusKey, setStatusKey] = useState<string>("QUEUED");
  const [error, setError] = useState<string | null>(null);

  const [isRecording, setIsRecording] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const previewVideoRef = useRef<HTMLVideoElement | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  if (!isOpen) return null;

  const startCameraRecording = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: true,
      });
      if (previewVideoRef.current) {
        previewVideoRef.current.srcObject = stream;
        previewVideoRef.current.play().catch(() => {});
      }
      chunksRef.current = [];
      const recorder = new MediaRecorder(stream);
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: "video/webm" });
        setFile(
          new File([blob], "kitchen_recording.webm", { type: "video/webm" })
        );
        stream.getTracks().forEach((t) => t.stop());
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setIsRecording(true);
    } catch {
      setError("Camera access was denied. Please upload a video file instead.");
    }
  };

  const stopCameraRecording = () => {
    mediaRecorderRef.current?.stop();
    setIsRecording(false);
  };

  const handleCompile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (sourceMode === "file" && !file) {
      setError("Please choose or record a cooking video.");
      return;
    }
    if (sourceMode === "youtube" && !youtubeUrl.trim()) {
      setError("Please paste a YouTube link.");
      return;
    }

    setError(null);
    setIsSubmitting(true);
    setStatusKey("QUEUED");

    try {
      const recipeId =
        sourceMode === "youtube"
          ? await importYoutubeAndCompile({
              youtubeUrl: youtubeUrl.trim(),
              dishHint,
              storytellerName,
            })
          : await uploadAndStartCompilation({
              file: file!,
              dishHint: dishHint || "Home Recipe",
              storytellerName: storytellerName || "Family Kitchen",
            });

      let attempts = 0;
      while (attempts < 150) {
        await new Promise((r) => setTimeout(r, 2000));
        const latest = await fetchRecipe(recipeId);
        setStatusKey(latest.status);
        if (latest.status === "READY") {
          setIsSubmitting(false);
          onCompiled(latest);
          onClose();
          return;
        }
        if (latest.status === "FAILED") {
          throw new Error(
            latest.error_message || "Could not turn this video into a recipe."
          );
        }
        attempts += 1;
      }
      throw new Error(
        "Still finishing up—refresh the page in a few seconds to see your recipe."
      );
    } catch (err: unknown) {
      setIsSubmitting(false);
      setError(err instanceof Error ? err.message : "Something went wrong.");
    }
  };

  const progress =
    FRIENDLY_STAGE_LABEL[statusKey] || FRIENDLY_STAGE_LABEL.QUEUED;

  return (
    <div className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-lg w-full shadow-2xl border border-stone-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-stone-100 flex items-center justify-between">
          <h2 className="font-serif text-lg font-bold text-stone-900">
            New Recipe from Video
          </h2>
          <button
            type="button"
            onClick={onClose}
            disabled={isSubmitting}
            className="p-1.5 rounded-lg text-stone-400 hover:text-stone-700 hover:bg-stone-100 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <form onSubmit={handleCompile} className="p-6 space-y-4">
          <div className="grid grid-cols-2 gap-1 p-1 rounded-xl bg-stone-100 text-xs font-semibold">
            <button
              type="button"
              onClick={() => setSourceMode("file")}
              className={`py-2 rounded-lg inline-flex items-center justify-center gap-1.5 transition ${
                sourceMode === "file"
                  ? "bg-white text-stone-900 shadow-xs"
                  : "text-stone-500 hover:text-stone-800"
              }`}
            >
              <Upload className="w-3.5 h-3.5" />
              Upload Video
            </button>
            <button
              type="button"
              onClick={() => setSourceMode("youtube")}
              className={`py-2 rounded-lg inline-flex items-center justify-center gap-1.5 transition ${
                sourceMode === "youtube"
                  ? "bg-white text-stone-900 shadow-xs"
                  : "text-stone-500 hover:text-stone-800"
              }`}
            >
              <Link2 className="w-3.5 h-3.5" />
              YouTube Link
            </button>
          </div>

          {sourceMode === "youtube" ? (
            <div>
              <label className="block text-xs font-medium text-stone-600 mb-1.5">
                YouTube URL
              </label>
              <input
                type="url"
                value={youtubeUrl}
                onChange={(e) => setYoutubeUrl(e.target.value)}
                placeholder="https://youtu.be/..."
                className="w-full rounded-xl border border-stone-200 px-3.5 py-2.5 text-sm focus:outline-none focus:border-stone-900"
                required
              />
            </div>
          ) : (
            <div className="rounded-xl border border-dashed border-stone-300 bg-stone-50 p-5 text-center space-y-3">
              {isRecording ? (
                <div className="space-y-3">
                  <video
                    ref={previewVideoRef}
                    muted
                    className="w-full max-h-44 rounded-lg bg-black mx-auto object-cover"
                  />
                  <button
                    type="button"
                    onClick={stopCameraRecording}
                    className="px-4 py-2 rounded-lg bg-halwa-500 text-white text-xs font-semibold"
                  >
                    Stop &amp; Use Recording
                  </button>
                </div>
              ) : (
                <>
                  <Film className="w-6 h-6 mx-auto text-stone-400" />
                  <p className="text-xs text-stone-600">
                    {file
                      ? `${file.name} (${(file.size / (1024 * 1024)).toFixed(1)} MB)`
                      : "MP4, MOV, or WebM from your phone (up to 50 MB)"}
                  </p>
                  <div className="flex items-center justify-center gap-2">
                    <label className="cursor-pointer px-3.5 py-2 rounded-lg bg-stone-900 text-white text-xs font-semibold hover:bg-stone-800 transition">
                      Choose File
                      <input
                        type="file"
                        accept="video/*"
                        className="hidden"
                        onChange={(e) => setFile(e.target.files?.[0] || null)}
                      />
                    </label>
                    <button
                      type="button"
                      onClick={startCameraRecording}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-stone-200 bg-white text-stone-700 text-xs font-semibold hover:bg-stone-100 transition"
                    >
                      <Video className="w-3.5 h-3.5" />
                      Record
                    </button>
                  </div>
                </>
              )}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-medium text-stone-600 mb-1">
                Recipe Name{" "}
                <span className="text-stone-400 font-normal">(optional)</span>
              </label>
              <input
                type="text"
                value={dishHint}
                onChange={(e) => setDishHint(e.target.value)}
                placeholder="e.g. Gajar ka Halwa"
                className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:outline-none focus:border-stone-900"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-stone-600 mb-1">
                Cook&apos;s Name{" "}
                <span className="text-stone-400 font-normal">(optional)</span>
              </label>
              <input
                type="text"
                value={storytellerName}
                onChange={(e) => setStorytellerName(e.target.value)}
                placeholder="e.g. Dadi"
                className="w-full rounded-xl border border-stone-200 px-3 py-2 text-sm focus:outline-none focus:border-stone-900"
              />
            </div>
          </div>

          {/* Clean Consumer Progress Bar (Zero AWS/Cloud Jargon!) */}
          {isSubmitting && (
            <div className="rounded-xl bg-stone-50 border border-stone-200 p-4 space-y-2.5">
              <div className="flex items-center justify-between text-xs font-medium text-stone-700">
                <span className="flex items-center gap-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin text-halwa-500" />
                  {progress.label}
                </span>
                <span className="tabular-nums text-stone-400">
                  {progress.pct}%
                </span>
              </div>
              <div className="h-1.5 w-full bg-stone-200 rounded-full overflow-hidden">
                <div
                  className="h-full bg-halwa-500 rounded-full transition-all duration-500"
                  style={{ width: `${progress.pct}%` }}
                />
              </div>
            </div>
          )}

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs text-red-700 flex items-start gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          <div className="flex items-center justify-end gap-2 pt-2">
            <button
              type="button"
              disabled={isSubmitting}
              onClick={onClose}
              className="px-4 py-2 rounded-xl text-xs font-semibold text-stone-600 hover:bg-stone-100 transition"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="px-5 py-2 rounded-xl bg-halwa-500 hover:bg-halwa-600 disabled:opacity-50 text-white text-xs font-semibold transition"
            >
              {isSubmitting ? "Creating…" : "Create Recipe"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
