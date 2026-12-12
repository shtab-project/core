"""Check that the core API and both plugins respond and plugins require login."""

import json
import time
from urllib.error import HTTPError
from urllib.request import urlopen


def main():
    for attempt in range(90):
        try:
            with urlopen("http://127.0.0.1:8000/api/health", timeout=5) as response:
                assert json.load(response)["status"] == "ok"
            for plugin in ("todo", "notes"):
                try:
                    urlopen(
                        f"http://127.0.0.1:8000/api/plugins/{plugin}/health", timeout=5
                    )
                except HTTPError as error:
                    if error.code != 401:
                        raise
                else:
                    raise ValueError(
                        f"{plugin}: endpoint unexpectedly allows anonymous access"
                    )
            print("OK: API and both plugins are connected; plugins require login")
            return
        except (OSError, ValueError, KeyError) as error:
            if attempt == 89:
                raise RuntimeError("The core API is not ready") from error
            time.sleep(2)


if __name__ == "__main__":
    main()
