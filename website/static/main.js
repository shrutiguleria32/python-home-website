document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("checkout-form");
    const stripeBtn = document.getElementById("submitBtn");

    if (!form || !stripeBtn) return;

    function getCsrfToken() {
        const tokenInput = form.querySelector('input[name="csrfmiddlewaretoken"]');
        return tokenInput ? tokenInput.value : "";
    }

    function getFieldValue(ids, names) {
        for (const id of ids) {
            const el = document.getElementById(id);
            if (el && typeof el.value === "string") {
                return el.value.trim();
            }
        }
        for (const name of names) {
            const el = form.querySelector(`[name="${name}"]`);
            if (el && typeof el.value === "string") {
                return el.value.trim();
            }
        }
        return "";
    }

    let stripeInstance = null;

    const configUrl = form.dataset.configUrl;
    const sessionUrl = form.dataset.sessionUrl;

    if (configUrl && typeof Stripe !== "undefined") {
        fetch(configUrl)
            .then((res) => res.json())
            .then((data) => {
                if (data && data.publicKey) {
                    stripeInstance = Stripe(data.publicKey);
                }
            })
            .catch((err) => console.error("Stripe config error:", err));
    }

    stripeBtn.addEventListener("click", function () {
        const payCard = document.getElementById("pay_card");
        if (payCard) payCard.checked = true;

        const address = getFieldValue(["id_address", "address"], ["address"]);
        const city = getFieldValue(["id_city", "city"], ["city"]);
        const state = getFieldValue(["id_state", "state"], ["state"]);
        const zipcode = getFieldValue(["id_zipcode", "zipcode", "zip"], ["zipcode", "zip"]);
        const email = getFieldValue(["id_email", "email"], ["email"]);

        if (!address || !city || !state || !zipcode) {
            alert("Please fill in Delivery Address, City, State, and Zipcode.");
            return;
        }

        if (!sessionUrl) {
            alert("Checkout session URL is missing.");
            return;
        }

        stripeBtn.disabled = true;
        const originalText = stripeBtn.textContent;
        stripeBtn.textContent = "Redirecting...";

        fetch(sessionUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
            },
            body: JSON.stringify({
                address: address,
                city: city,
                state: state,
                zipcode: zipcode,
                email: email,
            }),
        })
            .then(async (res) => {
                const data = await res.json().catch(() => ({}));
                if (!res.ok) {
                    throw new Error(data.error || "Unable to start Stripe checkout.");
                }
                return data;
            })
            .then((data) => {
                if (data.url) {
                    window.location.href = data.url;
                } else if (data.sessionId && stripeInstance) {
                    return stripeInstance.redirectToCheckout({ sessionId: data.sessionId });
                } else {
                    throw new Error("No Stripe checkout URL returned.");
                }
            })
            .catch((err) => {
                alert(err.message || "Payment error occurred.");
                stripeBtn.disabled = false;
                stripeBtn.textContent = originalText;
            });
    });
});