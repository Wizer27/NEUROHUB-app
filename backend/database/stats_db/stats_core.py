from backend.database.stats_db.stats_models import metadata_obj,stats_table
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from dotenv import load_dotenv
import os
import asyncio
import logging
import uuid
from typing import List,Optional
from sqlalchemy import select,func
from datetime import datetime,timezone
from backend.database.messages_database.messages_core import count_model_messages
from backend.api.config import database_url,async_engine

logger = logging.getLogger(__name__)




async def drop_table():
    async with async_engine.begin() as conn:
        await conn.run_sync(metadata_obj.drop_all)

async def create_table():
    async with async_engine.begin() as conn:
        await conn.run_sync(metadata_obj.create_all)

async def get_date_last_update():
    async with AsyncSession(async_engine) as conn:
        try:
            stmt = select(stats_table.c.updated_at)
            res = await conn.execute(stmt)
            return res.scalar_one_or_none()
        except Exception:
            logger.exception("STATS SQL ERROR")
            return ""



async def write_models_stats(models_stats:dict):
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            try:
                stmt = stats_table.update().values(
                    model_usage = models_stats,
                    updated_at = datetime.now(timezone.utc)
                )
                await conn.execute(stmt)
            except Exception:
                logger.exception("STATS SQL ERROR")
                return

async def get_models_stats() -> dict:
    async with AsyncSession(async_engine) as conn:
        try:
            stmt = select(stats_table.c.model_usage)
            res = await conn.execute(stmt)
            data = res.scalar_one_or_none()
            if data is not None:
                return data
            return {}
        except Exception:
            logger.exception("STATS SQL ERROR")
            return {}



models_default = {
    "anthropic/claude-fable-5.2": 0,
    "google/gemini-4-carbon": 0,
    "google/gemini-helium": 0,
    "qwen/qwen4-max": 0,
    "z-ai/glm-5.4": 0,
    "minimax/minimax-m4": 0,
    "moonshotai/kimi-k3.1-pro": 0,
    "sourceful/riverflow-v2.7-pro": 0,
    "tencent/hy-image-v3.5-preview": 0,
    "anthropic/claude-opus-5.6": 0,
    "anthropic/claude-sonnet-5.6": 0,
    "anthropic/claude-haiku-5.5": 0,
    "google/gemini-4-neon": 0,
    "google/gemini-3.8-flash": 0,
    "x-ai/grok-4.7": 0,
    "deepseek/deepseek-v4.1-flash": 0,
    "qwen/qwen3.8-flash": 0,
    "meta/muse-ember-1.1": 0,
    "mistralai/mistral-5-flash": 0,
    "z-ai/glm-5.3-flash": 0,
    "minimax/minimax-m3.1-flash": 0,
    "google/gemini-nano-banana-3": 0,
    "bytedance-seed/seedream-5-5": 0,
    "black-forest-labs/flux-3-1-image": 0,
    "x-ai/grok-imagine-image-2.0": 0,
    "qwen/qwen-image-3-pro": 0,
    "meta/muse-image-2": 0,
    "minimax/minimax-h3-image": 0,
    "google/gemini-3-flash-preview": 0,
    "google/gemini-2.5-flash": 0,
    "openai/gpt-5.4-mini": 0,
    "openai/gpt-4o": 0,
    "openai/gpt-6-luna": 0,
    "openai/gpt-6.2-sol": 0,
    "openai/gpt-6.3-astra": 0,
    "openai/gpt-image-2.6-sunburst": 0,
    "google/gemma-4-26b-a4b-it": 0,
    "anthropic/claude-opus-4.6": 0,
    "anthropic/claude-sonnet-4.6": 0,
    "mistralai/mistral-large-4-0": 0,
    "google/gemini-3-pro-image": 0,

    "google/gemini-2.5-flash-lite": 0,
    "google/gemini-2.5-flash-image-preview": 0,
    "google/gemini-3.1-flash-lite": 0,
    "google/gemini-3.1-flash-image": 0,

    "google/gemma-3-4b-it": 0,
    "google/gemma-3-12b-it": 0,
    "google/gemma-3-27b-it": 0,
    "google/gemma-4-31b-it": 0,
    "google/gemma-4-31b-it:free": 0,

    "qwen/qwen2.5-vl-72b-instruct": 0,
    "qwen/qwen3-vl-8b-instruct": 0,
    "qwen/qwen3-vl-8b-thinking": 0,
    "qwen/qwen3-vl-30b-a3b-instruct": 0,
    "qwen/qwen3-vl-30b-a3b-thinking": 0,

    "meta-llama/llama-4-maverick": 0,
    "meta-llama/llama-4-scout": 0,

    "mistralai/mistral-small-2603": 0,

    "rekaai/reka-edge": 0,
    "bytedance-seed/seed-2.0-mini": 0,
    "bytedance/ui-tars-1.5-7b": 0,
    "z-ai/glm-4.6v": 0,
    "moonshotai/kimi-k3.2-flash": 0,
}


async def write_default():
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            try:
                stmt = stats_table.insert().values(
                    model_usage = models_default,
                    updated_at = datetime.now(timezone.utc)
                )
                await conn.execute(stmt)
            except Exception:
                logger.exception("STATS SQL ERROR")
                return

