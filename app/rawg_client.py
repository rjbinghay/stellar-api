from urllib.error import HTTPError
import json
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen

from flask import current_app


def fetch_games(page_size: str | None = None, page: str | None = None):
    initial_payload = fetch_resource("/games", page_size=page_size, page=page)
    return initial_payload


def fetch_genres(page_size: str | None = None, page: str | None = None):
    return fetch_resource("/genres", page_size=page_size, page=page)


def fetch_game_detail(game_id: int):
    return fetch_resource(f"/games/{game_id}")


def fetch_resource(path: str, page_size: str | None = None, page: str | None = None):
    base_url = current_app.config["RAWG_BASE_URL"].rstrip("/")
    api_key = current_app.config["RAWG_API_KEY"]
    if not api_key:
        raise ValueError("RAWG_API_KEY is not configured")

    params = {"key": api_key}
    if page_size:
        params["page_size"] = page_size
    if page:
        params["page"] = page

    url = f"{base_url}{path}?{urlencode(params)}"
    print("RAWG request URL:", url)

    api_request = Request(url, headers={"Accept": "application/json"})

    try:
        with urlopen(api_request, timeout=30) as response:
            payload = response.read().decode("utf-8")
            print("RAWG status:", response.status)
            # print("RAWG response:", payload)
            return json.loads(payload)
    except HTTPError as exc:
        error_payload = exc.read().decode("utf-8")
        print("RAWG error status:", exc.code)
        print("RAWG error response:", error_payload)
        raise


def fetch_absolute_url(url: str):
    parsed = urlparse(url)
    api_key = current_app.config["RAWG_API_KEY"]
    query = parse_qs(parsed.query)
    query["key"] = [api_key]
    flattened_query = {key: values[-1] for key, values in query.items()}
    normalized_url = f"{parsed.scheme}://{parsed.netloc}{parsed.path}?{urlencode(flattened_query)}"
    api_request = Request(normalized_url, headers={
                          "Accept": "application/json"})
    with urlopen(api_request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))
