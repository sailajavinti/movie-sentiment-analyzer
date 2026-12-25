

(function () {
    "use strict";

    const details = document.getElementById("movieDetails");
    if (!details) return;

    let currentMovieId = null;
    let currentMovieTitle = "";
    let requestNumber = 0;
    let canSubmitReview = false;

    const $ = id => document.getElementById(id);

    function element(tag, text, className = "") {
        const node = document.createElement(tag);
        node.textContent = text || "";
        if (className) node.className = className;
        return node;
    }

    function resetDetails() {
        [
            "movieHeader", "castSection", "ratingsSection",
            "editorialSection", "mediaSection"
        ].forEach(id => $(id).hidden = true);

        [
            "castList", "ratingsList", "consensus",
            "editorialContent", "mediaLinks", "reviewsContainer"
        ].forEach(id => $(id).replaceChildren());

        $("moviePoster").hidden = false;
        $("positiveBar").style.width = "0%";
        $("negativeBar").style.width = "0%";
        $("reviewMessage").textContent = "";
        $("sentimentMessage").textContent = "";
        $("reviewText").value = "";
        $("reviewForm").hidden = true;
        $("watchedQuestion").hidden = false;
        $("watchedMessage").textContent = "";
        canSubmitReview = false;
    }

    async function fetchJSON(url, options = {}) {
        const response = await fetch(url, {
            credentials: "same-origin",
            ...options
        });

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(result.message || "Something went wrong.");
        }

        return result.data;
    }

    function displayMovie(film) {
        $("movieHeader").hidden = false;

        const poster = $("moviePoster");
        poster.hidden = !film.poster;
        if (film.poster) poster.src = film.poster;
        poster.alt = `${film.title} poster`;

        $("movieTitle").textContent = film.title;
        $("movieMeta").textContent = [
            film.year,
            film.languages?.join(", "),
            film.genres?.join(", "),
            film.runtime ? `${film.runtime} minutes` : null
        ].filter(Boolean).join(" | ");

        $("movieSynopsis").textContent =
            film.synopsis || "Synopsis unavailable.";

        $("movieDirector").textContent =
            `Director: ${film.directors?.join(", ") || "Unknown"}`;

        const credits = film.credits || [];
        if (credits.length) {
            $("castSection").hidden = false;
            credits.forEach(person => {
                $("castList").appendChild(element(
                    "p",
                    `${person.name} — ${person.creditedRole || person.role || "Crew"}`
                ));
            });
        }

        const publicReviews = film.context?.publicReviews || {};
        const ratings = publicReviews.ratings || [];

        if (ratings.length || publicReviews.consensus?.score) {
            $("ratingsSection").hidden = false;

            if (publicReviews.consensus?.score) {
                $("consensus").appendChild(element(
                    "h3",
                    `Critic consensus score: ${publicReviews.consensus.score}/10`
                ));
            }

            ratings.forEach(rating => {
                const card = element("div", "", "rating-card");
                card.appendChild(element("h3",
                    `${rating.provider}: ${rating.display}`));
                card.appendChild(element("p",
                    rating.kind === "critic"
                        ? "External critic rating"
                        : "External audience rating"));

                if (rating.reviewUrl) {
                    const link = element("a", "Read original review");
                    link.href = rating.reviewUrl;
                    link.target = "_blank";
                    link.rel = "noopener noreferrer";
                    card.appendChild(link);
                }

                if (!rating.included) {
                    card.appendChild(element(
                        "p", "Not included in the consensus average."
                    ));
                }

                $("ratingsList").appendChild(card);
            });
        }

        const editorial = film.context?.editorial;
        if (editorial) {
            $("editorialSection").hidden = false;
            const content = $("editorialContent");

            content.appendChild(element("h3", editorial.headline));
            content.appendChild(element("p", editorial.verdict));

            if (editorial.score) {
                content.appendChild(element(
                    "p", `Research-based score: ${editorial.score}/10`
                ));
            }

            (editorial.paragraphs || []).forEach(p =>
                content.appendChild(element("p", p))
            );

            content.appendChild(element(
                "p", `Strength: ${editorial.strength || "Not available"}`
            ));
            content.appendChild(element(
                "p", `Reservation: ${editorial.reservation || "Not available"}`
            ));
        }

        const media = film.mediaLinks || [];
        if (media.length) {
            $("mediaSection").hidden = false;

            media.forEach(item => {
                const link = element(
                    "a", `${item.label} (${item.provider})`, "media-link"
                );
                link.href = item.url;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
                $("mediaLinks").append(link, document.createElement("br"));
            });
        }
    }

    async function loadCommunityReviews(id, request) {
        try {
            const data = await fetchJSON(
                `/api/movies/${encodeURIComponent(id)}/reviews`
            );

            if (request !== requestNumber) return;

            $("averageRating").textContent = data.average_rating;
            $("totalReviews").textContent = data.total_reviews;

            const container = $("reviewsContainer");
            container.replaceChildren();

            if (!data.reviews.length) {
                container.textContent = "No community reviews yet.";
                return;
            }

            data.reviews.forEach(review => {
                const card = element("div", "", "rating-card");
                card.append(
                    element("h3", review.full_name),
                    element("p",
                        `Rating: ${"★".repeat(review.rating)}${"☆".repeat(5 - review.rating)}`),
                    element("p", review.review_text),
                    element("small", review.created_at)
                );
                container.appendChild(card);
            });
        } catch (error) {
            if (request === requestNumber) {
                $("reviewsContainer").textContent = error.message;
            }
        }
    }

    async function loadSentiment(id, request) {
        try {
            $("sentimentMessage").textContent =
                "Analyzing community reviews...";

            const data = await fetchJSON(
                `/api/movies/${encodeURIComponent(id)}/sentiment`
            );

            if (request !== requestNumber) return;

            $("analyzedCount").textContent = data.total_analyzed;
            $("positiveCount").textContent = data.positive_count;
            $("negativeCount").textContent = data.negative_count;
            $("positivePercentage").textContent = data.positive_percentage;
            $("negativePercentage").textContent = data.negative_percentage;

            $("positiveBar").style.width =
                `${data.positive_percentage}%`;
            $("negativeBar").style.width =
                `${data.negative_percentage}%`;

            $("sentimentMessage").textContent =
                data.total_analyzed === 0
                    ? "No reviews available for analysis yet."
                    : "Analysis completed using CineSense ML.";

            if (data.skipped_reviews > 0) {
                $("sentimentMessage").textContent +=
                    ` ${data.skipped_reviews} review(s) could not be analyzed.`;
            }
        } catch (error) {
            if (request === requestNumber) {
                $("sentimentMessage").textContent = error.message;
            }
        }
    }

    async function setupReviewLogin() {
        try {
            const response = await fetch("/api/me", {
                credentials: "same-origin"
            });

            if (!response.ok) {
                $("reviewMessage").textContent =
                    "Please log in to submit a review.";

                const link = element("a", " Log in here.");
                link.href = "login.html";
                $("reviewMessage").appendChild(link);
                return false;
            }

            return true;
        } catch {
            $("reviewMessage").textContent =
                "Unable to check login status.";
            return false;
        }
    }

    async function loadInlineMovie(movieId) {
        const request = ++requestNumber;
        currentMovieId = movieId;

        details.hidden = false;
        details.scrollIntoView({ behavior: "smooth", block: "start" });

        resetDetails();
        $("pageMessage").hidden = false;
        $("pageMessage").textContent = "Loading movie details...";

        try {
            const data = await fetchJSON(
                `/api/movies/${encodeURIComponent(movieId)}`
            );

            if (request !== requestNumber) return;

            const film = data.film;
            if (!film) throw new Error("Movie information unavailable.");

            currentMovieTitle = film.title;
            displayMovie(film);

            $("pageMessage").hidden = true;

            const loggedIn = await setupReviewLogin();

            if (request !== requestNumber) return;

            canSubmitReview = loggedIn;

            loadCommunityReviews(movieId, request);
            loadSentiment(movieId, request);

        } catch (error) {
            if (request === requestNumber) {
                $("pageMessage").textContent = error.message;
            }
        }
    }
    $("watchedYes").addEventListener("click", () => {
    if (!canSubmitReview) {
        $("watchedMessage").textContent =
            "Please log in to submit your review.";

        const link = element("a", " Login here.");
        link.href = "login.html";
        $("watchedMessage").appendChild(link);
        return;
    }

    $("watchedQuestion").hidden = true;
    $("reviewForm").hidden = false;
    $("reviewMessage").textContent = "";
});

$("watchedNo").addEventListener("click", () => {
    $("watchedQuestion").hidden = true;
    $("reviewForm").hidden = true;
    $("watchedMessage").textContent =
        "No problem! Watch the movie and come back to share your review.";
});
    $("submitReviewButton").addEventListener("click", async () => {
        const button = $("submitReviewButton");
        const rating = Number($("reviewRating").value);
        const reviewText = $("reviewText").value.trim();

        if (!currentMovieId || !reviewText) {
            $("reviewMessage").textContent =
                "Please write your review first.";
            return;
        }

        button.disabled = true;
        $("reviewMessage").textContent = "Submitting review...";

        try {
            await fetchJSON("/api/reviews", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    movie_id: currentMovieId,
                    movie_title: currentMovieTitle,
                    rating,
                    review_text: reviewText
                })
            });

            $("reviewMessage").textContent =
                "Review submitted successfully!";
            $("reviewText").value = "";

            const request = requestNumber;
            await loadCommunityReviews(currentMovieId, request);
            await loadSentiment(currentMovieId, request);

        } catch (error) {
            $("reviewMessage").textContent = error.message;
        } finally {
            button.disabled = false;
        }
    });

    window.loadInlineMovie = loadInlineMovie;
})();