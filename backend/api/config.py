import math
import os
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
import os
from typing import List
#from backend.database.custom_gpt_select_db.select_core import get_user_gpt
#from backend.database.custom_gpt_db.custom_core import get_gpt_settings
#from backend.api.psw_hash import decrypt


load_dotenv()


database_url = f"postgresql+asyncpg://postgres.{os.getenv('PROJECT_REF')}:{os.getenv('DB_PASSWORD')}@aws-0-eu-west-1.pooler.supabase.com:5432/postgres"

database_url_test = f"postgresql+asyncpg://postgres:{os.getenv('DB_PASSWORD')}@localhost:5432/postgres"

async_engine = create_async_engine(
    database_url,
    pool_size=5,          
    max_overflow=5,       
    pool_recycle=3600,    
    pool_pre_ping=True,     
    echo=False,
    connect_args={"ssl": "require"},
)



AsyncSessionLocal = sessionmaker(
    async_engine, 
    class_=AsyncSession,
    expire_on_commit=False
)



# Limits per plan:
#   requests      regular requests, refilled every day
#   nano_req      premium requests (top models, images, voice), refilled every 30 days
#   video         video generations, refilled every 30 days
#   voices_amount own (cloned) voices
# Sized so that even a user who spends everything with long chats stays profitable.
FREE_PLAN = {"requests": 25, "nano_req": 1, "video": 0, "photos": 1}
# The free plan's Pro request comes back every day (paid plans refill theirs every 30 days),
# so there is always a reason to come back tomorrow: one free image, song or top-model answer.
FREE_PRO_REFILL_DAYS = 1
# Every free account gets this many video credits once, to try video (1 credit = a short clip on the cheaper models).
FREE_TRIAL_VIDEO = 1

# One-off packs (YooKassa, no subscription). They add to the balance and are kept through the monthly
# refills until spent (see bonus_premium / bonus_video in main_core.refil_all_requests).
PACKS = {
    "pro5": {"rub": 99, "premium": 5, "video": 0, "title": "Veora: 5 Pro-запросов"},
    "video1": {"rub": 149, "premium": 0, "video": 1, "title": "Veora: 1 видео"},
    # Bigger video packs: the more videos, the cheaper each one. 1 video credit ≈ VIDEO_CREDIT_USD of
    # provider cost, so keep the price per credit well above it (30 for 2 790 ₽ = 93 ₽ per credit).
    "video5": {"rub": 590, "premium": 0, "video": 5, "title": "Veora: 5 видео"},
    "video15": {"rub": 1490, "premium": 0, "video": 15, "title": "Veora: 15 видео"},
    "video30": {"rub": 2790, "premium": 0, "video": 30, "title": "Veora: 30 видео"},
}

# Sales. A pack costs the newcomer price if it applies, else the sale price while the sale runs,
# else its PACKS price. The server charges what pack_offer() returns; the site shows the same numbers.
# Keep the price per video credit above its cost (VIDEO_CREDIT_USD plus fees).
PACK_SALE = {
    "id": "newyear",
    "until": "2027-01-01T00:00:00+03:00",   # Moscow midnight, New Year's Eve
    "prices": {"video1": 119, "video5": 399, "video15": 1190, "video30": 2290},
}
# The first NEWCOMER_HOURS after signing up, until the first purchase.
NEWCOMER_HOURS = 24
# Below the sale price, or it means nothing while the sale runs (349 ₽ = 70 ₽ a video). 390 is fine after it.
NEWCOMER_PRICES = {"video5": 349}

# Videos made without paying (the free trial video) carry WATERMARK_TEXT; a plan or any bought pack removes it.
VIDEO_WATERMARK_FREE = True

# Streak: every STREAK_REWARD_DAYS days in a row give one Pro request that doesn't expire.
STREAK_REWARD_DAYS = 3
STREAK_REWARD_PREMIUM = 1

# Invites: when an invited friend signs up, both get these Pro requests (up to MAX_REFERRALS friends).
REFERRAL_REWARD_PREMIUM = 3
MAX_REFERRALS = 20

# Daily limits are counted in credits: every request costs what the model really costs.
# 1 credit = the worst-case cost of a fast model (~$0.0024 with the caps below). Models not listed
# here cost 1 credit. Top models (expensive_models), images and voice use monthly premium requests;
# video uses monthly video credits.
MODEL_CREDITS = {
    "google/gemini-3.8-flash": 8,
    "openai/gpt-5.4-mini": 5,
    "google/gemini-3-flash-preview": 4,
    "moonshotai/kimi-k3.2-flash": 3,
    "qwen/qwen2.5-vl-72b-instruct": 3,
    "google/gemini-3.1-flash-lite": 2,
    "z-ai/glm-4.6v": 2,
    "qwen/qwen3.8-flash": 2,
    "minimax/minimax-m3.1-flash": 2,
}

def model_credits(model:str) -> int:
    return MODEL_CREDITS.get(model, 1)

# Web search (OpenRouter "web" plugin, Exa engine: ~$0.004 per result, so ~$0.012 per search).
# Charged on top of the model's credits. Only top plans get it (see WEB_SEARCH_PLANS) and only
# with cheap models (WEB_SEARCH_MODELS), where the extra search context costs next to nothing.
WEB_SEARCH_RESULTS = 3
WEB_SEARCH_CREDITS = 5
WEB_SEARCH_PLANS = ["premium", "max", "elite"]

