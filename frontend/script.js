/* Landing page: public analyzer and the login/dashboard link. */
(function () {
    "use strict";

    const reviewInput = document.getElementById("reviewInput");
    if (!reviewInput) return;

    const analyzer = window.CineSense.setupAnalyzer({
        input: reviewInput,
        button: document.querySelector(".review-footer button"),
        counter: document.getElementById("charCount"),
        result: document.getElementById("result"),
    });

    // Kept as a global function for the existing onclick in index.html.
    window.analyzeReview = analyzer.analyze;

    // Show "Dashboard" instead of "Login" for people who are signed in.
    const authLink = document.getElementById("navAuthLink");
    window.CineSense.getCurrentUser().then((response) => {
        if (response.ok && authLink) {
            authLink.textContent = "Dashboard";
            authLink.href = "dashboard.html";
        }
    });
})();