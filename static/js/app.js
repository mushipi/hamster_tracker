// Global State
let selectedPoints = [];
let maskPoints = [];
let zones = [];
let currentZonePoints = [];
let isTaggingMode = false;
let isDragging = false;
let selectedCells = new Set();
let lastHeatmapData = null;
let activityChart = null;
let zoneChart = null;

// --- Helper Functions ---

function getCoordinates(e, imgElement, containerElement) {
    const rect = imgElement.getBoundingClientRect();
    const containerRect = containerElement.getBoundingClientRect();

    // 1. Calculate visual image bounds (handling object-contain)
    const naturalRatio = imgElement.naturalWidth / imgElement.naturalHeight;
    const elementRatio = rect.width / rect.height;

    let visualWidth, visualHeight, offsetX, offsetY;

    if (elementRatio > naturalRatio) {
        // Pillarboxed (bars on sides)
        visualHeight = rect.height;
        visualWidth = visualHeight * naturalRatio;
        offsetX = (rect.width - visualWidth) / 2;
        offsetY = 0;
    } else {
        // Letterboxed (bars on top/bottom)
        visualWidth = rect.width;
        visualHeight = visualWidth / naturalRatio;
        offsetX = 0;
        offsetY = (rect.height - visualHeight) / 2;
    }

    // 2. Click coordinates relative to the IMAGE ELEMENT (including bars)
    const clientX = e.clientX;
    const clientY = e.clientY;

    // 3. Check if click is within the visual image area
    const clickX_rel_rect = clientX - rect.left;
    const clickY_rel_rect = clientY - rect.top;

    if (clickX_rel_rect < offsetX || clickX_rel_rect > offsetX + visualWidth ||
        clickY_rel_rect < offsetY || clickY_rel_rect > offsetY + visualHeight) {
        return null; // Clicked on black bar
    }

    // 4. Coordinates relative to the VISUAL IMAGE
    const imgX = clickX_rel_rect - offsetX;
    const imgY = clickY_rel_rect - offsetY;

    // 5. Scale to Natural Resolution (for Backend)
    const scale = imgElement.naturalWidth / visualWidth;
    const naturalX = imgX * scale;
    const naturalY = imgY * scale;

    // 6. Coordinates relative to the CONTAINER (for Marker Placement)
    const markerX = clientX - containerRect.left;
    const markerY = clientY - containerRect.top;

    return { naturalX, naturalY, markerX, markerY };
}

// --- UI Functions ---

function showTab(tabId) {
    // Hide all tab contents
    document.querySelectorAll('.tab-content').forEach(el => el.classList.add('hidden'));
    // Show selected tab content
    const selectedTab = document.getElementById(`tab-${tabId}`);
    if (selectedTab) {
        selectedTab.classList.remove('hidden');
    }

    // Update tab buttons state
    document.querySelectorAll('.tab-btn').forEach(btn => {
        // Simple check if the onclick attribute contains the tabId
        if (btn.getAttribute('onclick').includes(`'${tabId}'`)) {
            btn.classList.add('bg-blue-600', 'text-white');
            btn.classList.remove('text-gray-400', 'hover:text-white');
        } else {
            btn.classList.remove('bg-blue-600', 'text-white');
            btn.classList.add('text-gray-400', 'hover:text-white');
        }
    });

    // Special handling
    if (tabId === 'heatmap') {
        setTimeout(refreshHeatmap, 100);
        fetchTagStats();
    }
}

// --- Calibration Logic ---

function addMarker(x, y) {
    const markersContainer = document.getElementById('markers-container');
    const marker = document.createElement('div');
    marker.className = 'point-marker';
    marker.style.left = `${x}px`;
    marker.style.top = `${y}px`;
    marker.innerText = selectedPoints.length;
    marker.style.display = 'flex';
    marker.style.justifyContent = 'center';
    marker.style.alignItems = 'center';
    marker.style.fontSize = '8px';
    markersContainer.appendChild(marker);
}