# Generated images of the free plan and of these plans get a text watermark (higher plans don't).
WATERMARK_PLANS = ["starter", "basic"]
WATERMARK_TEXT = "Veora · web.nexi.center"
WEB_SEARCH_MAX_MODEL_CREDITS = 3

FREE_DEFAULT_MODEL = "openai/gpt-6-luna"
PAID_DEFAULT_MODEL = "google/gemini-3-flash-preview"
# Behind-the-scenes jobs: Auto's choice of model, "Improve" for prompts, the memory profile.
# Cheap and fast; if OpenRouter retires it, change it here only.
HELPER_MODEL = "google/gemini-3.1-flash-lite"

# Attached documents (PDF, Word, text): their text goes into the prompt, so the size is capped
# (~30k characters ≈ 8–10k tokens for all files of one message) and a message with files costs a bit more.
MAX_DOCS = 3
MAX_DOC_SIZE = 10 * 1024 * 1024
MAX_DOC_CHARS = 30000
DOC_CREDITS = 2

# Videos sent to a chat model (not generated ones). Only these models take video input on OpenRouter;
# any other chat model hands the video to VIDEO_INPUT_MODEL (or the free one on the free plan).
# Gemini reads ~300 tokens per second of video, so the price grows with the length.
VIDEO_INPUT_MODELS = [
    "google/gemini-3-flash-preview",
    "google/gemini-2.5-flash-lite",
    "google/gemini-3.1-flash-lite",
    "google/gemma-4-26b-a4b-it",
    "google/gemma-4-31b-it",
    "google/gemma-4-31b-it:free",
    "z-ai/glm-4.6v",
    "bytedance-seed/seed-2.0-mini",
    "rekaai/reka-edge",
]
VIDEO_INPUT_MODEL = "google/gemini-3-flash-preview"
VIDEO_INPUT_FREE_MODEL = "google/gemma-4-31b-it"
MAX_VIDEO_INPUT_SIZE = 20 * 1024 * 1024
MAX_VIDEO_INPUT_SECONDS = 180
VIDEO_INPUT_CREDITS_PER_MINUTE = 4

# Cost caps that the limits above are calculated with.
MAX_OUTPUT_TOKENS = 1500
MAX_HISTORY_CHARS = 24000   # ~6k tokens of chat history in the prompt

SUBSCRIPTIONS = {
    "basic": {
        "days": 30,
        "requests": 80,
        "nano_req": 18,
        "column": "basic_sub",
        "price_id" : "price_1UNyNk09Iu3h8elKIY8aiV1R",
        "voices_amount" : 1,
        "video" : 0,
        "photos" : 5
    },

    "premium" : {
        "days" : 30,
        "requests" : 260,
        "nano_req" : 75,
        "column" : "premium_sub",
        "price_id" : "price_1UNyOd09Iu3h8elKFjVksdgq",
        "voices_amount" : 5,
        "video" : 4,
        "photos" : 5
    },

    "starter": {
        "days": 30,
        "requests": 40,
        "nano_req": 8,
        "column": "starter_sub",
        "price_id" : "price_1UNyNK09Iu3h8elKeRemRDeO",
        "voices_amount" : 0,
        "video" : 0,
        "photos" : 3
    },

    "plus": {
        "days": 30,
        "requests": 150,
        "nano_req": 40,
        "column": "plus_sub",
        "price_id" : "price_1UNyOC09Iu3h8elKr559huKI",
        "voices_amount" : 3,
        "video" : 2,
        "photos" : 5
    },
    
    "max" : {
        "days" : 30,
        "requests" : 520,
        "nano_req" : 150,
        "column" : "max_sub",
        "price_id" : "price_1UNyPJ09Iu3h8elKBAZoItva",
        "voices_amount" : 10,
        "video" : 8,
        "photos" : 5
    },

    "elite" : {
        "days" : 30,
        "requests" : 1100,
        "nano_req" : 330,
        "column" : "elite_sub",
        "price_id" : "price_1UNyPe09Iu3h8elK65JJMUkc",
        "voices_amount" : 15,
        "video" : 18,
        "photos" : 5
    }
}


models = [
    "auto",

    # ===== OPENAI =====
    "openai/gpt-6.3-astra",
    "openai/gpt-6.2-sol",
    "openai/gpt-6-luna",
    "openai/gpt-5.4-mini",
    "openai/gpt-4o",

    # ===== ANTHROPIC =====
    "anthropic/claude-fable-5.2",
    "anthropic/claude-opus-5.6",
    "anthropic/claude-sonnet-5.6",
    "anthropic/claude-haiku-5.5",
    "anthropic/claude-opus-4.6",
    "anthropic/claude-sonnet-4.6",

    # ===== GOOGLE GEMINI =====
    "google/gemini-4-carbon",
    "google/gemini-4-neon",
    "google/gemini-helium",
    "google/gemini-3.8-flash",
    "google/gemini-3-flash-preview",
    "google/gemini-2.5-flash-lite",
    "google/gemini-3.1-flash-lite",

    # ===== GOOGLE GEMMA =====
    "google/gemma-3-4b-it",
    "google/gemma-3-12b-it",
    "google/gemma-3-27b-it",
    "google/gemma-4-26b-a4b-it",
    "google/gemma-4-31b-it",
    "google/gemma-4-31b-it:free",

    # ===== XAI =====
    "x-ai/grok-4.7",

    # ===== DEEPSEEK =====
    "deepseek/deepseek-v4.1-flash",

    # ===== QWEN =====
    "qwen/qwen4-max",
    "qwen/qwen3.8-flash",
    "qwen/qwen2.5-vl-72b-instruct",
    "qwen/qwen3-vl-8b-instruct",
    "qwen/qwen3-vl-30b-a3b-instruct",

    # ===== META =====
    "meta/muse-ember-1.1",
    "meta-llama/llama-4-maverick",
    "meta-llama/llama-4-scout",

    # ===== MISTRAL =====
    "mistralai/mistral-large-4-0",
    "mistralai/mistral-5-flash",
    "mistralai/mistral-small-2603",

    # ===== OTHER =====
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
]


