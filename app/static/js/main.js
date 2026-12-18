// Small progressive enhancements. The site still works without JavaScript.
(function () {
  "use strict";

  // 1. Mobile menu toggle
  var toggle = document.querySelector(".nav-toggle");
  var nav = document.getElementById("site-nav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  // 2. Disable submit buttons after submit to prevent double clicks
  document.addEventListener("submit", function (event) {
    var form = event.target;
    var buttons = form.querySelectorAll('button[type="submit"]');
    buttons.forEach(function (button) {
      // Disable after the browser has collected the form data
      setTimeout(function () {
        button.disabled = true;
        button.dataset.originalText = button.textContent;
        button.textContent = "Please wait…";
      }, 0);
    });
  });
  // Restore buttons if the user comes back with the browser's Back button
  window.addEventListener("pageshow", function () {
    document.querySelectorAll('button[type="submit"][data-original-text]').forEach(function (b) {
      b.disabled = false;
      b.textContent = b.dataset.originalText;
    });
  });

  // 3. If an image fails to load, swap in the local placeholder (no broken icons)
  document.addEventListener("error", function (event) {
    var img = event.target;
    if (img.tagName === "IMG" && img.classList.contains("product-img") && !img.dataset.fallback) {
      img.dataset.fallback = "1";
      img.src = "/static/images/placeholder.svg";
    }
  }, true);
})();
