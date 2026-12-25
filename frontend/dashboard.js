/* Dashboard: login check, user name, logout, analyzer and session stats. */
(function () {
    "use strict";

    const { apiRequest, getCurrentUser, createElement, formatPercent, setupAnalyzer } = window.CineSense;

    const counts = { positive: 0, negative: 0 };
    const MAX_RECENT = 5;

    async function requireLogin() {
        const response = await getCurrentUser();

        if (response.status === 401) {
            window.location.replace("login.html");
            return null;
        }
        if (!response.ok) {
            // Could not reach the server, so we cannot tell: do not show the page.
            document.body.classList.remove("auth-pending");
            document.querySelector("main.dashboard").replaceChildren(
                createElement("p", "result-message error", response.data.message));
            return null;
        }
        return response.data.user;
    }

    function updateStats() {
        const total = counts.positive + counts.negative;
        document.getElementById("totalReviews").textContent = total;
        document.getElementById("positiveReviews").textContent = counts.positive;
        document.getElementById("negativeReviews").textContent = counts.negative;
        document.getElementById("legendPositive").textContent = `🟢 Positive (${counts.positive})`;
        document.getElementById("legendNegative").textContent = `🔴 Negative (${counts.negative})`;

        const share = total ? (counts.positive / total) * 100 : 0;
        const circle = document.querySelector(".chart-circle");
        circle.classList.toggle("has-data", total > 0);
        circle.style.setProperty("--positive-share", `${share}%`);
        circle.querySelector("span").textContent = `${Math.round(share)}%`;
    }

    function addRecentReview(review, data) {
        const list = document.getElementById("recentReviews");
        const empty = list.querySelector(".empty-message");
        if (empty) empty.remove();

        const kind = data.sentiment === "Positive" ? "positive" : "negative";
        const snippet = review.length > 90 ? `${review.slice(0, 90)}...` : review;

        const item = createElement("div", "recent-item");
        const text = createElement("span", "recent-text", snippet);
        text.title = review.length > 400 ? `${review.slice(0, 400)}...` : review;
        item.append(text,
                    createElement("span", `pill ${kind}`,
                                  `${data.sentiment} · ${formatPercent(data.confidence)}`));
        list.prepend(item);

        while (list.children.length > MAX_RECENT) list.lastElementChild.remove();
    }

    function setupLogout() {
        const link = document.getElementById("logoutBtn");
        link.addEventListener("click", async (event) => {
            event.preventDefault();
            await apiRequest("/api/logout", { method: "POST" });
            window.location.replace("login.html");
        });
    }

    let analyzerReady = false;

    async function init() {
        const user = await requireLogin();
        if (!user) return;

        document.getElementById("userName").textContent = user.full_name;
        document.body.classList.remove("auth-pending");

        // Only set the page up once, even if init() runs again later.
        if (analyzerReady) return;
        analyzerReady = true;
        setupLogout();

        setupAnalyzer({
            input: document.getElementById("dashboardReview"),
            button: document.getElementById("dashboardAnalyze"),
            counter: document.getElementById("dashboardCount"),
            result: document.getElementById("dashboardResult"),
            onResult(review, data) {
                counts[data.sentiment === "Positive" ? "positive" : "negative"] += 1;
                updateStats();
                addRecentReview(review, data);
            },
        });
        updateStats();
    }

    init();

    // Pressing "Back" after logout can restore this page from the browser's
    // cache, so check the login again whenever the page is shown.
    window.addEventListener("pageshow", (event) => {
        if (event.persisted) {
            document.body.classList.add("auth-pending");
            init();
        }
    });
})();