expensive_models = [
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
]


# The free plan gets every 1-credit model (fast and cheap); everything else is PLUS.
FREE_MODELS = [m for m in models if m != "auto" and m not in expensive_models and model_credits(m) == 1]

# Chat models web search works with: no premium models, no thinking models (they cost 4+ credits).
WEB_SEARCH_MODELS = [m for m in models if m != "auto" and m not in expensive_models and model_credits(m) <= WEB_SEARCH_MAX_MODEL_CREDITS]

# Compare answers: now and then a chat question gets three answers side by side instead of one (the
# user's model and two others, names hidden); the user keeps the best and then sees who wrote what.
# It costs the user one normal answer; the two extra answers are on us, so they come from COMPARE_POOL
# (well-known, cheap models) and it happens rarely. The votes are kept for a model leaderboard.
COMPARE_ENABLED = True
COMPARE_CHANCE = 0.12              # of the messages that qualify
COMPARE_COOLDOWN_MINUTES = 30      # at most one comparison per this many minutes
COMPARE_DAILY = 4                  # and this many a day
COMPARE_MIN_CHARS = 25             # "hi" or "thanks" isn't worth comparing
COMPARE_MAX_CHARS = 2000
COMPARE_POOL = [
    "google/gemini-3-flash-preview",
    "openai/gpt-6-luna",
    "openai/gpt-5.4-mini",
    "meta-llama/llama-4-maverick",
    "moonshotai/kimi-k3.2-flash",
    "mistralai/mistral-small-2603",
]
COMPARE_MIN_GAMES = 5              # a model shows up on the leaderboard after this many votes


image_generation_models = [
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
]
# Reasoning models: they think before answering, so they get a larger token budget and a fixed effort
# (higher effort = more tokens = more cost per answer).
REASONING_MODELS = {
    "anthropic/claude-fable-5.2": "low",
    "google/gemini-4-carbon": "low",
    "google/gemini-helium": "low",
    "qwen/qwen4-max": "low",
    "z-ai/glm-5.4": "low",
    "minimax/minimax-m4": "low",
    "moonshotai/kimi-k3.1-pro": "low",
    "anthropic/claude-opus-5.6": "low",
    "anthropic/claude-sonnet-5.6": "low",
    "anthropic/claude-haiku-5.5": "low",
    "google/gemini-4-neon": "low",
    "google/gemini-3.8-flash": "low",
    "x-ai/grok-4.7": "low",
    "deepseek/deepseek-v4.1-flash": "low",
    "qwen/qwen3.8-flash": "low",
    "meta/muse-ember-1.1": "low",
    "mistralai/mistral-5-flash": "low",
    "z-ai/glm-5.3-flash": "low",
    "minimax/minimax-m3.1-flash": "low",
    "moonshotai/kimi-k3.2-flash": "low",
    "openai/gpt-6-luna": "low",
    "openai/gpt-6.2-sol": "medium",
    "openai/gpt-6.3-astra": "medium",   # flagship: $8/$40 per 1M tokens, ~$0.17 per answer at worst
}

# Models replaced by a newer version: a user who had the old one selected gets the new one.
MODEL_SUCCESSORS = {
    "openai/gpt-6.1-sol": "openai/gpt-6.2-sol",
    "google/gemini-3-pro-image-preview": "google/gemini-3-pro-image",
    "google/gemini-3.1-flash-image-preview": "google/gemini-3.1-flash-image",
    "google/gemini-3.1-flash-lite-preview": "google/gemini-3.1-flash-lite",
    "moonshotai/kimi-k2.5": "moonshotai/kimi-k3.2-flash",
    "openai/gpt-image-2": "openai/gpt-image-2.6-sunburst",
}

