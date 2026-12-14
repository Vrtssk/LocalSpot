// карта выбора точки в форме создания/редактирования объявления
(function () {
    const mapEl = document.getElementById("picker-map");
    const latInput = document.getElementById("id_latitude");
    const lngInput = document.getElementById("id_longitude");

    if (!mapEl || !latInput || !lngInput || typeof L === "undefined") {
        return;
    }

    function parseCoord(rawValue, fallback) {
        const parsed = parseFloat((rawValue || "").replace(",", "."));
        return Number.isNaN(parsed) ? fallback : parsed;
    }

    const initLat = parseCoord(latInput.value, 55.751244);
    const initLng = parseCoord(lngInput.value, 37.618423);

    const map = L.map(mapEl).setView([initLat, initLng], 12);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const marker = L.marker([initLat, initLng], { draggable: true }).addTo(map);

    function syncInputs(latlng) {
        latInput.value = latlng.lat.toFixed(6);
        lngInput.value = latlng.lng.toFixed(6);
    }

    marker.on("dragend", function () {
        syncInputs(marker.getLatLng());
    });

    map.on("click", function (event) {
        marker.setLatLng(event.latlng);
        syncInputs(event.latlng);
    });

    function syncMarkerFromInputs() {
        const lat = parseFloat((latInput.value || "").replace(",", "."));
        const lng = parseFloat((lngInput.value || "").replace(",", "."));
        if (!Number.isNaN(lat) && !Number.isNaN(lng) && lat >= -90 && lat <= 90 && lng >= -180 && lng <= 180) {
            marker.setLatLng([lat, lng]);
            map.panTo([lat, lng]);
        }
    }

    latInput.addEventListener("change", syncMarkerFromInputs);
    lngInput.addEventListener("change", syncMarkerFromInputs);
})();