function clearPoints() {
    selectedPoints = [];
    document.getElementById('markers-container').innerHTML = '';
    updateStatus();
}

function updateStatus() {
    const status = document.getElementById('calib-status');
    if (status) status.innerText = `Points selected: ${selectedPoints.length} / 4`;
}

async function saveCalibration() {
    if (selectedPoints.length !== 4) {
        alert("Please select exactly 4 points.");
        return;
    }

    const widthMm = document.getElementById('width-mm').value;
    const heightMm = document.getElementById('height-mm').value;

    try {
        const response = await fetch('/api/calibrate', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                points: selectedPoints,
                width_mm: parseFloat(widthMm),
                height_mm: parseFloat(heightMm)
            })
        });
        const result = await response.json();
        alert(result.message);
    } catch (error) {
        console.error('Error:', error);
        alert("Failed to save calibration.");
    }
}

// --- Masking Logic ---

function addMaskMarker(x, y) {
    const maskMarkersContainer = document.getElementById('mask-markers-container');
    const marker = document.createElement('div');
    marker.className = 'point-marker';
    marker.style.backgroundColor = 'blue';
    marker.style.left = `${x}px`;
    marker.style.top = `${y}px`;
    marker.innerText = maskPoints.length;
    marker.style.display = 'flex';
    marker.style.justifyContent = 'center';
    marker.style.alignItems = 'center';
    marker.style.fontSize = '8px';
    maskMarkersContainer.appendChild(marker);
}

function clearMaskPoints() {
    maskPoints = [];
    document.getElementById('mask-markers-container').innerHTML = '';
    updateMaskStatus();
}

function updateMaskStatus() {
    const status = document.getElementById('mask-status');
    if (status) status.innerText = `Mask points: ${maskPoints.length}`;
}

async function saveMask() {
    try {
        const response = await fetch('/api/mask', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ points: maskPoints })
        });
        const result = await response.json();
        alert(result.message);
    } catch (error) {
        console.error('Error:', error);
        alert("Failed to save mask.");
    }
}

// --- Zones Logic ---

function addZoneMarker(x, y) {
    const zoneMarkersContainer = document.getElementById('zone-markers-container');
    const marker = document.createElement('div');
    marker.className = 'point-marker';
    marker.style.backgroundColor = 'yellow';
    marker.style.left = `${x}px`;
    marker.style.top = `${y}px`;
    zoneMarkersContainer.appendChild(marker);
}

function clearCurrentZonePoints() {
    currentZonePoints = [];
    const zoneMarkersContainer = document.getElementById('zone-markers-container');
    if (zoneMarkersContainer) zoneMarkersContainer.innerHTML = '';
}

function toggleWheelSettings() {
    const type = document.getElementById('zone-type').value;
    const settings = document.getElementById('wheel-settings');
    if (type === 'wheel') {
        settings.classList.remove('hidden');
    } else {
        settings.classList.add('hidden');
    }
}

function addZone() {
    const name = document.getElementById('zone-name').value;
    const type = document.getElementById('zone-type').value;

    if (!name) {
        alert("Please enter a zone name.");
        return;
    }
    if (currentZonePoints.length < 3) {
        alert(`Please define at least 3 points for the zone. (Current: ${currentZonePoints.length})`);
        return;
    }

    const zone = {
        name: name,
        type: type,
        points: [...currentZonePoints],
        settings: {}
    };

    if (type === 'wheel') {
        zone.settings.diameter = parseFloat(document.getElementById('wheel-diameter').value);
    }

    zones.push(zone);
    renderZonesList();

    document.getElementById('zone-name').value = '';
    clearCurrentZonePoints();
}

function removeZone(index) {
    zones.splice(index, 1);
    renderZonesList();
}

