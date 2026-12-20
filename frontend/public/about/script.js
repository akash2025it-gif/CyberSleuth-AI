(function () {
  const navToggle = document.getElementById("nav-toggle");
  const navMenu = document.getElementById("nav-menu");

  if (navToggle && navMenu) {
    navToggle.addEventListener("click", () => {
      const isOpen = navMenu.getAttribute("data-open") === "true";
      navMenu.setAttribute("data-open", String(!isOpen));
      navToggle.setAttribute("aria-expanded", String(!isOpen));
    });

    navMenu.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => {
        navMenu.setAttribute("data-open", "false");
        navToggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  const lightbox = document.getElementById("lightbox");
  const lightboxImg = document.getElementById("lightbox-img");
  const lightboxTitle = document.getElementById("lightbox-title");
  const lightboxClose = document.getElementById("lightbox-close");
  let lastTrigger = null;

  function closeLightbox() {
    if (!lightbox) return;
    lightbox.setAttribute("data-open", "false");
    lightbox.setAttribute("aria-hidden", "true");
    if (lastTrigger && typeof lastTrigger.focus === "function") {
      lastTrigger.focus();
    }
  }

  document.querySelectorAll(".shot-trigger").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!lightbox || !lightboxImg || !lightboxTitle) return;
      lastTrigger = btn;
      lightboxImg.src = btn.getAttribute("data-src") || "";
      lightboxImg.alt = btn.getAttribute("data-alt") || "";
      lightboxTitle.textContent = btn.getAttribute("data-title") || "";
      lightbox.setAttribute("data-open", "true");
      lightbox.setAttribute("aria-hidden", "false");
      if (lightboxClose) lightboxClose.focus();
    });
  });

  if (lightboxClose) {
    lightboxClose.addEventListener("click", closeLightbox);
  }

  if (lightbox) {
    lightbox.addEventListener("click", (event) => {
      if (event.target === lightbox) {
        closeLightbox();
      }
    });
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && lightbox && lightbox.getAttribute("data-open") === "true") {
      closeLightbox();
    }
  });
})();
