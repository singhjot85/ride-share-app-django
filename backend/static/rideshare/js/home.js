/**
 * home.js: Page controller for /home/.
 *
 * Hooks:
 * - [data-home-hero-img]: Hides hero <img> elements that fail to load
 *   (for example before default hero assets are uploaded) so the themed
 *   gradient frame renders cleanly without a broken image icon.
 * - [data-road-timeline]: Container for the desktop dispatch timeline.
 * - [data-road-svg]: Single SVG element containing the road geometry.
 * - [data-road-path]: Canonical <path> sampled via getPointAtLength().
 * - [data-road-stop]: Timeline stop anchored at transform: translate(x, y).
 * - [data-stop-percent]: Percentage (0..100) along the road path length.
 */
(function (window, document) {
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

    function positionRoadStops(container, svg, path, stops) {
        var rect = container.getBoundingClientRect();
        if (rect.width === 0 || rect.height === 0) {
            return;
        }
        var ctm = svg.getScreenCTM();
        if (!ctm || typeof path.getTotalLength !== "function") {
            return;
        }
        var totalLength = path.getTotalLength();
        var point = svg.createSVGPoint();

        stops.forEach(function (stopEl) {
            var rawPercent = parseFloat(stopEl.getAttribute("data-stop-percent"));
            if (isNaN(rawPercent)) {
                return;
            }
            var clamped = Math.max(0, Math.min(100, rawPercent)) / 100;
            var sampled = path.getPointAtLength(totalLength * clamped);
            point.x = sampled.x;
            point.y = sampled.y;
            var projected = point.matrixTransform(ctm);
            var x = projected.x - rect.left;
            var y = projected.y - rect.top;
            stopEl.style.transform = "translate(" + x.toFixed(2) + "px, " + y.toFixed(2) + "px)";
        });
    }

    function initRoadTimeline() {
        var container = document.querySelector("[data-road-timeline]");
        if (!container) {
            return;
        }
        var svg = container.querySelector("[data-road-svg]");
        var path = container.querySelector("[data-road-path]");
        var stops = container.querySelectorAll("[data-road-stop]");
        if (!svg || !path || stops.length === 0) {
            return;
        }

        var rafId = 0;
        function scheduleUpdate() {
            if (rafId) {
                window.cancelAnimationFrame(rafId);
            }
            rafId = window.requestAnimationFrame(function () {
                rafId = 0;
                positionRoadStops(container, svg, path, stops);
            });
        }

        scheduleUpdate();
        window.addEventListener("load", scheduleUpdate);

        if (typeof window.ResizeObserver === "function") {
            var observer = new window.ResizeObserver(scheduleUpdate);
            observer.observe(container);
        } else {
            window.addEventListener("resize", scheduleUpdate);
        }
    }

    function init() {
        initHeroImages();
        initRoadTimeline();
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})(window, document);
