const map = L.map('map').setView([28.54, 77.22], 12);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  attribution: '© OpenStreetMap'
}).addTo(map);

const COLORS = ['#FF5C1A','#3B82F6','#10B981','#F59E0B','#8B5CF6','#EF4444','#06B6D4','#84CC16','#F97316','#EC4899'];
let clusterLayers = [], stopLayers = [], stopsVisible = false;

function loadClusters(k = 7) {
  fetch(`/api/clusters`)
    .then(r => r.json())
    .then(data => {
      clusterLayers.forEach(l => map.removeLayer(l));
      clusterLayers = [];
      const stats = document.getElementById('stats');
      const totalLabel = document.getElementById('total-stops-label');
      stats.innerHTML = '';
      totalLabel.textContent = data.total_stops;

      data.clusters.forEach((hub, i) => {
        const color = COLORS[i % COLORS.length];
        const marker = L.circleMarker(hub.center, {
          radius: 18, color, fillColor: color, fillOpacity: 0.3, weight: 2
        }).addTo(map).bindPopup(`<b>${hub.hub_name}</b><br>${hub.stop_count} stops`);
        clusterLayers.push(marker);

        const card = document.createElement('div');
        card.style = `border-left: 3px solid ${color}; padding: 8px; margin-bottom: 8px; background: rgba(255,255,255,0.05); border-radius: 4px;`;
        card.innerHTML = `<div style="font-weight:bold;font-size:13px">${hub.hub_name}</div><div style="font-size:11px;color:#8DA4BC">${hub.stop_count} stops</div>`;
        stats.appendChild(card);
      });
    });
}

document.getElementById('apply-k').addEventListener('click', () => {
  const k = document.getElementById('k-slider').value;
  document.getElementById('k-display').textContent = k;
  fetch(`/api/recluster?k=${k}`)
    .then(r => r.json())
    .then(() => loadClusters(k));
});

document.getElementById('k-slider').addEventListener('input', e => {
  document.getElementById('k-val').textContent = e.target.value;
});

document.getElementById('toggle-stops').addEventListener('click', () => {
  stopsVisible = !stopsVisible;
  if (stopsVisible) {
    fetch('/api/all-stops').then(r => r.json()).then(data => {
      data.stops.forEach(s => {
        const m = L.circleMarker([s.lat, s.lon], {
          radius: 4, color: '#fff', fillColor: '#FF5C1A', fillOpacity: 0.8, weight: 1
        }).addTo(map).bindPopup(s.name);
        stopLayers.push(m);
      });
    });
  } else {
    stopLayers.forEach(l => map.removeLayer(l));
    stopLayers = [];
  }
});

loadClusters();
