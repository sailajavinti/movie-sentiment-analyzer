
const pageMessage = document.getElementById("pageMessage");

function createElement(tag, text, className = "") {
    const element = document.createElement(tag);
    element.textContent = text || "";

    if (className) {
        element.className = className;
    }

    return element;
}

async function loadMovieDetails() {
    const params = new URLSearchParams(window.location.search);
    const movieId = params.get("id");

    if (!movieId) {
        pageMessage.textContent = "Movie ID is missing.";
        return;
    }

    try {
        const response = await fetch(
            `/api/movies/${encodeURIComponent(movieId)}`
        );

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(result.message || "Unable to load movie details.");
        }

        const data = result.data;
        const film = data.film;

        if (!film) {
            throw new Error("Movie information is unavailable.");
        }

        displayMovie(film);

        pageMessage.hidden = true;

    } catch (error) {
        pageMessage.textContent = error.message;
    }
}


function displayMovie(film) {

    // Basic movie information
    document.getElementById("movieHeader").hidden = false;

    const poster = document.getElementById("moviePoster");

    if (film.poster) {
        poster.src = film.poster;
    } else {
        poster.hidden = true;
    }

    poster.alt = `${film.title} poster`;

    document.getElementById("movieTitle").textContent = film.title;

    document.getElementById("movieMeta").textContent = [
        film.year,
        film.languages?.join(", "),
        film.genres?.join(", "),
        film.runtime ? `${film.runtime} minutes` : null
    ].filter(Boolean).join(" | ");

    document.getElementById("movieSynopsis").textContent =
        film.synopsis || "Synopsis unavailable.";

    document.getElementById("movieDirector").textContent =
        `Director: ${film.directors?.join(", ") || "Unknown"}`;


    // Cast and crew
    const credits = film.credits || [];

    const castSection = document.getElementById("castSection");
    const castList = document.getElementById("castList");

    if (credits.length) {
        castSection.hidden = false;

        credits.forEach(person => {
            const item = createElement(
                "p",
                `${person.name} — ${person.creditedRole || person.role || "Crew"}`
            );

            castList.appendChild(item);
        });
    }


    // External critic ratings
    const publicReviews = film.context?.publicReviews;
    const ratings = publicReviews?.ratings || [];

    const ratingsSection = document.getElementById("ratingsSection");
    const ratingsList = document.getElementById("ratingsList");
    const consensus = document.getElementById("consensus");

    if (ratings.length || publicReviews?.consensus?.score) {
        ratingsSection.hidden = false;

        if (publicReviews.consensus?.score) {
            consensus.appendChild(
                createElement(
                    "h3",
                    `Critic consensus score: ${publicReviews.consensus.score}/10`
                )
            );
        }

        ratings.forEach(rating => {
            const card = createElement("div", "", "rating-card");

            card.appendChild(
                createElement(
                    "h3",
                    `${rating.provider}: ${rating.display}`
                )
            );

            card.appendChild(
                createElement(
                    "p",
                    rating.kind === "critic"
                        ? "External critic rating"
                        : "External audience rating"
                )
            );

            if (rating.reviewUrl) {
                const link = document.createElement("a");
                link.href = rating.reviewUrl;
                link.target = "_blank";
                link.rel = "noopener noreferrer";
                link.textContent = "Read original review";
                card.appendChild(link);
            }

            if (!rating.included) {
                card.appendChild(
                    createElement(
                        "p",
                        "Not included in the consensus average."
                    )
                );
            }

            ratingsList.appendChild(card);
        });
    }


    // Editorial review
    const editorial = film.context?.editorial;

    if (editorial) {
        const section = document.getElementById("editorialSection");
        const content = document.getElementById("editorialContent");

        section.hidden = false;

        content.appendChild(createElement("h3", editorial.headline));
        content.appendChild(createElement("p", editorial.verdict));

        if (editorial.score) {
            content.appendChild(
                createElement("p", `Research-based score: ${editorial.score}/10`)
            );
        }

        (editorial.paragraphs || []).forEach(paragraph => {
            content.appendChild(createElement("p", paragraph));
        });

        content.appendChild(
            createElement("p", `Strength: ${editorial.strength || "Not available"}`)
        );

        content.appendChild(
            createElement("p", `Reservation: ${editorial.reservation || "Not available"}`)
        );
    }


    // Trailer and streaming links
    const mediaLinks = film.mediaLinks || [];

    if (mediaLinks.length) {
        const section = document.getElementById("mediaSection");
        const container = document.getElementById("mediaLinks");

        section.hidden = false;

        mediaLinks.forEach(media => {
            const link = document.createElement("a");

            link.href = media.url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.textContent = `${media.label} (${media.provider})`;
            link.className = "media-link";

            container.appendChild(link);
            container.appendChild(document.createElement("br"));
        });
    }
}


