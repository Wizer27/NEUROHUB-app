export const config = {
  // "/api" goes through serve.py (or a reverse proxy in production).
  // Set to "https://api.nexi.center" only if the backend has CORS enabled for this site.
  API_BASE: "/api",

  // Value of the backend X-API-KEY env var. Needed for /refresh, /get_model_name,
  // /streak/get and /get/user/devices. Anything here is visible to site visitors.
  API_KEY: "",

  // Web OAuth client ID — the same value as GOOGLE_CLIENT_ID_SITE on the backend.
  // Client IDs are public; web.nexi.center must be in its "Authorized JavaScript origins".
  GOOGLE_CLIENT_ID: "962589409407-fakiji2ntktqrajott08keggldq75g1o.apps.googleusercontent.com",
};

// Mirrors backend/api/config.py. Video models are omitted: /change_model rejects them.
export const MODEL_GROUPS = [
  ["Smart", ["auto"]],
  ["OpenAI", ["openai/gpt-6.3-astra", "openai/gpt-6.2-sol", "openai/gpt-6-luna", "openai/gpt-5.4-mini", "openai/gpt-4o"]],
  ["Anthropic", ["anthropic/claude-fable-5.2", "anthropic/claude-opus-5.6", "anthropic/claude-sonnet-5.6", "anthropic/claude-haiku-5.5", "anthropic/claude-opus-4.6", "anthropic/claude-sonnet-4.6"]],
  ["Google Gemini", [
    "google/gemini-4-carbon",
    "google/gemini-4-neon",
    "google/gemini-helium",
    "google/gemini-3.8-flash",
    "google/gemini-3-flash-preview",
    "google/gemini-2.5-flash-lite",
    "google/gemini-3.1-flash-lite",
  ]],
  ["Google Gemma", [
    "google/gemma-3-4b-it",
    "google/gemma-3-12b-it",
    "google/gemma-3-27b-it",
    "google/gemma-4-26b-a4b-it",
    "google/gemma-4-31b-it",
    "google/gemma-4-31b-it:free",
  ]],
  ["xAI", ["x-ai/grok-4.7"]],
  ["DeepSeek", ["deepseek/deepseek-v4.1-flash"]],
  ["Qwen", [
    "qwen/qwen4-max",
    "qwen/qwen3.8-flash",
    "qwen/qwen2.5-vl-72b-instruct",
    "qwen/qwen3-vl-8b-instruct",
    "qwen/qwen3-vl-30b-a3b-instruct",
  ]],
  ["Meta", [
    "meta/muse-ember-1.1",
    "meta-llama/llama-4-maverick",
    "meta-llama/llama-4-scout",
  ]],
  ["Mistral", ["mistralai/mistral-large-4-0", "mistralai/mistral-5-flash", "mistralai/mistral-small-2603"]],
  ["Other", [
    "z-ai/glm-5.4",
    "z-ai/glm-5.3-flash",
    "minimax/minimax-m4",
    "minimax/minimax-m3.1-flash",
    "rekaai/reka-edge",
    "bytedance-seed/seed-2.0-mini",
    "bytedance/ui-tars-1.5-7b",
    "z-ai/glm-4.6v",
    "moonshotai/kimi-k3.1-pro",
    "moonshotai/kimi-k3.2-flash",
  ]],
  ["Image generation", [
    "google/gemini-nano-banana-3",
    "sourceful/riverflow-v2.7-pro",
    "bytedance-seed/seedream-5-5",
    "black-forest-labs/flux-3-1-image",
    "x-ai/grok-imagine-image-2.0",
    "qwen/qwen-image-3-pro",
    "meta/muse-image-2",
    "minimax/minimax-h3-image",
    "tencent/hy-image-v3.5-preview",
    "google/gemini-3-pro-image",
    "google/gemini-3.1-flash-image",
    "google/gemini-3.1-flash-lite-image",
    "openai/gpt-image-2.6-sunburst",
    "black-forest-labs/flux.2-pro",
    "bytedance-seed/seedream-4.5",
    "qwen/qwen-image-3",
    "recraft/recraft-v4.1",
  ]],
  // Open the video studio (backend VIDEO_MODEL_SPECS); use the monthly video credits, not Pro requests.
  ["Video", [
    "bytedance/seedance-2.0-fast",
    "bytedance/seedance-2.0-mini",
    "bytedance/seedance-2.0",
    "google/veo-3.1-lite",
    "alibaba/wan-3.0",
    "x-ai/grok-imagine-video-1.5-lite",
    "bytedance/seedance-2.6",
    "bytedance/seedance-2.6-flash",
    "google/veo-3.1",
    "google/veo-3.1-fast",
    "google/gemini-omni-1.2-flash",
    "minimax/hailuo-3",
    "minimax/hailuo-3-max",
    "runway/gen-4.5",
    "black-forest-labs/flux-3-1-video",
    "alibaba/happywan",
    "alibaba/happyhorse-1.1",
    "x-ai/grok-imagine-video-1.5",
    "meta/muse-video-2",
    "heygen/heygen-video-1",
    "tbc/mischief-2",
  ]],
  // Open the music studio (backend MUSIC_MODEL_SPECS); paid with Pro requests.
  ["Music", ["google/lyria-3-clip-preview", "google/lyria-4", "google/lyria-3-pro-preview"]],
  // Mirrors tts_models in backend/api/config.py: "<model>:<voice>".
  ["Voice", [
    "google/gemini-3.8-flash-tts:kore",
    "google/gemini-3.8-flash-tts:puck",
    "google/gemini-3.8-flash-lite-tts:aoede",
    "google/gemini-3.8-flash-lite-tts:charon",
    "x-ai/grok-voice-tts-1.0:eve",
    "x-ai/grok-voice-tts-1.0:rex",
  ]],
];