function renderZonesList() {
    const list = document.getElementById('zones-list');
    list.innerHTML = '';

    zones.forEach((zone, index) => {
        const li = document.createElement('li');
        li.className = "flex justify-between items-center bg-gray-700 p-2 rounded";
        li.innerHTML = `
    <span>${zone.name} (${zone.type})</span>
    <button onclick="removeZone(${index})" class="text-red-400 hover:text-red-300">✕</button>
`;
        list.appendChild(li);
    });
}

async function saveZones() {
    try {
        const response = await fetch('/api/zones', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ zones: zones })
        });

        if (!response.ok) {
            throw new Error(`Server error: ${response.status} ${response.statusText}`);
        }

        const result = await response.json();
        alert(result.message);
    } catch (error) {
        console.error('Error saving zones:', error);
        alert(`Failed to save zones: ${error.message}`);
    }
}

async function loadZones() {
    try {
        const response = await fetch('/api/zones');
        const data = await response.json();
        if (data.zones) {
            zones = data.zones;
            renderZonesList();
        }
    } catch (error) {
        console.error('Error loading zones:', error);
    }
}

// --- Settings Logic ---

async function saveDetectionSettings() {
    const maxHamsters = document.getElementById('max-hamsters').value;
    const minConfidence = document.getElementById('min-confidence').value;
    try {
        const response = await fetch('/api/settings/detection', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                max_detections: parseInt(maxHamsters),
                min_confidence: parseFloat(minConfidence)
            })
        });
        const result = await response.json();
        alert(result.message); // Changed to alert for feedback
    } catch (error) {
        console.error('Error saving detection settings:', error);
        alert("Failed to save settings.");
    }
}

async function loadSettings() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();
        if (data.max_detections) {
            document.getElementById('max-hamsters').value = data.max_detections;
        }
        if (data.min_confidence) {
            document.getElementById('min-confidence').value = data.min_confidence;
        }
    } catch (error) {
        console.error('Error loading settings:', error);
    }
}

// --- Stats Logic ---

async function updateStats() {
    try {
        const response = await fetch('/api/status');
        const data = await response.json();

        // Update distance (Walking)
        if (data.total_distance_m !== undefined) {
            const distElem = document.getElementById('walking-distance');
            if (distElem) {
                distElem.innerText = `${data.total_distance_m.toFixed(1)} m`;
            }
        }

        // Update Wheel Stats
        if (data.wheel_distance_m !== undefined) {
            const wheelDistElem = document.getElementById('wheel-distance');
            if (wheelDistElem) {
                wheelDistElem.innerText = `${data.wheel_distance_m.toFixed(1)} m`;
            }

            // Show rotations details
            const detailsElem = document.getElementById('wheel-details');
            if (detailsElem && data.wheel_stats) {
                let html = '';
                for (const [name, stats] of Object.entries(data.wheel_stats)) {
                    html += `<div class="text-sm text-gray-400">${name}: ${stats.rotations} revs</div>`;
                }
                detailsElem.innerHTML = html;
            }
        }

    } catch (error) {
        console.error('Error updating stats:', error);
    }
}

// --- Heatmap Logic ---

async function refreshHeatmap() {
    try {
        const response = await fetch('/api/heatmap');
        const data = await response.json();
        lastHeatmapData = data; // Store for tagging
        renderHeatmap(data);
    } catch (error) {
        console.error('Error fetching heatmap:', error);
    }
}