loadMovieDetails();

// ===================================
// COMMUNITY REVIEWS
// ===================================

const movieParams = new URLSearchParams(window.location.search);
const currentMovieId = movieParams.get("id");

const reviewButton = document.getElementById("submitReviewButton");
const reviewMessage = document.getElementById("reviewMessage");


async function loadCommunityReviews() {
    if (!currentMovieId) return;

    try {
        const response = await fetch(
            `/api/movies/${encodeURIComponent(currentMovieId)}/reviews`
        );

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error("Unable to load community reviews.");
        }

        const data = result.data;

        document.getElementById("averageRating").textContent =
            data.average_rating;

        document.getElementById("totalReviews").textContent =
            data.total_reviews;

        const container = document.getElementById("reviewsContainer");
        container.innerHTML = "";

        if (data.reviews.length === 0) {
            container.textContent = "No community reviews yet.";
            return;
        }

        data.reviews.forEach(review => {
            const card = document.createElement("div");
            card.className = "rating-card";

            const name = document.createElement("h3");
            name.textContent = review.full_name;

            const rating = document.createElement("p");
            rating.textContent = `Rating: ${"★".repeat(review.rating)}${"☆".repeat(5 - review.rating)}`;

            const text = document.createElement("p");
            text.textContent = review.review_text;

            const date = document.createElement("small");
            date.textContent = review.created_at;

            card.append(name, rating, text, date);
            container.appendChild(card);
        });

    } catch (error) {
        document.getElementById("reviewsContainer").textContent =
            error.message;
    }
}


// Check whether the user is logged in
async function checkReviewLogin() {
    try {
        const response = await fetch("/api/me");

        if (!response.ok) {
            reviewMessage.textContent =
                "Please log in to submit a review.";

            const loginLink = document.createElement("a");
            loginLink.href = "/login.html";
            loginLink.textContent = " Log in here.";

            reviewMessage.appendChild(loginLink);
        }
    } catch (error) {
        reviewMessage.textContent = "Unable to check login status.";
    }
}


// Submit a community review
reviewButton.addEventListener("click", async () => {

    const rating = Number(
        document.getElementById("reviewRating").value
    );

    const reviewText =
        document.getElementById("reviewText").value.trim();

    if (!reviewText) {
        reviewMessage.textContent = "Please write your review.";
        return;
    }

    reviewButton.disabled = true;
    reviewMessage.textContent = "Submitting review...";

    try {
        const response = await fetch("/api/reviews", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            credentials: "same-origin",
            body: JSON.stringify({
                movie_id: currentMovieId,
                movie_title:
                    document.getElementById("movieTitle").textContent,
                rating: rating,
                review_text: reviewText
            })
        });

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(result.message || "Unable to submit review.");
        }

        reviewMessage.textContent = "Review submitted successfully!";

        document.getElementById("reviewText").value = "";

        await loadCommunityReviews();

    } catch (error) {
        reviewMessage.textContent = error.message;
    } finally {
        reviewButton.disabled = false;
    }
});


// Load reviews when the page opens
loadCommunityReviews();
checkReviewLogin();

// ===================================
// COMMUNITY SENTIMENT ANALYSIS
// ===================================

async function loadSentimentAnalysis() {
    const message = document.getElementById("sentimentMessage");

    try {
        message.textContent = "Analyzing community reviews...";

        const response = await fetch(
            `/api/movies/${encodeURIComponent(currentMovieId)}/sentiment`
        );

        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(
                result.message || "Unable to load sentiment analysis."
            );
        }

        const data = result.data;

        document.getElementById("analyzedCount").textContent =
            data.total_analyzed;

        document.getElementById("positiveCount").textContent =
            data.positive_count;

        document.getElementById("negativeCount").textContent =
            data.negative_count;

        document.getElementById("positivePercentage").textContent =
            data.positive_percentage;

        document.getElementById("negativePercentage").textContent =
            data.negative_percentage;

        document.getElementById("positiveBar").style.width =
            `${data.positive_percentage}%`;

        document.getElementById("negativeBar").style.width =
            `${data.negative_percentage}%`;

        message.textContent = data.total_analyzed === 0
            ? "No reviews available for sentiment analysis yet."
            : "Analysis completed using CineSense ML.";

        if (data.skipped_reviews > 0) {
            message.textContent +=
                ` ${data.skipped_reviews} review(s) could not be analyzed.`;
        }

    } catch (error) {
        message.textContent = error.message;
    }
}

// Load sentiment analytics
loadSentimentAnalysis();
