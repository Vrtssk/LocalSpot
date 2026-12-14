// мини-карта на детальной странице объявления (без перетаскивания)
(function () {
    const mapEl = document.getElementById("detail-map");
    if (!mapEl || typeof L === "undefined") {
        return;
    }

    const lat = parseFloat((mapEl.dataset.lat || "").replace(",", "."));
    const lng = parseFloat((mapEl.dataset.lng || "").replace(",", "."));
    if (Number.isNaN(lat) || Number.isNaN(lng)) {
        return;
    }

    const map = L.map(mapEl).setView([lat, lng], 14);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const marker = L.marker([lat, lng]).addTo(map);
    if (mapEl.dataset.title) {
        const popupEl = document.createElement("div");
        popupEl.textContent = mapEl.dataset.title;
        marker.bindPopup(popupEl);
    }
})();
