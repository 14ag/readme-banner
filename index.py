import os
import random
import hashlib
import asyncio
from pathlib import Path
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Response

from api.data import Database

# load env vars from .env in local dev
load_dotenv()

app = FastAPI(title="readme banner", telemetry={"logs": False})

# path to the images folder relative to this file
IMG_DIR = Path(__file__).parents[0] / "src" / "img"

# total number of banner images in src/img
IMAGES_paths = list(IMG_DIR.glob("*.webp"))

IMAGES = [i.name for i in IMAGES_paths]

RATE_LIMIT_TIME = 2


value_bindings = {
    "host": os.environ.get("REDIS_DATA_HOST"),
    "port": os.environ.get("REDIS_DATA_PORT"),
    "username": os.environ.get("REDIS_DATA_USERNAME"),
    "password": os.environ.get("REDIS_DATA_PASSWORD"),
}

db = Database(**value_bindings)


def serve_image(img_: str) -> Response:

    image_ = IMG_DIR / img_
    # return 404 if the file is somehow missing
    if not image_.exists():
        raise HTTPException(status_code=410, detail="Image not found")

    img_bytes = image_.read_bytes()

    return Response(
        content=img_bytes,
        media_type="image/webp",
        status_code=200,
        headers={
            # prevent GitHub and CDNs from caching this response
            "Cache-Control": "no-cache no-store must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


# deterministic delay in the server before the db read
async def jitter(string):
    digest = hashlib.md5(string.encode()).digest()
    value = int.from_bytes(digest[:8], byteorder="big", signed=False)
    timer = value % 31
    await asyncio.sleep(timer)


async def verify_banner_key(x_banner_key: str) -> None:
    expected_key = os.environ.get("BANNER_KEY", "")
    if not x_banner_key or x_banner_key != expected_key:
        raise HTTPException(status_code=401, detail="unauthorised")


@app.get("/banner")
async def main(
    repo_name: str = Header(default="readme-banner", alias="repo-name"),
    x_banner_key: str = Header(default="", alias="X-Banner-Key"),
) -> Response:
    # --- step 1: verify the api key ---
    await verify_banner_key(x_banner_key)

    # --- step 2: request jitter ---
    await jitter(repo_name)

    # --- step 3: db ---
    db_data = db.get_data()
    rate_result = db_data["rate_limit"]

    available_at_str: str = rate_result.setdefault(
        repo_name, datetime.now(timezone.utc).isoformat()
    )

    available_at = datetime.fromisoformat(available_at_str.replace("Z", "+00:00"))

    now = datetime.now(timezone.utc)
    if now < available_at:
        raise HTTPException(status_code=429, detail="too many requests")

    # --- update the rate limit ---
    new_available_at = (now + timedelta(seconds=RATE_LIMIT_TIME)).isoformat()
    db_data["rate_limit"].update({repo_name: new_available_at})

    # --- if all 30 images have been shown reset the cycle ---
    shown_banners0 = db_data["shown_banners"].copy()  # backup the set
    all_images = set(IMAGES)
    unseen = all_images.difference(db_data["shown_banners"])
    if not unseen:
        unseen = list(all_images)
        db_data["shown_banners"].clear()
    else:
        unseen = list(unseen)

    # --- pick a random unseen image record this image as shown in the current cycle ---
    image_ = random.choice(unseen)
    db_data["shown_banners"].add(image_)

    # --- serve the image update db ---
    if not shown_banners0 == db.get_data()["shown_banners"]:
        return main(repo_name, x_banner_key)
    else:
        try:
            db.set_data(db_data)
        except Exception as e:
            raise HTTPException(status_code=500, detail=e)
        else:
            return serve_image(image_)


@app.post("/reset")
async def reset_banner_cycle(
    repo_name: str = Header(default="readme-banner", alias="repo-name"),
    x_banner_key: str = Header(default="", alias="X-Banner-Key"),
):
    verify_banner_key(x_banner_key)
    db_data = {"rate_limit": {repo_name: datetime.now(timezone.utc).isoformat()}}
    try:
        db.reset_data(db_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=e)
    else:
        return Response(status_code=200)


@app.get("/")
@app.get("/health")
async def health():
    # simple liveness check endpoint for debugging
    return Response(
        content="Backend is doing fine", status_code=200, media_type="text/plain"
    )
