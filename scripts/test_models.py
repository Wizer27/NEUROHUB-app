"""Checks that the video and photo studio models really answer on OpenRouter (it spends real money).

    OPEN_AI=sk-or-... python scripts/test_models.py            only shows the list and the price
    OPEN_AI=sk-or-... python scripts/test_models.py --run      makes the shortest, cheapest clip on every model
    ... --run runway/gen-4.5 google/gemini-nano-banana-3       only these models

Run it from the project root on the server (it reads backend/api/config.py, so it needs the same .env).
"""
import asyncio
import os
import sys
import time

import aiohttp

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from backend.api.config import IMAGE_MODEL_SPECS, VIDEO_MODEL_SPECS   # loads .env too

URL = "https://openrouter.ai/api/v1"
PROMPT = "A paper boat drifting down a calm stream in a green forest, morning light"


def cheapest(spec:dict) -> tuple:
    resolution = min(spec["resolutions"], key = lambda r: spec["price"][r])
    return resolution, min(spec["durations"]), spec["price"][resolution] * min(spec["durations"])


async def try_video(session, model:str) -> str:
    spec = VIDEO_MODEL_SPECS[model]
    resolution, duration, _ = cheapest(spec)
    body = {"model": model, "prompt": PROMPT, "duration": duration, "resolution": resolution, "aspect_ratio": "16:9"}
    if spec["audio"]:
        body["generate_audio"] = True
    async with session.post(f"{URL}/videos", json = body) as response:
        if response.status >= 300:
            return f"FAIL {response.status}: {(await response.text())[:300]}"
        job = await response.json()
    deadline = time.monotonic() + 15 * 60
    while job.get("status") not in ("completed", "failed", "cancelled", "expired"):
        if time.monotonic() > deadline:
            return "FAIL: timed out"
        await asyncio.sleep(5)
        async with session.get(job.get("polling_url") or f"{URL}/videos/{job['id']}") as response:
            job = await response.json()
    return "OK" if job["status"] == "completed" else f"FAIL {job['status']}: {job.get('error')}"


async def try_image(session, model:str) -> str:
    body = {"model": model, "prompt": PROMPT, "aspect_ratio": "1:1", "resolution": "1K"}
    async with session.post(f"{URL}/images", json = body) as response:
        if response.status >= 300:
            return f"FAIL {response.status}: {(await response.text())[:300]}"
        data = (await response.json()).get("data")
    return "OK" if data else "FAIL: no image"


async def main() -> None:
    args = [a for a in sys.argv[1:] if a != "--run"]
    known = list(VIDEO_MODEL_SPECS) + list(IMAGE_MODEL_SPECS)
    chosen = args or known
    if unknown := [m for m in chosen if m not in known]:
        sys.exit(f"Not in config.py: {', '.join(unknown)}")
    total = 0
    for model in chosen:
        if model in VIDEO_MODEL_SPECS:
            resolution, duration, usd = cheapest(VIDEO_MODEL_SPECS[model])
            total += usd
            print(f"  {model}: {duration} s, {resolution}, ~${usd:.2f}")
        else:
            print(f"  {model}: one 1K picture")
    print(f"Videos cost ~${total:.2f} together; pictures are extra (usually $0.01-0.15 each).")
    if "--run" not in sys.argv:
        print("Nothing was generated. Add --run to test for real.")
        return

    limit = asyncio.Semaphore(4)
    headers = {"Authorization": f"Bearer {os.environ['OPEN_AI']}"}
    async with aiohttp.ClientSession(headers = headers, timeout = aiohttp.ClientTimeout(total = 300)) as session:
        async def one(model:str) -> bool:
            async with limit:
                started = time.monotonic()
                try:
                    result = await (try_video if model in VIDEO_MODEL_SPECS else try_image)(session, model)
                except Exception as e:
                    result = f"FAIL: {e!r}"
                print(f"[{model}] {result} ({time.monotonic() - started:.0f}s)", flush = True)
                return result == "OK"
        results = await asyncio.gather(*[one(m) for m in chosen])
    print(f"{sum(results)} of {len(results)} work")


if __name__ == "__main__":
    asyncio.run(main())
