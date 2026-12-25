
(function () {
    "use strict";

    const searchInput = document.getElementById("movieSearch");
    const languageSelect = document.getElementById("movieLanguage");
    const searchButton = document.getElementById("searchButton");
    const resultsContainer = document.getElementById("results");
    const message = document.getElementById("message");

    // This script is also loaded by pages without movie search.
    if (
        !searchInput ||
        !languageSelect ||
        !searchButton ||
        !resultsContainer ||
        !message
    ) return;

    async function searchMovies() {
        const query = searchInput.value.trim();
        const language = languageSelect.value;

        resultsContainer.replaceChildren();

        if (!query) {
            message.textContent = "Please enter a movie name.";
            return;
        }

        message.textContent = "Searching movies...";
        searchButton.disabled = true;

        try {
            const params = new URLSearchParams({
                q: query,
                language: language
            });

            const response = await fetch(
                `/api/movies/search?${params.toString()}`
            );

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(result.message || "Unable to search movies.");
            }

            const movies = result.data.items || [];

            if (movies.length === 0) {
                message.textContent =
                    `No ${language === "all" ? "" : language + " "}movies found.`;
                return;
            }

            message.textContent = `${movies.length} movie(s) found.`;

            movies.forEach(movie => {
                const card = document.createElement("div");
                card.className = "movie-card";
                card.tabIndex = 0;
                card.setAttribute("role", "button");

                const poster = document.createElement("img");
poster.alt = `${movie.title} poster`;
poster.loading = "lazy";

poster.onerror = () => {
    poster.onerror = null;
    poster.style.display = "none";
};

async function loadPoster() {
    try {
        let posterUrl = movie.poster;

        if (!posterUrl) {
            const response = await fetch(
                `/api/movies/${encodeURIComponent(movie.id)}`
            );

            const result = await response.json();
            posterUrl = result.data?.film?.poster;
        }

        if (posterUrl) {
            poster.src = posterUrl;
        } else {
            poster.style.display = "none";
        }
    } catch (error) {
        poster.style.display = "none";
    }
}

loadPoster();

                const info = document.createElement("div");
                info.className = "movie-info";

                const title = document.createElement("h3");
                title.textContent = movie.title;

                const year = document.createElement("p");
                year.textContent = movie.year || "Year unavailable";

                const director = document.createElement("p");
                director.textContent =
                    movie.directors?.join(", ") || "Director unavailable";

                info.append(title, year, director);
                card.append(poster, info);

                const selectMovie = () => {
                    if (window.loadInlineMovie) {
                        window.loadInlineMovie(movie.id);
                    }
                };

                card.addEventListener("click", selectMovie);

                card.addEventListener("keydown", event => {
                    if (event.key === "Enter" || event.key === " ") {
                        event.preventDefault();
                        selectMovie();
                    }
                });

                resultsContainer.appendChild(card);
            });

        } catch (error) {
            message.textContent = error.message;
        } finally {
            searchButton.disabled = false;
        }
    }

    searchButton.addEventListener("click", searchMovies);

    searchInput.addEventListener("keydown", event => {
        if (event.key === "Enter") searchMovies();
    });

    languageSelect.addEventListener("change", () => {
        if (searchInput.value.trim()) {
            searchMovies();
        }
    });

})();