function renderHeatmap(data) {
    const heatmapCanvas = document.getElementById('heatmap-canvas');
    const heatmapBg = document.getElementById('heatmap-bg');

    if (!heatmapCanvas || !heatmapBg) return;

    // Match canvas size to CONTAINER size (visual size)
    const rect = heatmapBg.parentElement.getBoundingClientRect();
    heatmapCanvas.width = rect.width;
    heatmapCanvas.height = rect.height;

    const ctx = heatmapCanvas.getContext('2d');
    ctx.clearRect(0, 0, heatmapCanvas.width, heatmapCanvas.height);

    const gridWidthMm = data.cols * data.cell_size_mm;
    const gridHeightMm = data.rows * data.cell_size_mm;

    const visualW = heatmapBg.clientWidth;
    const visualH = heatmapBg.clientHeight;
    const offsetX = heatmapBg.offsetLeft + heatmapBg.clientLeft;
    const offsetY = heatmapBg.offsetTop + heatmapBg.clientTop;

    const scaleX = visualW / gridWidthMm;
    const scaleY = visualH / gridHeightMm;

    const maxValue = data.max_value || 1;

    // Draw Heatmap
    for (let r = 0; r < data.rows; r++) {
        for (let c = 0; c < data.cols; c++) {
            const duration = data.grid[r][c];
            if (duration > 0) {
                const intensity = Math.min(duration / maxValue, 1.0);
                const hue = (1.0 - intensity) * 240;
                ctx.fillStyle = `hsla(${hue}, 100%, 50%, 0.6)`;

                const x = offsetX + (c * data.cell_size_mm * scaleX);
                const y = offsetY + (r * data.cell_size_mm * scaleY);
                const w = data.cell_size_mm * scaleX;
                const h = data.cell_size_mm * scaleY;

                ctx.fillRect(x, y, w + 0.5, h + 0.5);
            }
        }
    }

    // Draw Existing Tags (Outlines)
    if (data.tags) {
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.8)';
        ctx.lineWidth = 1;
        data.tags.forEach(tag => {
            const x = offsetX + (tag.c * data.cell_size_mm * scaleX);
            const y = offsetY + (tag.r * data.cell_size_mm * scaleY);
            const w = data.cell_size_mm * scaleX;
            const h = data.cell_size_mm * scaleY;
            ctx.strokeRect(x, y, w, h);
        });
    }

    // Draw Current Selection
    if (isTaggingMode) {
        drawSelection(data);
    }
}

function toggleTaggingMode() {
    isTaggingMode = document.getElementById('tagging-mode').checked;
    const controls = document.getElementById('tagging-controls');
    const heatmapCanvas = document.getElementById('heatmap-canvas');

    if (isTaggingMode) {
        controls.classList.remove('hidden');
        heatmapCanvas.style.pointerEvents = 'auto';
    } else {
        controls.classList.add('hidden');
        heatmapCanvas.style.pointerEvents = 'none';
        selectedCells.clear();
        refreshHeatmap();
    }
}

function handleCellSelection(e) {
    if (!lastHeatmapData) return;

    const heatmapBg = document.getElementById('heatmap-bg');
    const container = heatmapBg.parentElement;
    const coords = getCoordinates(e, heatmapBg, container);

    if (!coords) return;

    const gridWidthMm = lastHeatmapData.cols * lastHeatmapData.cell_size_mm;
    const gridHeightMm = lastHeatmapData.rows * lastHeatmapData.cell_size_mm;

    const x_mm = (coords.naturalX / heatmapBg.naturalWidth) * gridWidthMm;
    const y_mm = (coords.naturalY / heatmapBg.naturalHeight) * gridHeightMm;

    const col = Math.floor(x_mm / lastHeatmapData.cell_size_mm);
    const row = Math.floor(y_mm / lastHeatmapData.cell_size_mm);

    if (col >= 0 && col < lastHeatmapData.cols && row >= 0 && row < lastHeatmapData.rows) {
        const key = `${row},${col}`;
        selectedCells.add(key);
        drawSelection(lastHeatmapData);
    }
}

