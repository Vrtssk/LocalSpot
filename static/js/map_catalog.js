// карта каталога: загрузка маркеров по bbox и текущим фильтрам
(function () {
    const mapEl = document.getElementById("catalog-map");
    if (!mapEl || typeof L === "undefined") {
        return;
    }

    const markersUrl = mapEl.dataset.markersUrl;
    if (!markersUrl) {
        return;
    }

    const map = L.map(mapEl).setView([55.751244, 37.618423], 10);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "&copy; OpenStreetMap contributors",
    }).addTo(map);

    const markersLayer = L.layerGroup().addTo(map);

    function buildPopup(markerData) {
        const wrapper = document.createElement("div");

        const link = document.createElement("a");
        link.href = markerData.url;
        link.className = "fw-semibold text-decoration-none";
        link.textContent = markerData.title;
        wrapper.appendChild(link);

        if (markerData.price !== null && markerData.price !== undefined && markerData.price !== "") {
            const priceEl = document.createElement("div");
            priceEl.className = "small fw-bold mt-1";
            priceEl.textContent = markerData.price + " ₽";
            wrapper.appendChild(priceEl);
        }

        if (markerData.category) {
            const catEl = document.createElement("div");
            catEl.className = "small text-muted";
            catEl.textContent = markerData.category;
            wrapper.appendChild(catEl);
        }

        return wrapper;
    }

    function loadMarkers() {
        const bounds = map.getBounds();
        const bbox = [
            bounds.getWest(),
            bounds.getSouth(),
            bounds.getEast(),
            bounds.getNorth(),
        ]
            .map(function (coord) {
                return coord.toFixed(6);
            })
            .join(",");

        const params = new URLSearchParams(window.location.search);
        params.set("bbox", bbox);

        fetch(markersUrl + "?" + params.toString())
            .then(function (response) {
                if (!response.ok) {
                    return { markers: [] };
                }
                return response.json();
            })
            .then(function (data) {
                markersLayer.clearLayers();
                const items = data.markers || [];
                items.forEach(function (item) {
                    if (typeof item.lat !== "number" || typeof item.lng !== "number") {
                        return;
                    }
                    L.marker([item.lat, item.lng])
                        .bindPopup(buildPopup(item))
                        .addTo(markersLayer);
                });
            })
            .catch(function () {
                // оставляем страницу рабочей даже при сбое сети
            });
    }

    loadMarkers();
    map.on("moveend", loadMarkers);
})();