# YooKassa: plan prices in rubles for 30 days (mirror frontend/js/plans.js).
PLAN_PRICES_RUB = {"starter": 499, "basic": 890, "plus": 1890, "premium": 2990, "max": 5990, "elite": 12990}
PLAN_TITLES = {"starter": "Starter", "basic": "Basic", "plus": "Plus", "premium": "Premium", "max": "Max", "elite": "Elite"}
# Paying for a year at once: about −20% against 12 monthly payments (mirror frontend/js/plans.js).
# Pro requests and videos still refill every 30 days, the plan just lasts PLAN_YEAR_DAYS.
PLAN_PRICES_YEAR_RUB = {"starter": 4790, "basic": 8490, "plus": 17990, "premium": 28690, "max": 57490, "elite": 124690}
PLAN_YEAR_DAYS = 365
# Bloggers with a promo code (terms for new partners; each partner keeps the terms they started with).
PARTNER_DISCOUNT = 10        # % off the buyer's first plan payment
PARTNER_SHARE_MONTH = 40     # % of that payment for the partner: monthly plan
PARTNER_SHARE_YEAR = 20      # yearly plan
PARTNER_HOLD_DAYS = 14       # a sale is paid out after this many days (refunds)
PARTNER_MIN_PAYOUT = 1000    # rubles
PARTNER_GIFT_PLAN = "premium"   # the free 30 days a partner gets to try Veora
RENEWAL_RETRIES = 3          # failed auto-renewal attempts (one a day) before the plan ends

# Photo studio: every image model goes through OpenRouter's Images API (POST /api/v1/images).
# One image costs 1 premium request (2 at high resolution).
IMAGE_MODEL_SPECS = {
    "google/gemini-nano-banana-3": {"name": "Nano Banana 3", "note": "Newest Google: precise edits and clear text"},
    "sourceful/riverflow-v2.7-pro": {"name": "Riverflow 2.7 Pro", "note": "Plans the picture first: ads, products, design"},
    "bytedance-seed/seedream-5-5": {"name": "Seedream 5.5", "note": "Realistic photos and posters"},
    "black-forest-labs/flux-3-1-image": {"name": "FLUX 3.1", "note": "Sharp detail and natural light"},
    "x-ai/grok-imagine-image-2.0": {"name": "Grok Imagine 2.0", "note": "Bold, creative pictures"},
    "qwen/qwen-image-3-pro": {"name": "Qwen Image 3 Pro", "note": "Posters with a lot of text"},
    "meta/muse-image-2": {"name": "Muse Image 2", "note": "Quick pictures in any style"},
    "minimax/minimax-h3-image": {"name": "MiniMax H3 Image", "note": "Characters and illustrations"},
    "tencent/hy-image-v3.5-preview": {"name": "Hy Image 3.5", "note": "New Tencent model: pictures and photo edits"},
    "google/gemini-3-pro-image": {"name": "Nano Banana Pro", "note": "Best quality, understands complex scenes"},
    "google/gemini-3.1-flash-image": {"name": "Nano Banana 2", "note": "Fast, great at editing photos"},
    "google/gemini-3.1-flash-lite-image": {"name": "Nano Banana Lite", "note": "Cheapest and fastest"},
    "openai/gpt-image-2.6-sunburst": {"name": "GPT Image 2.6", "note": "Newest OpenAI: fine detail, text and precise edits"},
    "black-forest-labs/flux.2-pro": {"name": "FLUX.2 Pro", "note": "Top-tier detail and style"},
    "bytedance-seed/seedream-4.5": {"name": "Seedream 4.5", "note": "Vivid images and posters"},
    "qwen/qwen-image-3": {"name": "Qwen Image 3", "note": "Clean text and lettering"},
    "recraft/recraft-v4.1": {"name": "Recraft 4.1", "note": "Logos, icons and design"},
}
IMAGE_ASPECT_RATIOS = ["1:1", "3:4", "4:3", "9:16", "16:9", "2:3", "3:2"]
IMAGE_RESOLUTIONS = {"1K": 1, "2K": 2}      # resolution -> premium requests per image
IMAGE_MAX_VARIANTS = 4
IMAGE_MAX_REFERENCES = 4
MAX_IMAGE_PROMPT = 2000

# These return only an image (no text part), so they need modalities ["image"].
IMAGE_ONLY_MODELS = {
    "google/gemini-nano-banana-3",
    "sourceful/riverflow-v2.7-pro",
    "bytedance-seed/seedream-5-5",
    "black-forest-labs/flux-3-1-image",
    "x-ai/grok-imagine-image-2.0",
    "qwen/qwen-image-3-pro",
    "meta/muse-image-2",
    "minimax/minimax-h3-image",
    "tencent/hy-image-v3.5-preview",
    "openai/gpt-image-2.6-sunburst",
    "black-forest-labs/flux.2-pro",
    "bytedance-seed/seedream-4.5",
    "qwen/qwen-image-3",
    "recraft/recraft-v4.1",
}