function drawSelection(data) {
    if (!data) return;
    const heatmapCanvas = document.getElementById('heatmap-canvas');
    const heatmapBg = document.getElementById('heatmap-bg');
    const ctx = heatmapCanvas.getContext('2d');

    const visualW = heatmapBg.clientWidth;
    const visualH = heatmapBg.clientHeight;
    const offsetX = heatmapBg.offsetLeft + heatmapBg.clientLeft;
    const offsetY = heatmapBg.offsetTop + heatmapBg.clientTop;

    const gridWidthMm = data.cols * data.cell_size_mm;
    const gridHeightMm = data.rows * data.cell_size_mm;

    const scaleX = visualW / gridWidthMm;
    const scaleY = visualH / gridHeightMm;

    ctx.fillStyle = 'rgba(255, 255, 255, 0.5)';
    selectedCells.forEach(key => {
        const [r, c] = key.split(',').map(Number);
        const x = offsetX + (c * data.cell_size_mm * scaleX);
        const y = offsetY + (r * data.cell_size_mm * scaleY);
        const w = data.cell_size_mm * scaleX;
        const h = data.cell_size_mm * scaleY;
        ctx.fillRect(x, y, w, h);
    });
}

async function applyTag(tagNameOverride) {
    const tagName = tagNameOverride !== undefined ? tagNameOverride : document.getElementById('tag-name').value;

    if (selectedCells.size === 0) {
        alert("No cells selected.");
        return;
    }

    const cells = Array.from(selectedCells).map(key => key.split(',').map(Number));

    try {
        const response = await fetch('/api/grid/tags', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ cells: cells, tag: tagName })
        });
        const result = await response.json();
        console.log(result.message);

        selectedCells.clear();
        refreshHeatmap();
        fetchTagStats();
    } catch (error) {
        console.error('Error applying tag:', error);
        alert("Failed to apply tag.");
    }
}

async function fetchTagStats() {
    try {
        const response = await fetch('/api/grid/stats');
        const stats = await response.json();

        const container = document.getElementById('tag-stats');
        if (container) {
            container.innerHTML = '';
            for (const [tag, duration] of Object.entries(stats)) {
                const div = document.createElement('div');
                div.className = "p-4 bg-gray-700 rounded";

                const hours = Math.floor(duration / 3600);
                const minutes = Math.floor((duration % 3600) / 60);
                const seconds = Math.floor(duration % 60);
                const timeStr = `${hours}h ${minutes}m ${seconds}s`;

                div.innerHTML = `
            <p class="text-gray-400 text-sm">${tag}</p>
            <p class="text-xl font-bold">${timeStr}</p>
        `;
                container.appendChild(div);
            }
        }
    } catch (error) {
        console.error('Error fetching stats:', error);
    }
}

// --- History Logic ---

async function loadHistory() {
    const dateInput = document.getElementById('history-date');
    const date = dateInput.value || new Date().toISOString().split('T')[0];
    dateInput.value = date;

    try {
        const response = await fetch(`/api/history/daily?date=${date}`);
        const data = await response.json();

        const summary = data.summary || {};
        document.getElementById('hist-total-dist').innerText = `${(summary.total_distance_m || 0).toFixed(1)} m`;
        document.getElementById('hist-wheel-dist').innerText = `${(summary.wheel_distance_m || 0).toFixed(1)} m`;
        document.getElementById('hist-rotations').innerText = `${summary.wheel_rotations || 0}`;

        renderCharts(data.logs);

    } catch (error) {
        console.error('Error loading history:', error);
        alert("Failed to load history.");
    }
}

