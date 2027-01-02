/**
 * home.js: Page controller for /home/.
 *
 * Hooks:
 * - [data-home-hero-img]: Hides hero <img> elements that fail to load
 *   (for example before default hero assets are uploaded) so the themed
 *   gradient frame renders cleanly without a broken image icon.
 */
(function (document) {
    "use strict";

    function hideBrokenImage(imgEl) {
        imgEl.hidden = true;
    }

    function initHeroImages() {
        var images = document.querySelectorAll("[data-home-hero-img]");
        images.forEach(function (imgEl) {
            imgEl.addEventListener("error", function () {
                hideBrokenImage(imgEl);
            });
            if (imgEl.complete && imgEl.naturalWidth === 0) {
                hideBrokenImage(imgEl);
            }
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initHeroImages);
    } else {
        initHeroImages();
    }
})(document);
