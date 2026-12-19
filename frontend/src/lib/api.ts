import { CompiledRecipe, PanVerifyResult } from "./types";

const CONFIGURED_BASE = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
const PRIMARY_BASE = CONFIGURED_BASE || "http://localhost:8000";
const FALLBACK_BASE = CONFIGURED_BASE || "http://127.0.0.1:8000";

async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  try {
    return await fetch(`${PRIMARY_BASE}${path}`, init);
  } catch {
    // Wait briefly in case uvicorn --reload is mid-restart, then try IPv4 127.0.0.1
    await new Promise((r) => setTimeout(r, 700));
    return await fetch(`${FALLBACK_BASE}${path}`, init);
  }
}

export async function fetchHealth() {
  const res = await apiFetch("/api/health", { cache: "no-store" });
  if (!res.ok) throw new Error("Backend unreachable");
  return res.json();
}

export async function fetchRecipes(): Promise<CompiledRecipe[]> {
  const res = await apiFetch("/api/recipes", { cache: "no-store" });
  if (!res.ok) throw new Error("Failed to load recipes");
  return res.json();
}

export async function fetchRecipe(recipeId: string): Promise<CompiledRecipe> {
  const res = await apiFetch(`/api/recipes/${recipeId}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error("Failed to load recipe");
  return res.json();
}

export async function deleteRecipe(recipeId: string): Promise<void> {
  const res = await apiFetch(`/api/recipes/${recipeId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new Error("Failed to delete recipe");
}

export async function uploadAndStartCompilation(params: {
  file: File;
  dishHint: string;
  storytellerName: string;
  transcriptOverride?: string;
}): Promise<string> {
  const presignRes = await apiFetch("/api/uploads/presign", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      filename: params.file.name,
      content_type: params.file.type || "video/mp4",
      file_size_bytes: params.file.size,
      dish_hint: params.dishHint,
      storyteller_name: params.storytellerName,
    }),
  });
  if (!presignRes.ok) {
    const err = await presignRes.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to presign S3 upload");
  }
  const { recipe_id, upload_url } = await presignRes.json();

  const putRes = await fetch(upload_url, {
    method: "PUT",
    headers: { "Content-Type": params.file.type || "video/mp4" },
    body: params.file,
  });
  if (!putRes.ok) {
    throw new Error("Video upload to storage failed");
  }

  const compileRes = await apiFetch(`/api/recipes/${recipe_id}/compile`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      storyteller_name: params.storytellerName,
      dish_hint: params.dishHint,
      transcript_override: params.transcriptOverride || null,
    }),
  });
  if (!compileRes.ok) {
    const err = await compileRes.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to start compilation workflow");
  }
  return recipe_id;
}

export async function importYoutubeAndCompile(params: {
  youtubeUrl: string;
  dishHint: string;
  storytellerName: string;
  transcriptOverride?: string;
}): Promise<string> {
  const res = await apiFetch("/api/uploads/youtube", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      youtube_url: params.youtubeUrl,
      dish_hint: params.dishHint,
      storyteller_name: params.storytellerName,
      transcript_override: params.transcriptOverride || null,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to import YouTube video");
  }
  const data = await res.json();
  return data.recipe_id;
}

export async function verifyPanPhoto(params: {
  recipeId: string;
  checkpointId: string;
  photo: File;
}): Promise<PanVerifyResult> {
  const form = new FormData();
  form.append("checkpoint_id", params.checkpointId);
  form.append("pan_photo", params.photo);

  const res = await apiFetch(`/api/recipes/${params.recipeId}/verify-pan`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Pan verification failed");
  }
  return res.json();
}

export async function askKitchenVoice(params: {
  recipeId: string;
  question: string;
  currentStep: number;
}): Promise<{ answer: string; audio_url?: string | null }> {
  const res = await apiFetch("/api/voice/ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      recipe_id: params.recipeId,
      question: params.question,
      current_step: params.currentStep,
    }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Voice assistant request failed");
  }
  return res.json();
}
