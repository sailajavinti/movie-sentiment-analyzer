
const reviewInput = document.getElementById("reviewInput");
const charCount = document.getElementById("charCount");

reviewInput.addEventListener("input", function () {
    charCount.textContent = `${reviewInput.value.length} characters`;
});

function analyzeReview() {
    const review = reviewInput.value.trim();

    if (!review) {
        document.getElementById("result").textContent =
            "Please enter a movie review first.";
        return;
    }

    document.getElementById("result").textContent =
        "Review received! ML sentiment prediction will be connected soon.";
}
