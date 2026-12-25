/* Shared helpers used by every CineSense page. */
(function () {
    "use strict";

    const MAX_REVIEW_CHARS = 20000; // same limit as the backend

    // Pages served by Flask talk to the same origin. When the files are opened
    // from another local server (for example Live Server), call Flask on the
    // same host so the login cookie still works.
    const host = window.location.hostname;
    const isLocalHost = host === "" || host === "localhost" || host === "127.0.0.1";
    const API_BASE = (!isLocalHost || window.location.port === "5000")
        ? ""
        : `http://${host || "127.0.0.1"}:5000`;

    /**
     * Call the backend. Never throws: always returns
     * { ok, status, data } where data.message explains any problem.
     */
    async function apiRequest(path, options = {}) {
        const { method = "GET", body, timeout = 20000 } = options;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), timeout);

        try {
            const response = await fetch(API_BASE + path, {
                method,
                headers: body ? { "Content-Type": "application/json" } : {},
                body: body ? JSON.stringify(body) : undefined,
                credentials: "include",
                signal: controller.signal,
            });

            let data = null;
            try {
                data = await response.json();
            } catch (error) {
                data = null;
            }
            if (!data || typeof data !== "object") {
                data = { success: false, message: "The server sent an unexpected response." };
            }
            return { ok: response.ok, status: response.status, data };
        } catch (error) {
            const message = error.name === "AbortError"
                ? "The server took too long to respond. Please try again."
                : "Cannot reach the server. Please check that the CineSense backend is running.";
            return { ok: false, status: 0, data: { success: false, message } };
        } finally {
            clearTimeout(timer);
        }
    }

    function getCurrentUser() {
        return apiRequest("/api/me");
    }

    function formatPercent(probability) {
        // Never show a flat 0% or 100%: the model is not that certain.
        if (probability <= 0.001) return "<0.1%";
        if (probability >= 0.999) return ">99.9%";
        return `${(probability * 100).toFixed(1)}%`;
    }

    // All text is added with textContent, so review text can never run as HTML.
    function createElement(tag, className, text) {
        const element = document.createElement(tag);
        if (className) element.className = className;
        if (text !== undefined) element.textContent = text;
        return element;
    }

    function showMessage(container, type, text) {
        container.replaceChildren(createElement("p", `result-message ${type}`, text));
    }

    function showLoading(container) {
        const box = createElement("p", "result-message loading");
        box.append(createElement("span", "spinner"), " Analyzing your review...");
        container.replaceChildren(box);
    }

    function probabilityRow(label, kind, probability) {
        const row = createElement("div", "prob-row");
        const fill = createElement("div", `prob-fill ${kind}`);
        const track = createElement("div", "prob-track");
        track.append(fill);
        row.append(createElement("span", "", label), track,
                   createElement("span", "prob-value", formatPercent(probability)));
        // Start empty, then grow, so the bar animates.
        requestAnimationFrame(() => requestAnimationFrame(() => {
            fill.style.width = `${(probability * 100).toFixed(1)}%`;
        }));
        return row;
    }

    function renderSentiment(container, data) {
        const isPositive = data.sentiment === "Positive";
        const kind = isPositive ? "positive" : "negative";
        const probabilities = data.probabilities || {};

        const card = createElement("div", `sentiment-card ${kind}`);

        const head = createElement("div", "sentiment-head");
        const titles = createElement("div", "sentiment-titles");
        titles.append(createElement("p", "sentiment-label", data.sentiment),
                      createElement("p", "sentiment-sub", "Predicted sentiment"));
        const confidence = createElement("div", "confidence");
        confidence.append(createElement("p", "confidence-value", formatPercent(data.confidence)),
                          createElement("p", "sentiment-sub", "Confidence"));
        head.append(createElement("span", "sentiment-icon", isPositive ? "😊" : "😞"),
                    titles, confidence);

        const bars = createElement("div", "prob-list");
        bars.append(probabilityRow("Positive", "positive", probabilities.positive || 0),
                    probabilityRow("Negative", "negative", probabilities.negative || 0));

        card.append(head, bars);
        if (data.confidence < 0.6) {
            card.append(createElement("p", "sentiment-note",
                "The model is not very sure about this review. It may be mixed or hard to judge."));
        }
        container.replaceChildren(card);
    }

    /**
     * Connect a review textarea and button to /api/predict.
     * onResult(review, data) is called after each successful prediction.
     */
    function setupAnalyzer({ input, button, counter, result, onResult }) {
        const buttonLabel = button.textContent;
        let busy = false;

        input.maxLength = MAX_REVIEW_CHARS;
        result.setAttribute("aria-live", "polite");

        function updateCounter() {
            counter.textContent =
                `${input.value.length.toLocaleString()} / ${MAX_REVIEW_CHARS.toLocaleString()} characters`;
        }

        async function analyze() {
            if (busy) return;

            const review = input.value.trim();
            if (!review) {
                showMessage(result, "error", "Please enter a movie review first.");
                input.focus();
                return;
            }

            busy = true;
            button.disabled = true;
            button.replaceChildren(createElement("span", "spinner"), "Analyzing...");
            showLoading(result);

            const response = await apiRequest("/api/predict", { method: "POST", body: { review } });

            busy = false;
            button.disabled = false;
            button.textContent = buttonLabel;

            if (response.ok && response.data.success) {
                renderSentiment(result, response.data);
                if (onResult) onResult(review, response.data);
            } else {
                showMessage(result, "error",
                    response.data.message || "Something went wrong. Please try again.");
            }
        }

        input.addEventListener("input", updateCounter);
        input.addEventListener("keydown", (event) => {
            if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                event.preventDefault();
                analyze();
            }
        });
        button.addEventListener("click", analyze);
        updateCounter();

        return { analyze };
    }

    window.CineSense = {
        apiRequest, getCurrentUser, createElement, formatPercent,
        setupAnalyzer, MAX_REVIEW_CHARS,
    };
})();