// "75+": how many different models there are, rounded down to 5. Shown on the landing page, in the plans and at
// sign-in. ":free" variants and the voices of one speech model don't count as separate models.
// The static pages (index.html, the SEO pages, README) can't use it: update the number there by hand.
export const MODEL_COUNT = `${Math.floor(new Set(MODEL_GROUPS.flatMap(([, ids]) => ids)
  .filter((id) => id !== "auto").map((id) => id.replace(/:[^/]+$/, ""))).size / 5) * 5}+`;

// Mirrors MODEL_CREDITS in backend/api/config.py: daily credits a request costs (default 1).
export const MODEL_CREDITS = {
  "google/gemini-3.8-flash": 8,
  "qwen/qwen3.8-flash": 2,
  "minimax/minimax-m3.1-flash": 2,
  "openai/gpt-5.4-mini": 5,
  "google/gemini-3-flash-preview": 4,
  "moonshotai/kimi-k3.2-flash": 3,
  "qwen/qwen2.5-vl-72b-instruct": 3,
  "google/gemini-3.1-flash-lite": 2,
  "z-ai/glm-4.6v": 2,
};
export const modelCredits = (id) => MODEL_CREDITS[id] || 1;

export const PREMIUM_MODELS = new Set([
  "anthropic/claude-fable-5.2",
  "google/gemini-4-carbon",
  "google/gemini-helium",
  "qwen/qwen4-max",
  "z-ai/glm-5.4",
  "minimax/minimax-m4",
  "moonshotai/kimi-k3.1-pro",
  "anthropic/claude-opus-5.6",
  "anthropic/claude-sonnet-5.6",
  "google/gemini-4-neon",
  "x-ai/grok-4.7",
  "openai/gpt-6.3-astra",
  "openai/gpt-6.2-sol",
  "anthropic/claude-opus-4.6",
  "anthropic/claude-sonnet-4.6",
  "openai/gpt-4o",
  "mistralai/mistral-large-4-0",
  "google/gemini-3-pro-image",
  "google/gemini-3.1-flash-image",
]);

// Mirrors WEB_SEARCH_PLANS / WEB_SEARCH_MODELS in backend/api/config.py: web search is for the top
// plans and only with cheap chat models (no premium models, at most 3 credits).
export const WEB_SEARCH_PLANS = ["Premium", "Max", "Elite"];
export const webSearchModel = (id) => id === "auto" || (!PREMIUM_MODELS.has(id) && modelCredits(id) <= 3
  && MODEL_GROUPS.some(([group, ids]) => !["Smart", "Image generation", "Video", "Music", "Voice"].includes(group) && ids.includes(id)));

// The free plan gets every 1-credit text model; everything else is PLUS (any paid plan).
export const NON_CHAT_GROUPS = new Set(["Smart", "Image generation", "Video", "Music", "Voice"]);
export const FREE_MODELS = new Set(MODEL_GROUPS
  .filter(([group]) => !NON_CHAT_GROUPS.has(group))
  .flatMap(([, ids]) => ids)
  .filter((id) => !PREMIUM_MODELS.has(id) && modelCredits(id) === 1));