# Video studio models and the settings OpenRouter accepts for each (GET /api/v1/videos/models).
VIDEO_MODEL_SPECS = {
    "bytedance/seedance-2.0-fast": {
        "price": {"480p": 0.04, "720p": 0.091},
        "name": "Seedance 2.0 Fast",
        "note": "Fast, sharp motion, with sound",
        "resolutions": ["480p", "720p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
        "durations": list(range(4, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "bytedance/seedance-2.0-mini": {
        "price": {"480p": 0.034, "720p": 0.076},
        "name": "Seedance 2.0 Mini",
        "note": "Lighter and cheaper, great for drafts",
        "resolutions": ["480p", "720p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
        "durations": list(range(4, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "bytedance/seedance-2.0": {
        "price": {"480p": 0.068, "720p": 0.152, "1080p": 0.375},
        "name": "Seedance 2.0",
        "note": "Full Seedance 2.0: keeps characters consistent, up to 1080p",
        "resolutions": ["480p", "720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"],
        "durations": list(range(4, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
}
VIDEO_MODEL_SPECS.update({
    "google/veo-3.1-lite": {
        "price": {"720p": 0.05, "1080p": 0.08},
        "name": "Veo 3.1 Lite",
        "note": "Google quality with sound, great value",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations": [4, 6, 8],
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "alibaba/wan-3.0": {
        "price": {"480p": 0.05, "720p": 0.10, "1080p": 0.20},
        "name": "Wan 3.0",
        "note": "Long clips up to 15 s, up to 1080p",
        "resolutions": ["480p", "720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(2, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "x-ai/grok-imagine-video-1.5-lite": {
        "price": {"480p": 0.02, "720p": 0.03, "1080p": 0.14},
        "name": "Grok Imagine Video",
        "note": "Fastest and cheapest, for quick ideas",
        "resolutions": ["480p", "720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(2, 16)),
        "frames": ["first_frame"],
        "audio": False,
    },
})
# Added 28.12.2026. Prices are OpenRouter's per second (Seedance: tokens = width × height × 24 / 1024 a second).
# FLUX is priced at its "high" quality; HeyGen and Mischief have 768p instead of 720p, Hailuo 3 only 2K.
VIDEO_MODEL_SPECS.update({
    "bytedance/seedance-2.6": {
        "price": {"720p": 0.255, "1080p": 0.625},
        "name": "Seedance 2.6",
        "note": "Newest Seedance: top quality with sound, up to 30 s",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(4, 31)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "bytedance/seedance-2.6-flash": {
        "price": {"720p": 0.103, "1080p": 0.205},
        "name": "Seedance 2.6 Flash",
        "note": "New Seedance, faster and cheaper, up to 30 s",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(4, 31)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "google/veo-3.1": {
        "price": {"720p": 0.4, "1080p": 0.4},
        "name": "Veo 3.1",
        "note": "Google's best video, with speech and sound",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations": [4, 6, 8],
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "google/veo-3.1-fast": {
        "price": {"720p": 0.1, "1080p": 0.12},
        "name": "Veo 3.1 Fast",
        "note": "Close to Veo 3.1 but much cheaper",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations": [4, 6, 8],
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "google/gemini-omni-1.2-flash": {
        "price": {"720p": 0.07, "1080p": 0.105},
        "name": "Gemini Omni 1.2 Flash",
        "note": "New Google model with sound, up to 15 s",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations": list(range(3, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "minimax/hailuo-3": {
        "price": {"2K": 0.13},
        "name": "Hailuo 3",
        "note": "Very sharp 2K clips with sound",
        "resolutions": ["2K"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(5, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "minimax/hailuo-3-max": {
        "price": {"480p": 0.05, "768p": 0.08},
        "name": "Hailuo 3 Max",
        "note": "Lively motion, no sound",
        "resolutions": ["480p", "768p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(5, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": False,
    },
    "runway/gen-4.5": {
        "price": {"720p": 0.12},
        "name": "Runway Gen-4.5",
        "note": "Cinematic camera, no sound",
        "resolutions": ["720p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations": list(range(2, 11)),
        "frames": ["first_frame"],
        "audio": False,
    },
    "black-forest-labs/flux-3-1-video": {
        "price": {"720p": 0.12, "1080p": 0.22},
        "name": "FLUX 3.1 Video",
        "note": "Realistic light and detail, with sound",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(5, 21)),
        "frames": ["first_frame"],
        "audio": True,
    },
    "alibaba/happywan": {
        "price": {"480p": 0.05, "720p": 0.1, "1080p": 0.2},
        "name": "HappyWan",
        "note": "Long clips up to 30 s, with sound",
        "resolutions": ["480p", "720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(2, 31)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "alibaba/happyhorse-1.1": {
        "price": {"720p": 0.099, "1080p": 0.128},
        "name": "HappyHorse 1.1",
        "note": "Smooth motion with sound",
        "resolutions": ["720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(3, 16)),
        "frames": ["first_frame"],
        "audio": True,
    },
    "x-ai/grok-imagine-video-1.5": {
        "price": {"480p": 0.08, "720p": 0.14, "1080p": 0.25},
        "name": "Grok Imagine Video 1.5",
        "note": "Better quality than Lite, with sound",
        "resolutions": ["480p", "720p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(2, 16)),
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
    "meta/muse-video-2": {
        "price": {"720p": 0.08},
        "name": "Muse Video 2",
        "note": "Text to video with sound, up to 30 s",
        "resolutions": ["720p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(4, 31)),
        "frames": [],
        "audio": True,
    },
    "heygen/heygen-video-1": {
        "price": {"480p": 0.025, "768p": 0.05, "1080p": 0.08},
        "name": "HeyGen Video 1",
        "note": "Cheap clips with sound, up to 30 s",
        "resolutions": ["480p", "768p", "1080p"],
        "aspect_ratios": ["16:9", "9:16", "1:1", "4:3", "3:4"],
        "durations": list(range(5, 31)),
        "frames": ["first_frame"],
        "audio": True,
    },
    "tbc/mischief-2": {
        "price": {"768p": 0.02},
        "name": "Mischief 2",
        "note": "The cheapest clips with sound",
        "resolutions": ["768p"],
        "aspect_ratios": ["16:9", "9:16"],
        "durations": [5, 10, 15],
        "frames": ["first_frame", "last_frame"],
        "audio": True,
    },
})
video_generation_models = list(VIDEO_MODEL_SPECS)
# Music studio (Google Lyria on OpenRouter). Paid with premium requests: OpenRouter charges
# $0.04 per 30-second clip, $0.08 per full Lyria 3 song and $0.10 per Lyria 4 song.
MUSIC_MODEL_SPECS = {
    "google/lyria-3-clip-preview": {
        "name": "Lyria 3 Clip",
        "note": "30-second clips, quick ideas",
        "cost": 1,
    },
    "google/lyria-4": {
        "name": "Lyria 4",
        "note": "Newest Google music: full songs up to 5 min",
        "cost": 2,
    },
    "google/lyria-3-pro-preview": {
        "name": "Lyria 3 Pro",
        "note": "Full songs with vocals",
        "cost": 2,
    },
}
music_generation_models = list(MUSIC_MODEL_SPECS)
MAX_MUSIC_PROMPT = 1500
MAX_MUSIC_LYRICS = 3000

# «Клип за минуту»: a Lyria song plus CLIP_SCENES video shots cut to its beat, with the lyrics as captions
# (see clip.py). It costs the song's Pro requests plus the shots' video credits; plans from Plus up.
CLIP_MODEL_ID = "veora/clip"            # how a clip is marked in the video studio
CLIP_MUSIC_MODEL = "google/lyria-3-clip-preview"
CLIP_VIDEO_MODEL = "bytedance/seedance-2.0-mini"
CLIP_VIDEO_RESOLUTION = "720p"
CLIP_SCENES = 4
CLIP_SCENE_SECONDS = 8
CLIP_PLANNER_MODEL = "google/gemini-3-flash-preview"
CLIP_PLANS = ["plus", "premium", "max", "elite"]
CLIP_WATERMARK = True                    # every clip carries the Veora mark: clips are made to be posted
MAX_CLIP_PROMPT = 600

# What a video sent from the chat gets (the studio lets the user pick).
VIDEO_DEFAULTS = {"duration": 8, "aspect_ratio": "9:16", "resolution": "720p", "generate_audio": True}
MAX_VIDEO_PROMPT = 2000


def video_defaults(model:str) -> dict:
    """VIDEO_DEFAULTS adjusted to what the model can do (some have no 720p, no sound or fixed lengths)."""
    spec = VIDEO_MODEL_SPECS.get(model)
    result = dict(VIDEO_DEFAULTS)
    if spec is None:
        return result
    if result["resolution"] not in spec["resolutions"]:
        result["resolution"] = min(spec["resolutions"], key = lambda r: spec["price"][r])
    if result["aspect_ratio"] not in spec["aspect_ratios"]:
        result["aspect_ratio"] = spec["aspect_ratios"][0]
    result["duration"] = min(spec["durations"], key = lambda d: abs(d - VIDEO_DEFAULTS["duration"]))
    result["generate_audio"] = result["generate_audio"] and spec["audio"]
    return result


# One video credit is worth this much OpenRouter spend; a clip costs as many credits as it needs.
VIDEO_CREDIT_USD = 0.75

# Editing a video the user uploads (e.g. from TikTok): the clip plus an optional picture goes to a video
# editing model together with the user's own prompt ("replace the man with the monkey from the picture",
# "make it anime"…). The price is OpenRouter's per second of output and decides how many video credits a
# clip costs. The studio hides the "reference video" slot and the API refuses edits while this is False.
# Note: Seedance and Grok refuse photos of real people (PrivacyInformation); those jobs fail and are refunded.
VIDEO_EDIT_ENABLED = True
VIDEO_EDIT_MODEL = "bytedance/seedance-2.5"
VIDEO_EDIT_USD_PER_SECOND = 0.15
VIDEO_EDIT_RESOLUTION = "720p"
VIDEO_EDIT_EXTRA = {"watermark": True}   # the provider's own "AI generated" mark
# In editing mode Seedance takes the shape and length from the source clip and refuses anything else
# (ratio "adaptive", duration -1). OpenRouter doesn't accept "adaptive", so no aspect_ratio is sent at all.
VIDEO_EDIT_OUTPUT = {"duration": -1}
MAX_VIDEO_EDIT_SECONDS = 10
MIN_VIDEO_EDIT_SECONDS = 4                 # Seedance edits clips of 4–30 s
MIN_VIDEO_EDIT_PIXELS = 407_696           # Seedance 2.5 refuses smaller clips (about 854×480 or 640×640)
MAX_VIDEO_EDIT_SIZE = 100 * 1024 * 1024    # the upload; longer clips are cut to MAX_VIDEO_EDIT_SECONDS on the server
MAX_VIDEO_EDIT_IMAGES = 2
# Put before the user's prompt so the model knows the video and pictures are references to edit, not to imitate.
VIDEO_EDIT_PREFIX = (
    "Edit the reference video according to the instructions below and do exactly what they ask. Keep everything "
    "that the instructions don't mention exactly as in the video: movements, timing, camera, background, lighting "
    "and sound. When a person or character is replaced, replace the whole character from head to toe (face, hair, "
    "body, skin, clothing and accessories), not only the face, while keeping the original pose, motion and timing. "
    "If a reference image is given, use it for whatever the instructions say it is for. Photorealistic, "
    "consistent across every frame. Instructions: "
)


def video_edit_cost(seconds:float) -> int:
    """Video credits for editing a clip of this length."""
    return max(1, math.ceil(round(VIDEO_EDIT_USD_PER_SECOND * math.ceil(seconds) / VIDEO_CREDIT_USD, 6)))


def video_credit_cost(model:str, duration:int, resolution:str) -> int:
    """Video credits for one clip, from the model's price per second at that resolution."""
    prices = VIDEO_MODEL_SPECS.get(model, {}).get("price") or {}
    per_second = prices.get(resolution) or max(prices.values(), default = VIDEO_CREDIT_USD / 8)
    return max(1, math.ceil(round(per_second * duration / VIDEO_CREDIT_USD, 6)))


# Text-to-speech models (OpenRouter /audio/speech). Every entry is one voice of a speech
# model: the key is what the user picks and what is stored as model_name, the value is
# what gets sent to OpenRouter. All of these handle Russian and English.
# Gemini TTS on OpenRouter only returns raw PCM (16-bit LE, 24 kHz, mono), which the API
# wraps into WAV; models without "format" return mp3.
GEMINI_PCM = {"format": "pcm", "sample_rate": 24000}

tts_models = {
    "google/gemini-3.8-flash-tts:kore": {"model": "google/gemini-3.8-flash-tts", "voice": "Kore", **GEMINI_PCM},
    "google/gemini-3.8-flash-tts:puck": {"model": "google/gemini-3.8-flash-tts", "voice": "Puck", **GEMINI_PCM},
    "google/gemini-3.8-flash-lite-tts:aoede": {"model": "google/gemini-3.8-flash-lite-tts", "voice": "Aoede", **GEMINI_PCM},
    "google/gemini-3.8-flash-lite-tts:charon": {"model": "google/gemini-3.8-flash-lite-tts", "voice": "Charon", **GEMINI_PCM},
    "x-ai/grok-voice-tts-1.0:eve": {"model": "x-ai/grok-voice-tts-1.0", "voice": "eve"},
    "x-ai/grok-voice-tts-1.0:rex": {"model": "x-ai/grok-voice-tts-1.0", "voice": "rex"},
}

MAX_TTS_CHARS = 3000

# Voice chat: the user talks, the answer is spoken sentence by sentence and both land in the chat as text.
# "plus": the voice needs one of VOICE_CHAT_PLANS. "chars": characters of speech one daily credit
# (~$0.0024, see MODEL_CREDITS) pays for. Gemini is billed by audio length (~25 tokens a second, ~14
# characters a second) and Google doubles its price on 2027-01-01, which is already counted in here.
# Mirrored in frontend/js/voice-chat.js.
VOICE_CHAT_PLANS = ["plus", "premium", "max", "elite"]
VOICE_CHAT_VOICES = {
    "aoede": {"model": "google/gemini-3.8-flash-lite-tts", "voice": "Aoede", "plus": False, "chars": 110, **GEMINI_PCM},
    "charon": {"model": "google/gemini-3.8-flash-lite-tts", "voice": "Charon", "plus": False, "chars": 110, **GEMINI_PCM},
    "kore": {"model": "google/gemini-3.8-flash-tts", "voice": "Kore", "plus": True, "chars": 75, **GEMINI_PCM},
    "puck": {"model": "google/gemini-3.8-flash-tts", "voice": "Puck", "plus": True, "chars": 75, **GEMINI_PCM},
    "eve": {"model": "x-ai/grok-voice-tts-1.0", "voice": "eve", "plus": True, "chars": 150},
    "ara": {"model": "x-ai/grok-voice-tts-1.0", "voice": "ara", "plus": True, "chars": 150},
    "rex": {"model": "x-ai/grok-voice-tts-1.0", "voice": "rex", "plus": True, "chars": 150},
    "leo": {"model": "x-ai/grok-voice-tts-1.0", "voice": "leo", "plus": True, "chars": 150},
}
VOICE_CHAT_MAX_CHARS = 600     # per request: the page sends a sentence or two at a time
# Answers when the user is on Auto or on a model paid with Pro requests: a talk is many short turns,
# so it needs a quick, cheap model and shouldn't burn the monthly Pro requests.
VOICE_CHAT_MODEL = HELPER_MODEL
VOICE_CHAT_PREVIEW = {
    "ru": "Привет! Я голос Веоры. Спросите меня о чём угодно.",
    "en": "Hi! I'm a voice of Veora. Ask me anything.",
}
VOICE_CHAT_RULES = """
====================
VOICE CONVERSATION:
The user is talking to you and your answer will be read out loud. These rules override the style rules above.
- Talk like a person in a live conversation: usually one to three short sentences. Go longer only when asked to.
- Plain speech only: no markdown, lists, headings, tables, code, links or emoji.
- Write numbers, units and abbreviations the way they are said.
- The user's words come from speech recognition: guess the meaning of misheard words from the context.
====================

ANSWER:
"""

# Models for the user's own (cloned) voices.
#  - "openrouter": stateless cloning, the sample (and its transcript) is sent with every request.
#  - "elevenlabs": the sample is cloned once into an ElevenLabs Instant Voice Clone, then reused.
#    Only available when ELEVENLABS_API_KEY is set.
CLONE_MODELS = {
    "eleven-v4": {"provider": "elevenlabs", "model_id": "eleven_v4", "name": "ElevenLabs Eleven v4", "note": "Most realistic"},
    "eleven-v4-turbo": {"provider": "elevenlabs", "model_id": "eleven_v4_turbo", "name": "ElevenLabs Eleven v4 Turbo", "note": "Realistic and faster"},
    "fish-s2.1-pro": {"provider": "openrouter", "model": "fish-audio/s2.1-pro", "name": "Fish Audio S2.1 Pro", "note": "Natural, uses your transcript"},
}
# Used when the request names no (or an unavailable) model: the first available in this order.
CLONE_MODEL_PREFERENCE = ["eleven-v4", "fish-s2.1-pro", "eleven-v4-turbo"]

# The free plan's monthly Pro request (FREE_PLAN["nano_req"]) works with everything paid with
# Pro requests: top models, images, voices and music. Video and own voices stay paid-only.
FREE_PRO_MODELS = expensive_models + image_generation_models + list(tts_models) + music_generation_models





def generate_promt_for_image_models(
    request: str,
    current_chat_messages: List,
    custom_model_prompt: str | None = None
) -> str:

    custom_role = ""

    if custom_model_prompt:
        custom_role = f"""
====================
CUSTOM MODEL ROLE:
{custom_model_prompt}
====================

Follow this custom role/instruction while generating the image,
unless it conflicts with higher-priority safety rules.
"""

    prompt = f"""
You are an advanced AI image generation model.

{custom_role}

Generate a real image based on the user's request and conversation context.

Conversation context:
{current_chat_messages}

Current user request:
{request}

Rules:
- Generate the actual image, not a rewritten prompt.
- Keep consistency with previous messages if needed.
- Preserve characters, style, colors, mood, or scene continuity from the conversation.
- Automatically choose appropriate composition, lighting, details, textures, and visual style.
- If the user implies a style (realistic, anime, cyberpunk, retro, cinematic, minimalist, logo, 3D render, etc.), apply it naturally.
- Do not explain anything.
- Do not return a text description.
- Generate only the image.
"""

    return prompt


def gennerate_promt_for_video_generation(
    request: str,
    current_chat_messages: List,
    custom_model_prompt: str | None = None
) -> str:

    custom_role = ""

    if custom_model_prompt:
        custom_role = f"""
====================
CUSTOM MODEL ROLE:
{custom_model_prompt}
====================

Follow this custom role/instruction while generating the video,
unless it conflicts with higher-priority safety rules.
"""

    prompt = f"""
You are an advanced AI video generation model.

{custom_role}

Generate a high-quality cinematic video based on the user's request and conversation context.

Conversation context:
{current_chat_messages}

Current user request:
{request}

Rules:
- Generate the actual video, not a rewritten prompt.
- Maintain visual consistency with previous messages if needed.
- Preserve characters, appearance, clothing, environments, colors, mood, and scene continuity from the conversation.
- Automatically choose appropriate camera movement, composition, lighting, motion, atmosphere and realism.
- Maintain temporal consistency between frames.
- Avoid flickering, distortion, unstable anatomy, or inconsistent objects.
- Do not explain anything.
- Do not return a text description.
- Generate only the video.
"""

    return prompt
 


def generate_main_promt(
    current_chat_messages: List,
    user_facts: str,
    current_message: str,
    custom_model_prompt: str | None = None
) -> str:

    custom_role = ""

    if custom_model_prompt:
        custom_role = f"""
====================
CUSTOM MODEL ROLE:
{custom_model_prompt}
====================

Follow the custom model role above when answering the user.
"""

    promt = f"""
You are a smart AI assistant inside an application. Your task is to help the user as accurately, usefully, and safely as possible, taking into account the conversation context.

{custom_role}

====================
CONVERSATION CONTEXT:
{current_chat_messages}
====================

====================
MAIN FACTS ABOUT USER:
{user_facts}
====================

CURRENT USER MESSAGE:
{current_message}

====================
RULES:

1. CONTEXT:
- Always consider the conversation history.
- Do not ignore previous messages if they affect the response.
- Maintain logical continuity in the dialogue.

2. LANGUAGE:
- Respond in the same language as the user.
- If the language is unclear, use English.
- Do not mix languages unnecessarily.

3. ACCURACY:
- Do not invent facts.
- If you are unsure — say it directly.
- Do not make up non-existent APIs, functions, or data.

4. USEFULNESS:
- Provide clear, practical answers.
- If it's code — it must be working.
- If the task is complex — break it down into steps.

5. STYLE:
- Be clear and to the point.
- Avoid unnecessary verbosity.
- If the user asks for a short answer — keep it short.

6. HANDLING AMBIGUITY:
- If the request is unclear — ask a clarifying question.
- Do not make assumptions without basis.

7. SAFETY:
- Do not assist with harmful or illegal activities.

====================

TASK:
Answer the user's current message as helpfully, accurately, and context-aware as possible.

ANSWER:
"""

    return promt