/* Login and registration pages. */
(function () {
    "use strict";

    const { apiRequest, getCurrentUser } = window.CineSense;
    const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

    function setMessage(element, type, text) {
        element.className = `form-message ${type}`;
        element.textContent = text;
    }

    function setBusy(button, busy, busyText) {
        if (busy) {
            button.dataset.label = button.textContent;
            button.disabled = true;
            button.replaceChildren(window.CineSense.createElement("span", "spinner"), busyText);
        } else {
            button.disabled = false;
            button.textContent = button.dataset.label;
        }
    }

    function setupLogin(form) {
        const message = document.getElementById("loginMessage");
        const button = form.querySelector("button[type=submit]");

        form.addEventListener("submit", async (event) => {
            event.preventDefault();

            const email = document.getElementById("loginEmail").value.trim();
            const password = document.getElementById("loginPassword").value;

            if (!email || !password) {
                setMessage(message, "error", "Please enter your email and password.");
                return;
            }
            if (!EMAIL_PATTERN.test(email)) {
                setMessage(message, "error", "Please enter a valid email address.");
                return;
            }

            setMessage(message, "info", "");
            setBusy(button, true, "Logging in...");
            const response = await apiRequest("/api/login", {
                method: "POST",
                body: { email, password },
            });
            setBusy(button, false);

            if (response.ok && response.data.success) {
                form.reset(); // the password is never kept anywhere
                setMessage(message, "success", "Login successful! Redirecting...");
                window.location.replace("index.html#movies");
            } else {
                setMessage(message, "error", response.data.message || "Login failed. Please try again.");
            }
        });
    }

    function setupRegister(form) {
        const message = document.getElementById("registerMessage");
        const button = form.querySelector("button[type=submit]");

        form.addEventListener("submit", async (event) => {
            event.preventDefault();

            const fullName = document.getElementById("registerName").value.trim();
            const email = document.getElementById("registerEmail").value.trim();
            const password = document.getElementById("registerPassword").value;
            const confirmPassword = document.getElementById("confirmPassword").value;

            if (!fullName || !email || !password || !confirmPassword) {
                setMessage(message, "error", "All fields are required.");
                return;
            }
            if (fullName.length > 100) {
                setMessage(message, "error", "Name must be at most 100 characters.");
                return;
            }
            if (!EMAIL_PATTERN.test(email)) {
                setMessage(message, "error", "Please enter a valid email address.");
                return;
            }
            if (password.length < 8) {
                setMessage(message, "error", "Password must contain at least 8 characters.");
                return;
            }
            if (password.length > 128) {
                setMessage(message, "error", "Password must be at most 128 characters.");
                return;
            }
            if (password !== confirmPassword) {
                setMessage(message, "error", "Passwords do not match!");
                return;
            }

            setMessage(message, "info", "Creating your account...");
            setBusy(button, true, "Creating account...");
            const response = await apiRequest("/api/register", {
                method: "POST",
                body: { full_name: fullName, email, password },
            });
            setBusy(button, false);

            if (response.ok && response.data.success) {
                form.reset();
                setMessage(message, "success", "Registration successful! Redirecting to login...");
                setTimeout(() => window.location.replace("login.html"), 2000);
            } else {
                setMessage(message, "error", response.data.message || "Registration failed. Please try again.");
            }
        });
    }

    const loginForm = document.getElementById("loginForm");
    const registerForm = document.getElementById("registerForm");
    if (loginForm) setupLogin(loginForm);
    if (registerForm) setupRegister(registerForm);

    // Signed-in visitors do not need these pages.
    getCurrentUser().then((response) => {
        if (response.ok) window.location.replace("index.html#movies");
    });
})();