function renderCharts(logs) {
    if (!logs || logs.length === 0) {
        console.log("No logs to render.");
        return;
    }

    const labels = logs.map(log => {
        const d = new Date(log.timestamp);
        return `${d.getHours()}:${d.getMinutes().toString().padStart(2, '0')}`;
    });

    const distances = logs.map(log => log.distance_m);
    const wheelDistances = logs.map(log => log.wheel_m);

    const zoneTotals = {};
    logs.forEach(log => {
        for (const [zone, duration] of Object.entries(log.zone_durations)) {
            if (!zoneTotals[zone]) zoneTotals[zone] = 0;
            zoneTotals[zone] += duration;
        }
    });

    const ctxActivity = document.getElementById('activity-chart').getContext('2d');
    if (activityChart) activityChart.destroy();

    activityChart = new Chart(ctxActivity, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [
                {
                    label: 'Walking (m)',
                    data: distances,
                    borderColor: 'rgb(59, 130, 246)',
                    tension: 0.1
                },
                {
                    label: 'Wheel (m)',
                    data: wheelDistances,
                    borderColor: 'rgb(168, 85, 247)',
                    tension: 0.1
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            scales: {
                y: {
                    beginAtZero: true,
                    title: { display: true, text: 'Distance (m)' }
                }
            }
        }
    });

    const ctxZone = document.getElementById('zone-chart').getContext('2d');
    if (zoneChart) zoneChart.destroy();

    const zoneLabels = Object.keys(zoneTotals);
    const zoneValues = Object.values(zoneTotals);
    const zoneValuesMin = zoneValues.map(v => (v / 60).toFixed(1));

    zoneChart = new Chart(ctxZone, {
        type: 'doughnut',
        data: {
            labels: zoneLabels,
            datasets: [{
                data: zoneValuesMin,
                backgroundColor: [
                    'rgb(255, 99, 132)',
                    'rgb(54, 162, 235)',
                    'rgb(255, 205, 86)',
                    'rgb(75, 192, 192)',
                    'rgb(153, 102, 255)'
                ],
                hoverOffset: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                title: {
                    display: true,
                    text: 'Zone Duration (Minutes)'
                }
            }
        }
    });
}

// --- Initialization ---

document.addEventListener('DOMContentLoaded', () => {
    // Calibration Events
    const calibImg = document.getElementById('calib-img');
    if (calibImg) {
        calibImg.addEventListener('click', (e) => {
            if (selectedPoints.length >= 4) return;
            const container = calibImg.parentElement;
            const coords = getCoordinates(e, calibImg, container);
            if (!coords) return;
            selectedPoints.push([coords.naturalX, coords.naturalY]);
            addMarker(coords.markerX, coords.markerY);
            updateStatus();
        });
    }

    // Mask Events
    const maskImg = document.getElementById('mask-img');
    if (maskImg) {
        maskImg.addEventListener('click', (e) => {
            const container = maskImg.parentElement;
            const coords = getCoordinates(e, maskImg, container);
            if (!coords) return;
            maskPoints.push([coords.naturalX, coords.naturalY]);
            addMaskMarker(coords.markerX, coords.markerY);
            updateMaskStatus();
        });
    }

    // Zone Events
    const zoneImg = document.getElementById('zone-img');
    if (zoneImg) {
        zoneImg.addEventListener('click', (e) => {
            const container = zoneImg.parentElement;
            const coords = getCoordinates(e, zoneImg, container);
            if (!coords) return;
            currentZonePoints.push([coords.naturalX, coords.naturalY]);
            addZoneMarker(coords.markerX, coords.markerY);
        });
    }

    // Heatmap Events
    const heatmapCanvas = document.getElementById('heatmap-canvas');
    if (heatmapCanvas) {
        heatmapCanvas.addEventListener('mousedown', (e) => {
            if (!isTaggingMode) return;
            isDragging = true;
            handleCellSelection(e);
        });
        heatmapCanvas.addEventListener('mousemove', (e) => {
            if (!isTaggingMode || !isDragging) return;
            handleCellSelection(e);
        });
        heatmapCanvas.addEventListener('mouseup', () => isDragging = false);
        heatmapCanvas.addEventListener('mouseleave', () => isDragging = false);
    }

    // Initial Loads
    loadSettings();
    loadZones();

    // Set History Date
    const dateInput = document.getElementById('history-date');
    if (dateInput) {
        dateInput.value = new Date().toISOString().split('T')[0];
    }

    // Start Stats Loop
    setInterval(updateStats, 1000);
});
