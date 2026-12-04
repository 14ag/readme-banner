import json
import redis
from typing import Dict, Any, Optional


class Database:
    """Simple Redis-backed storage for the readme-banner data."""

    client: redis.Redis

    data = dict(shown_banners=list(), rate_limit=dict())

    def __init__(
        self, host: str, port: int, username: Optional[str], password: Optional[str]
    ) -> None:
        self.client = redis.Redis(
            host=host,
            port=port,
            username=username,
            password=password,
            decode_responses=True,
        )
        # Initialize key atomically: set only if it does not exist
        # self.client.set("readme-banner", json.dumps(), nx=True)

    def get_data(self) -> Dict[str, Any]:

        if self.client.exists("readme-banner"):
            try:
                raw_data = self.client.get("readme-banner")
            except Exception as e:
                return e
            else:
                self.data = json.loads(raw_data)
        shown_banner_set = set(self.data["shown_banners"])
        self.data.update({"shown_banners": shown_banner_set})
        return self.data

    def set_data(self, data: Dict[str, Any]) -> None:
        shown_banner_arr = list(str(i) for i in data["shown_banners"])
        data.update({"shown_banners": shown_banner_arr})
        try:
            self.client.set("readme-banner", json.dumps(data))
        except Exception as e:
            return e

    def reset_data(self, data: Dict[str, Any]) -> None:
        self.data.update({"rate_limit": data["rate_limit"]})
        try:
            self.client.set("readme-banner", json.dumps(self.data))
        except Exception as e:
            return e
