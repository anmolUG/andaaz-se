"use client";

import React, { useEffect, useRef, useState } from "react";
import { Film, Pause, Play } from "lucide-react";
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

export default function VideoTimelineStudio({ recipe, seekTimestamp }: Props) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [isPlaying, setIsPlaying] = useState(false);

  useEffect(() => {
    if (seekTimestamp && videoRef.current) {
      videoRef.current.currentTime = seekTimestamp.ts;
      setCurrentTime(seekTimestamp.ts);
      videoRef.current.play().catch(() => {});
    }
  }, [seekTimestamp]);

  const togglePlay = () => {
    if (!videoRef.current) return;
    if (videoRef.current.paused) {
      videoRef.current.play().catch(() => {});
    } else {
      videoRef.current.pause();
    }
  };

  const seekTo = (ts: number) => {
    if (videoRef.current) {
      videoRef.current.currentTime = ts;
      videoRef.current.play().catch(() => {});
    }
    setCurrentTime(ts);
  };

  const duration = Math.max(recipe.duration_sec || 30, 1);

  return (
    <div className="rounded-2xl bg-white border border-stone-200/90 overflow-hidden shadow-sm">
      {/* Video Player */}
      <div className="relative aspect-video bg-stone-950 flex items-center justify-center">
        {recipe.video_url ? (
          <video
            ref={videoRef}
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
            <p className="text-xs">Video unavailable</p>
          </div>
        )}
      </div>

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
