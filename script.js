
/* =================================
   DIGITAL WALLET - JAVASCRIPT
================================= */

// Wait until the page loads
document.addEventListener("DOMContentLoaded", function () {

    // 1. Password visibility
    const passwordFields = document.querySelectorAll(
        'input[type="password"]'
    );

    passwordFields.forEach(function (field) {

        const container = field.parentElement;

        if (container.classList.contains("password-container")) {
            const button = container.querySelector(".toggle-password");

            if (button) {
                button.addEventListener("click", function () {
                    if (field.type === "password") {
                        field.type = "text";
                        button.textContent = "Hide";
                    } else {
                        field.type = "password";
                        button.textContent = "Show";
                    }
                });
            }
        }
    });

    // 2. Validate money inputs
    const amountFields = document.querySelectorAll(
        'input[name="amount"]'
    );

    amountFields.forEach(function (field) {

        field.addEventListener("input", function () {

            const amount = Number(field.value);

            if (field.value !== "" &&
                (!Number.isFinite(amount) ||
                 amount <= 0 ||
                 amount > 1000000)) {

                field.setCustomValidity(
                    "Enter an amount between ₹0.01 and ₹10,00,000."
                );

            } else {
                field.setCustomValidity("");
            }
        });
    });

    // 3. Registration password validation
    const registerForm = document.querySelector(
        'form[action*="register"]'
    );

    if (registerForm) {
        registerForm.addEventListener("submit", function (event) {

            const password = registerForm.querySelector(
                'input[name="password"]'
            );

            if (password && password.value.length < 8) {
                event.preventDefault();
                alert("Password must contain at least 8 characters.");
                password.focus();
            }
        });
    }

    // 4. Transfer confirmation
    const transferForm = document.querySelector(
        'form[action*="send_money"]'
    );

    if (transferForm) {
        transferForm.addEventListener("submit", function (event) {

            const confirmed = confirm(
                "Are you sure you want to transfer this money?"
            );

            if (!confirmed) {
                event.preventDefault();
            }
        });
    }

    // 5. Add money confirmation
    const addMoneyForm = document.querySelector(
        'form[action*="add_money"]'
    );

    if (addMoneyForm) {
        addMoneyForm.addEventListener("submit", function () {
            const button = addMoneyForm.querySelector(
                'button[type="submit"]'
            );

            if (button) {
                button.textContent = "Processing...";
                button.disabled = true;
            }
        });
    }

    // 6. Automatic flash message removal
    const messages = document.querySelectorAll(".message");

    messages.forEach(function (message) {
        setTimeout(function () {
            message.style.transition = "opacity 0.5s";
            message.style.opacity = "0";

            setTimeout(function () {
                message.remove();
            }, 500);

        }, 5000);
    });

    // 7. Current year in footer
    const yearElement = document.getElementById("current-year");

    if (yearElement) {
        yearElement.textContent = new Date().getFullYear();
    }

});


// 8. Format Indian currency
function formatCurrency(amount) {

    return new Intl.NumberFormat("en-IN", {
        style: "currency",
        currency: "INR"
    }).format(amount);

}
