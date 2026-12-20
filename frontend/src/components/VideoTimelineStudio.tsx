"use client";

import React, { useEffect, useRef, useState } from "react";
import { Film, Mic, Pause, Play } from "lucide-react";
import { CompiledRecipe } from "@/lib/types";

interface Props {
  recipe: CompiledRecipe;
  seekTimestamp: { ts: number; nonce: number } | null;
}

export function formatSec(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${rem.toString().padStart(2, "0")}`;
}

function isVoiceOnlyRecipe(recipe: CompiledRecipe): boolean {
  const url = (recipe.video_url || "").toLowerCase();
  if (url.includes("voice_source")) return true;
  if (/\.(mp3|m4a|wav|ogg|aac)(\?|$)/.test(url)) return true;
  const hasAnyFrame =
    recipe.sensory_checkpoints.some((c) => Boolean(c.reference_frame_url)) ||
    recipe.detected_cues.some((c) => Boolean(c.peak_frame_url));
  return Boolean(recipe.video_url) && !hasAnyFrame;
}

export default function VideoTimelineStudio({ recipe, seekTimestamp }: Props) {
  const mediaRef = useRef<HTMLVideoElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [liveDuration, setLiveDuration] = useState<number | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);

  const voiceOnly = isVoiceOnlyRecipe(recipe);

  useEffect(() => {
    setLiveDuration(null);
  }, [recipe.recipe_id, recipe.video_url]);

  const syncMediaDuration = (el: HTMLVideoElement) => {
    if (Number.isFinite(el.duration) && el.duration > 0.5) {
      setLiveDuration(el.duration);
    }
  };

  useEffect(() => {
    if (seekTimestamp && mediaRef.current) {
      mediaRef.current.currentTime = seekTimestamp.ts;
      setCurrentTime(seekTimestamp.ts);
      mediaRef.current.play().catch(() => {});
    }
  }, [seekTimestamp]);

  const togglePlay = () => {
    if (!mediaRef.current) return;
    if (mediaRef.current.paused) {
      mediaRef.current.play().catch(() => {});
    } else {
      mediaRef.current.pause();
    }
  };

  const seekTo = (ts: number) => {
    if (mediaRef.current) {
      mediaRef.current.currentTime = ts;
      mediaRef.current.play().catch(() => {});
    }
    setCurrentTime(ts);
  };

  const duration = Math.max(liveDuration || recipe.duration_sec || 30, 1);

  return (
    <div className="rounded-2xl bg-white border border-stone-200/90 overflow-hidden shadow-sm">
      {voiceOnly ? (
        /* Warm Editorial Voice Recording Card */
        <div
          onClick={togglePlay}
          className="relative py-10 px-6 bg-gradient-to-br from-[#FBF5EC] to-[#F3E5D0] border-b border-stone-200/80 flex flex-col items-center justify-center text-center cursor-pointer select-none"
        >
          <video
            ref={mediaRef}
            key={recipe.video_url || "voice"}
            src={recipe.video_url || undefined}
            className="hidden"
            playsInline
            onLoadedMetadata={(e) => syncMediaDuration(e.currentTarget)}
            onDurationChange={(e) => syncMediaDuration(e.currentTarget)}
            onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
            onPlay={() => setIsPlaying(true)}
            onPause={() => setIsPlaying(false)}
          />

          <div
            className={`w-14 h-14 rounded-full bg-halwa-500 text-white flex items-center justify-center shadow-md mb-3 transition-transform ${
              isPlaying ? "scale-105 ring-4 ring-halwa-500/20" : ""
            }`}
          >
            <Mic className="w-6 h-6" />
          </div>

          <div className="text-xs font-semibold uppercase tracking-wider text-halwa-600">
            Voice Recording
          </div>
          <div className="font-serif text-base font-bold text-stone-900 mt-0.5">
            Spoken by {recipe.storyteller_name}
          </div>
          <div className="text-xs text-stone-500 mt-1">
            {isPlaying ? "Playing original voice note…" : "Tap to listen"}
          </div>
        </div>
      ) : (
        /* Video Player */
        <div className="relative aspect-video bg-stone-950 flex items-center justify-center">
          {recipe.video_url ? (
            <video
              ref={mediaRef}
              key={recipe.video_url}
              src={recipe.video_url}
              className="w-full h-full object-contain cursor-pointer"
              playsInline
              onClick={togglePlay}
              onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
              onPlay={() => setIsPlaying(true)}
              onPause={() => setIsPlaying(false)}
            />
          ) : (
            <div className="text-center p-8 text-stone-400">
              <Film className="w-8 h-8 mx-auto mb-2 opacity-60" />
              <p className="text-xs">Media unavailable</p>
            </div>
          )}
        </div>
      )}

      {/* Minimal Transport Bar */}
      <div className="px-4 py-3 flex items-center gap-3 border-b border-stone-100">
        <button
          type="button"
          onClick={togglePlay}
          className="w-8 h-8 rounded-full bg-stone-900 hover:bg-stone-800 text-white flex items-center justify-center transition shrink-0"
          aria-label={isPlaying ? "Pause" : "Play"}
        >
          {isPlaying ? (
            <Pause className="w-3.5 h-3.5" />
          ) : (
            <Play className="w-3.5 h-3.5 ml-0.5" />
          )}
        </button>

        <div
          className="relative flex-1 h-1.5 bg-stone-200 rounded-full cursor-pointer"
          onClick={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const pct = Math.max(
              0,
              Math.min(1, (e.clientX - rect.left) / rect.width)
            );
            seekTo(pct * duration);
          }}
        >
          <div
            className="h-full bg-halwa-500 rounded-full transition-all duration-100"
            style={{
              width: `${Math.min(100, (currentTime / duration) * 100)}%`,
            }}
          />
        </div>

        <span className="text-xs tabular-nums text-stone-500 shrink-0">
          {formatSec(currentTime)} / {formatSec(duration)}
        </span>
      </div>

      {/* Clean Step Chapters */}
      {recipe.steps.length > 0 && (
        <div className="divide-y divide-stone-100">
          {recipe.steps.map((st) => {
            const isActive =
              currentTime >= st.start_sec && currentTime < st.end_sec;
            return (
              <button
                key={st.step_number}
                type="button"
                onClick={() => seekTo(st.start_sec)}
                className={`w-full px-4 py-2.5 text-left flex items-center justify-between gap-3 text-xs transition ${
                  isActive
                    ? "bg-amber-50/70 text-stone-900 font-semibold"
                    : "text-stone-600 hover:bg-stone-50"
                }`}
              >
                <span className="truncate">
                  <span className="text-stone-400 mr-2">{st.step_number}.</span>
                  {st.title}
                </span>
                <span className="tabular-nums text-stone-400 shrink-0">
                  {formatSec(st.start_sec)}
                </span>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
