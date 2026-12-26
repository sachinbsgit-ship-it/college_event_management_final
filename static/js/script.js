// Ask before doing something that cannot be undone.
document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
        if (!window.confirm(form.dataset.confirm)) {
            event.preventDefault();
        }
    });
});

// Check that the two password boxes match.
document.querySelectorAll("[data-match]").forEach(function (confirmBox) {
    const original = document.getElementById(confirmBox.dataset.match);
    function check() {
        confirmBox.setCustomValidity(confirmBox.value === original.value ? "" : "Passwords do not match");
    }
    confirmBox.addEventListener("input", check);
    original.addEventListener("input", check);
});

// Show Bootstrap's red error messages and stop invalid forms from being sent.
document.querySelectorAll("form.needs-validation").forEach(function (form) {
    form.addEventListener("submit", function (event) {
        if (!form.checkValidity()) {
            event.preventDefault();
        }
        form.classList.add("was-validated");
    });
});

// Show or hide the password on the login page.
document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
    button.addEventListener("click", function () {
        const input = document.getElementById(button.dataset.togglePassword);
        input.type = input.type === "password" ? "text" : "password";
        button.querySelector("i").classList.toggle("bi-eye");
        button.querySelector("i").classList.toggle("bi-eye-slash");
    });
});

// Apply a drop-down filter as soon as it is changed.
document.querySelectorAll("[data-auto-submit]").forEach(function (select) {
    select.addEventListener("change", function () {
        select.form.submit();
    });
});
