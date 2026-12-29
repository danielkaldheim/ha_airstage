"""Local API that reports commanded values without waiting for a poll."""

import time

from pyairstage.airstageApi import ApiLocal

# Keep a commanded value until a poll started after the command has finished.
HOLD_SECONDS = 15


class OptimisticApiLocal(ApiLocal):
    """ApiLocal which overlays recently commanded values on the polled data."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.on_change = None
        self._polled = {}
        self._pending = {}

    async def get_devices(self, *args, **kwargs) -> dict[str, dict]:
        self._polled = await super().get_devices(*args, **kwargs)
        return self._with_pending()

    def _with_pending(self) -> dict[str, dict]:
        now = time.monotonic()
        pending = {n: v for n, (v, expires) in self._pending.items() if expires > now}
        return {
            key: {
                **device,
                "parameters": [
                    {**p, "value": pending.get(p["name"], p["value"])}
                    for p in device["parameters"]
                ],
            }
            for key, device in self._polled.items()
        }

    async def set_parameter(self, dsn: str, name: str, value: str):
        self._pending[name] = (str(value), time.monotonic() + HOLD_SECONDS)
        self.on_change(self._with_pending())
        accepted = False
        try:
            response = await super().set_parameter(dsn, name, value)
            accepted = response.get("result") == "OK"
            return response
        finally:
            if not accepted:
                self._pending.pop(name, None)
                self.on_change(self._with_pending())
