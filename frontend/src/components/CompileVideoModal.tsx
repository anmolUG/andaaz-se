"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Film,
  Link2,
  Loader2,
  Mic,
  RotateCcw,
  Square,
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
  QUEUED: { label: "Uploading recording…", pct: 15 },
  TRANSCRIBING: { label: "Listening to spoken instructions…", pct: 40 },
  EXTRACTING_BURSTS: { label: "Mapping timeline & moments…", pct: 62 },
  CALIBRATING_AGENT: { label: "Writing exact measurements & steps…", pct: 84 },
  SYNTHESIZING_VOICE: { label: "Preparing step-by-step voice guide…", pct: 95 },
  READY: { label: "Done!", pct: 100 },
};

export default function CompileVideoModal({
  isOpen,
  onClose,
  onCompiled,
}: Props) {
  const [sourceMode, setSourceMode] = useState<"voice" | "file" | "youtube">(
    "voice"
  );
  const [youtubeUrl, setYoutubeUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [audioPreviewUrl, setAudioPreviewUrl] = useState<string | null>(null);
  const [dishHint, setDishHint] = useState("");
  const [storytellerName, setStorytellerName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [statusKey, setStatusKey] = useState<string>("QUEUED");
  const [error, setError] = useState<string | null>(null);

  // Recording state (used by both Voice-only and Video camera recording)
  const [isRecording, setIsRecording] = useState(false);
  const [recordSecs, setRecordSecs] = useState(0);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const previewVideoRef = useRef<HTMLVideoElement | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  useEffect(() => {
    if (!isRecording) return;
    const id = setInterval(() => setRecordSecs((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [isRecording]);

  if (!isOpen) return null;

  const resetSelection = (nextMode: "voice" | "file" | "youtube") => {
    if (isRecording) {
      mediaRecorderRef.current?.stop();
      setIsRecording(false);
    }
    setSourceMode(nextMode);
    setFile(null);
    setAudioPreviewUrl(null);
    setError(null);
  };

  const startVoiceRecording = async () => {
    setError(null);
    setFile(null);
    setAudioPreviewUrl(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
        video: false,
      });
      chunksRef.current = [];
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";
      const recorder = new MediaRecorder(stream, { mimeType });
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: "audio/webm" });
        const voiceFile = new File([blob], "voice_recording.webm", {
          type: "audio/webm",
        });
        setFile(voiceFile);
        setAudioPreviewUrl(URL.createObjectURL(blob));
        stream.getTracks().forEach((t) => t.stop());
      };
      mediaRecorderRef.current = recorder;
      setRecordSecs(0);
      recorder.start();
      setIsRecording(true);
    } catch {
      setError(
        "Microphone permission was denied. Allow mic access in your browser or upload an audio file."
      );
    }
  };

  const startCameraRecording = async () => {
    setError(null);
    setFile(null);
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
      setRecordSecs(0);
      recorder.start();
      setIsRecording(true);
    } catch {
      setError("Camera access was denied. Please upload a video file instead.");
    }
  };

  const stopRecording = () => {
    mediaRecorderRef.current?.stop();
    setIsRecording(false);
  };

  const formatTimer = (s: number) =>
    `${Math.floor(s / 60)}:${(s % 60).toString().padStart(2, "0")}`;

  const handleCompile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (isRecording) {
      setError("Stop your recording first so you can review or submit it.");
      return;
    }
    if ((sourceMode === "voice" || sourceMode === "file") && !file) {
      setError(
        sourceMode === "voice"
          ? "Record a voice note or choose an audio file first."
          : "Choose or record a cooking video first."
      );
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
              dishHint: dishHint || "Family Winter Recipe",
              storytellerName: storytellerName || "Dadi",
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
            latest.error_message || "Could not build a recipe from this clip."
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
            New Recipe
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
          {/* 3-Mode Source Switcher: Voice Note | Video | YouTube */}
          <div className="grid grid-cols-3 gap-1 p-1 rounded-xl bg-stone-100 text-xs font-semibold">
            <button
              type="button"
              onClick={() => resetSelection("voice")}
              className={`py-2 rounded-lg inline-flex items-center justify-center gap-1.5 transition ${
                sourceMode === "voice"
                  ? "bg-white text-stone-900 shadow-xs"
                  : "text-stone-500 hover:text-stone-800"
              }`}
            >
              <Mic className="w-3.5 h-3.5" />
              Voice Only
            </button>
            <button
              type="button"
              onClick={() => resetSelection("file")}
              className={`py-2 rounded-lg inline-flex items-center justify-center gap-1.5 transition ${
                sourceMode === "file"
                  ? "bg-white text-stone-900 shadow-xs"
                  : "text-stone-500 hover:text-stone-800"
              }`}
            >
              <Upload className="w-3.5 h-3.5" />
              Video
            </button>
            <button
              type="button"
              onClick={() => resetSelection("youtube")}
              className={`py-2 rounded-lg inline-flex items-center justify-center gap-1.5 transition ${
                sourceMode === "youtube"
                  ? "bg-white text-stone-900 shadow-xs"
                  : "text-stone-500 hover:text-stone-800"
              }`}
            >
              <Link2 className="w-3.5 h-3.5" />
              YouTube
            </button>
          </div>

          {/* MODE 1: IN-APP VOICE RECORDER + AUDIO UPLOAD */}
          {sourceMode === "voice" && (
            <div className="rounded-xl border border-stone-200 bg-stone-50 p-5 text-center space-y-3.5">
              {isRecording ? (
                <div className="space-y-3 py-2">
                  <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-red-50 border border-red-200 text-red-700 text-xs font-semibold">
                    <span className="w-2 h-2 rounded-full bg-red-500 animate-ping" />
                    Recording Voice · {formatTimer(recordSecs)}
                  </div>
                  <p className="text-xs text-stone-500">
                    Speak naturally in Hindi, Hinglish, or English…
                  </p>
                  <button
                    type="button"
                    onClick={stopRecording}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-stone-900 hover:bg-stone-800 text-white text-xs font-semibold transition"
                  >
                    <Square className="w-3 h-3 fill-current" />
                    Stop Recording
                  </button>
                </div>
              ) : audioPreviewUrl ? (
                <div className="space-y-3">
                  <div className="text-xs font-semibold text-stone-800">
                    Voice note ready ({file?.name})
                  </div>
                  <audio
                    controls
                    src={audioPreviewUrl}
                    className="w-full h-9 mx-auto"
                  />
                  <button
                    type="button"
                    onClick={startVoiceRecording}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-stone-600 hover:text-stone-900"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Record Again
                  </button>
                </div>
              ) : (
                <>
                  <div className="w-11 h-11 rounded-full bg-halwa-500/10 text-halwa-600 flex items-center justify-center mx-auto">
                    <Mic className="w-5 h-5" />
                  </div>
                  <div className="space-y-1">
                    <p className="text-xs font-semibold text-stone-800">
                      Speak the recipe aloud (no camera needed)
                    </p>
                    <p className="text-[11px] text-stone-500">
                      Hindi, Hinglish, or English — or upload a WhatsApp voice
                      note
                    </p>
                  </div>
                  <div className="flex items-center justify-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={startVoiceRecording}
                      className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-halwa-500 hover:bg-halwa-600 text-white text-xs font-semibold shadow-xs transition"
                    >
                      <Mic className="w-3.5 h-3.5" />
                      Start Recording
                    </button>
                    <label className="cursor-pointer inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-stone-200 bg-white hover:bg-stone-100 text-stone-700 text-xs font-semibold transition">
                      Upload Audio
                      <input
                        type="file"
                        accept="audio/*,.mp3,.m4a,.wav,.ogg,.webm"
                        className="hidden"
                        onChange={(e) => {
                          const picked = e.target.files?.[0] || null;
                          setFile(picked);
                          setAudioPreviewUrl(
                            picked ? URL.createObjectURL(picked) : null
                          );
                        }}
                      />
                    </label>
                  </div>
                </>
              )}
            </div>
          )}

          {/* MODE 2: VIDEO UPLOAD / CAMERA RECORD */}
          {sourceMode === "file" && (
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
                    onClick={stopRecording}
                    className="px-4 py-2 rounded-lg bg-halwa-500 text-white text-xs font-semibold"
                  >
                    Stop &amp; Use Video ({formatTimer(recordSecs)})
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
                      Choose Video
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
                      Record Camera
                    </button>
                  </div>
                </>
              )}
            </div>
          )}

          {/* MODE 3: YOUTUBE LINK */}
          {sourceMode === "youtube" && (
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
                placeholder="e.g. Dadi's Gajar ka Halwa"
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
              disabled={isSubmitting || isRecording}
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
