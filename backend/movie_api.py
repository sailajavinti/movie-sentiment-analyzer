
import urllib.parse
import urllib.request
import json
import logging

BASE_URL = "https://filmnagar.org/api/v1/films"
TIMEOUT = 15

logger = logging.getLogger(__name__)


class MovieAPIError(Exception):
    """Raised when the external movie API cannot be reached or returns an error."""


def make_api_request(url):
    """Send a request to Film Nagar and return its JSON response."""

    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "CineSense/2.0",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return json.loads(response.read().decode("utf-8"))

    except Exception as error:
        logger.warning("Film Nagar API request failed: %s", error)
        raise MovieAPIError(
            "Unable to connect to the movie database. Please try again."
        ) from error


def search_movies(query, limit=10):
    """Search movies by title."""

    if not isinstance(query, str) or not query.strip():
        raise ValueError("Please enter a movie name.")

    query = query.strip()

    if len(query) > 100:
        raise ValueError("Movie search must be 100 characters or fewer.")

    encoded_query = urllib.parse.urlencode({
        "q": query,
        "limit": limit,
    })

    url = f"{BASE_URL}?{encoded_query}"

    return make_api_request(url)


def get_movie_details(movie_id):
    """Get complete details of a movie using its ID."""

    if not isinstance(movie_id, str):
        raise ValueError("Invalid movie ID.")

    movie_id = movie_id.strip()

    if not movie_id or len(movie_id) > 100:
        raise ValueError("Invalid movie ID.")

    if not all(char.isalnum() or char in "-_" for char in movie_id):
        raise ValueError("Invalid movie ID.")

    url = f"{BASE_URL}/{urllib.parse.quote(movie_id, safe='')}"

    return make_api_request(url)
