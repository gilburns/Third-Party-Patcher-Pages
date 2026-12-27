(function () {
  var toggle = document.querySelector(".nav-toggle");
  var links = document.querySelector(".nav-links");

  if (toggle && links) {
    toggle.addEventListener("click", function () {
      var isOpen = links.classList.toggle("mobile-open");
      toggle.setAttribute("aria-expanded", isOpen ? "true" : "false");
    });

    links.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", function () {
        links.classList.remove("mobile-open");
        toggle.setAttribute("aria-expanded", "false");
      });
    });
  }

  document.getElementById("year").textContent = new Date().getFullYear();

  var lightbox = document.getElementById("lightbox");
  var lightboxImg = document.getElementById("lightbox-img");
  var lightboxClose = document.querySelector(".lightbox-close");
  var lastFocused = null;

  function openLightbox(img) {
    lastFocused = document.activeElement;
    lightboxImg.src = img.currentSrc || img.src;
    lightboxImg.alt = img.alt || "";
    lightbox.hidden = false;
    lightboxClose.focus();
    document.body.style.overflow = "hidden";
  }

  function closeLightbox() {
    lightbox.hidden = true;
    lightboxImg.src = "";
    document.body.style.overflow = "";
    if (lastFocused) { lastFocused.focus(); }
  }

  if (lightbox && lightboxImg && lightboxClose) {
    document.querySelectorAll("img.zoomable").forEach(function (img) {
      img.addEventListener("click", function () {
        openLightbox(img);
      });
    });

    lightboxClose.addEventListener("click", closeLightbox);
    lightbox.addEventListener("click", function (event) {
      if (event.target === lightbox || event.target === lightboxImg) {
        closeLightbox();
      }
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !lightbox.hidden) {
        closeLightbox();
      }
    });
  }
})();

/* Documentation pages: copy buttons on code blocks and the "On this page" highlight. */
(function () {
  document.querySelectorAll(".docs-article pre").forEach(function (pre) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "copy-button";
    button.textContent = "Copy";
    button.addEventListener("click", function () {
      var code = pre.querySelector("code");
      var text = (code || pre).innerText;
      navigator.clipboard.writeText(text).then(function () {
        button.textContent = "Copied";
        setTimeout(function () { button.textContent = "Copy"; }, 1500);
      });
    });
    pre.appendChild(button);
  });

  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".docs-toc a"));
  if (!tocLinks.length || !("IntersectionObserver" in window)) { return; }

  var byId = {};
  tocLinks.forEach(function (link) { byId[decodeURIComponent(link.hash.slice(1))] = link; });
  var headings = Object.keys(byId).map(function (id) { return document.getElementById(id); }).filter(Boolean);

  function setActive(id) {
    tocLinks.forEach(function (link) { link.classList.toggle("active", byId[id] === link); });
  }

  var observer = new IntersectionObserver(function () {
    var current = headings[0];
    headings.forEach(function (h) {
      if (h.getBoundingClientRect().top < 120) { current = h; }
    });
    if (current) { setActive(current.id); }
  }, { rootMargin: "0px 0px -70% 0px", threshold: [0, 1] });

  headings.forEach(function (h) { observer.observe(h); });
})();
