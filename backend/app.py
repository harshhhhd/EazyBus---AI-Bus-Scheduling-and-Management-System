from flask import Flask, render_template, jsonify, request, redirect, url_for, session
import json
import os
import subprocess
import sys
import pandas as pd
from functools import wraps
from collections import defaultdict
from math import radians, sin, cos, sqrt, atan2
import heapq

app = Flask(__name__)
app.secret_key = 'eazybus-secret-key-2024'

CSV_FILE      = "south_delhi_filtered.csv"
CLUSTERS_FILE = "clusters.json"

ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated


@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        return render_template('login.html', portal='admin', error='Invalid username or password'), 401
    return render_template('login.html', portal='admin', error=None)


@app.route('/user/login', methods=['GET', 'POST'])
def user_login():
    if request.method == 'POST':
        session['user_logged_in'] = True
        return redirect(url_for('route_map'))
    return render_template('login.html', portal='user', error=None)

@app.route('/user')
def user_portal():
    return render_template('user_portal.html')

@app.route('/admin/logout')
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('index'))


@app.route('/user/logout')
def user_logout():
    session.pop('user_logged_in', None)
    return redirect(url_for('index'))


@app.route('/')
def index():
    return render_template('index.html')



@app.route('/cluster')
def cluster_map():
    return render_template('cluster.html')


@app.route('/route-map')
def route_map():
    return render_template('route_map.html')


@app.route('/admin')
@admin_required
def admin_dashboard():
    return render_template('admin_dashboard.html')


@app.route('/api/clusters')
def get_clusters():
    if not os.path.exists(CLUSTERS_FILE):
        return jsonify({"error": "clusters.json not found"}), 500
    try:
        with open(CLUSTERS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if "clusters" not in data or not data["clusters"]:
            return jsonify({"error": "clusters.json has no clusters array"}), 500
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/kmeans-steps')
def get_kmeans_steps():
    steps_file = "kmeans_steps.json"
    if not os.path.exists(steps_file):
        return jsonify({"error": "kmeans_steps.json not found"}), 500
    try:
        with open(steps_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    
@app.route('/api/all-stops')
def get_all_stops():
    if not os.path.exists(CSV_FILE):
        return jsonify({"error": f"{CSV_FILE} not found"}), 404
    try:
        df = pd.read_csv(CSV_FILE)
        col_map = {}
        for col in df.columns:
            lc = col.lower().strip()
            if lc in ('stop_id', 'id', 'stopid'):                        col_map['stop_id']   = col
            elif lc in ('stop_name', 'name', 'stopname'):                col_map['stop_name'] = col
            elif lc in ('stop_lat', 'lat', 'latitude'):                  col_map['stop_lat']  = col
            elif lc in ('stop_lon', 'lon', 'lng', 'longitude','stop_lng'): col_map['stop_lon'] = col
        df = df.rename(columns={v: k for k, v in col_map.items()})
        if 'stop_id' in df.columns:
            df = df.drop_duplicates(subset='stop_id')
        else:
            df = df.drop_duplicates(subset=['stop_name', 'stop_lat', 'stop_lon'])
        keep = ['stop_name', 'stop_lat', 'stop_lon']
        if 'stop_id' in df.columns:
            keep.insert(0, 'stop_id')
        df = df[keep].copy()
        df['stop_lat'] = pd.to_numeric(df['stop_lat'], errors='coerce')
        df['stop_lon'] = pd.to_numeric(df['stop_lon'], errors='coerce')
        df = df.dropna(subset=['stop_lat', 'stop_lon'])
        df = df[df['stop_lat'].between(28.2, 28.9) & df['stop_lon'].between(76.8, 77.6)]
        has_stop_id = 'stop_id' in df.columns
        stops = [{'stop_id': str(row['stop_id']) if has_stop_id else '',
                  'name': str(row['stop_name']),
                  'lat':  float(row['stop_lat']),
                  'lon':  float(row['stop_lon'])} for _, row in df.iterrows()]
        return jsonify({"stops": stops, "count": len(stops)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route('/api/routes')
def get_routes():
    if not os.path.exists(CSV_FILE):
        return jsonify({"error": f"{CSV_FILE} not found"}), 404
    try:
        df = pd.read_csv(CSV_FILE)
        routes = []
        for route_id, group in df.groupby('route_id'):
            group = group.sort_values('departure_time')
            stops = []
            seen  = set()
            for _, row in group.iterrows():
                sid = str(row['stop_id'])
                if sid not in seen:
                    seen.add(sid)
                    stops.append({
                        'stop_id': sid,
                        'name':    str(row['stop_name']),
                        'lat':     float(row['stop_lat']),
                        'lon':     float(row['stop_lon']),
                        'time':    str(row['departure_time'])
                    })
            if len(stops) >= 2:
                routes.append({
                    'route_id':   int(route_id),
                    'trip_id':    str(group['trip_id'].iloc[0]),
                    'stop_count': len(stops),
                    'from':       stops[0]['name'],
                    'to':         stops[-1]['name'],
                    'stops':      stops
                })
        return jsonify({"routes": routes, "count": len(routes)})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1, phi2 = radians(lat1), radians(lat2)
    a = sin((phi2-phi1)/2)**2 + cos(phi1)*cos(phi2)*sin((radians(lon2-lon1))/2)**2
    return 2*R*atan2(sqrt(a), sqrt(1-a))
 
def _build_graph(df):
    """Build adjacency graph from CSV dataframe."""
    stops = {}
    for _, row in df.drop_duplicates(subset='stop_id').iterrows():
        stops[str(row['stop_id'])] = {
            'name': str(row['stop_name']),
            'lat':  float(row['stop_lat']),
            'lon':  float(row['stop_lon'])
        }
    graph = {sid: [] for sid in stops}
    for route_id, group in df.groupby('route_id'):
        group = group.sort_values('departure_time')
        seq = group.drop_duplicates(subset='stop_id').reset_index(drop=True)
        for i in range(len(seq)-1):
            s1 = str(seq.iloc[i]['stop_id'])
            s2 = str(seq.iloc[i+1]['stop_id'])
            if s1 not in stops or s2 not in stops:
                continue
            dist = _haversine(stops[s1]['lat'], stops[s1]['lon'],
                               stops[s2]['lat'], stops[s2]['lon'])
            graph[s1].append({'to': s2, 'route': int(route_id), 'dist': dist})
            graph[s2].append({'to': s1, 'route': int(route_id), 'dist': dist})
    # deduplicate edges
    for sid in graph:
        seen, uniq = set(), []
        for e in graph[sid]:
            k = (e['to'], e['route'])
            if k not in seen:
                seen.add(k); uniq.append(e)
        graph[sid] = uniq
    return stops, graph
 
def _astar_search(stops, graph, start, goal, blocked=set()):
    if start not in stops or goal not in stops:
        return None, None, None
    gx, gy = stops[goal]['lat'], stops[goal]['lon']
    def h(sid):
        return _haversine(stops[sid]['lat'], stops[sid]['lon'], gx, gy)
    heap = [(h(start), 0.0, start, [start], [])]
    visited = {}
    while heap:
        f, g, cur, path, routes = heapq.heappop(heap)
        if cur in visited and visited[cur] <= g:
            continue
        visited[cur] = g
        if cur == goal:
            return path, routes, g
        for e in graph.get(cur, []):
            nxt = e['to']
            if (cur, nxt) in blocked or nxt not in stops:
                continue
            ng = g + e['dist']
            heapq.heappush(heap, (ng + h(nxt), ng, nxt, path+[nxt], routes+[e['route']]))
    return None, None, None
 
# ════════════════════════════════════════════════════════
#  REPLACE your existing /api/astar route in app.py
#  with this improved version that returns route segments
#  with changeover stops (transfer points)
# ════════════════════════════════════════════════════════

from math import radians, sin, cos, sqrt, atan2
import heapq
from collections import defaultdict

def _hav(lat1,lon1,lat2,lon2):
    R=6371000; p1,p2=radians(lat1),radians(lat2)
    a=sin((p2-p1)/2)**2+cos(p1)*cos(p2)*sin((radians(lon2-lon1))/2)**2
    return 2*R*atan2(sqrt(a),sqrt(1-a))

def _build_route_graph(df):
    """
    Build route dict and stop->routes index.
    FIX: normalise by stop_name so the same physical stop assigned
    different stop_ids across routes is treated as ONE node,
    making the graph fully connected.
    """
    # 1. Canonical name -> id mapping (use smallest stop_id per name)
    name_to_id = {}
    name_to_info = {}
    for name, grp in df.groupby('stop_name'):
        name = str(name).strip()
        row = grp.iloc[0]
        name_to_id[name]   = int(grp['stop_id'].min())
        name_to_info[name] = (float(row['stop_lat']), float(row['stop_lon']))

    # 2. Build routes using canonical ids
    routes = {}
    for route_id, group in df.groupby('route_id'):
        g = group.sort_values('departure_time')
        stops = []; seen = set()
        for _, row in g.iterrows():
            name = str(row['stop_name']).strip()
            sid  = name_to_id[name]
            if sid not in seen:
                seen.add(sid)
                lat, lon = name_to_info[name]
                stops.append({'stop_id': sid, 'name': name,
                              'lat': lat, 'lon': lon,
                              'time': str(row['departure_time'])})
        if len(stops) >= 2:
            routes[int(route_id)] = {'stops': stops,
                                     'from': stops[0]['name'],
                                     'to':   stops[-1]['name']}

    # 3. stop -> routes index
    stop_routes = defaultdict(set)
    for rid, r in routes.items():
        for s in r['stops']:
            stop_routes[s['stop_id']].add(rid)

    return routes, stop_routes


@app.route('/api/astar')
def astar_path():
    src = request.args.get('src','').strip()
    dst = request.args.get('dst','').strip()
    k   = min(request.args.get('k',8,type=int), 12)

    if not src or not dst:
        return jsonify({"error":"src and dst parameters required"}), 400

    if not os.path.exists(CSV_FILE):
        return jsonify({"error":f"{CSV_FILE} not found"}), 404

    try:
        df = pd.read_csv(CSV_FILE)
        routes, stop_routes = _build_route_graph(df)

        # ── FIX 1: raw stop_id -> canonical id mapping ──────────────────
        # The frontend may send a non-canonical stop_id (e.g. 15889 instead
        # of canonical 15845). Map every raw id back to its canonical id so
        # the lookup always succeeds.
        raw_to_canonical = {}
        for name, grp in df.groupby('stop_name'):
            canonical = int(grp['stop_id'].min())
            for sid in grp['stop_id']:
                raw_to_canonical[int(sid)] = canonical

        try:
            src_raw = int(src); dst_raw = int(dst)
        except ValueError:
            return jsonify({"error":"src and dst must be numeric stop IDs"}), 400

        src_sid = raw_to_canonical.get(src_raw, src_raw)
        dst_sid = raw_to_canonical.get(dst_raw, dst_raw)

        if src_sid not in stop_routes:
            return jsonify({"error":f"Source stop {src} not found"}), 404
        if dst_sid not in stop_routes:
            return jsonify({"error":f"Destination stop {dst} not found"}), 404

        src_rids = stop_routes.get(src_sid, set())
        dst_rids = stop_routes.get(dst_sid, set())
        if not src_rids: return jsonify({"error":"Source stop has no routes"}), 404
        if not dst_rids: return jsonify({"error":"Destination stop has no routes"}), 404

        results=[]; seen_sigs=set(); counter=0; heap=[]

        for rid in src_rids:
            for si,s in enumerate(routes[rid]['stops']):
                if s['stop_id']==src_sid:
                    heapq.heappush(heap,(0.0,counter,rid,si,[],0))
                    counter+=1

        visited={}
        while heap and len(results)<k:
            cost,_,cur_rid,cur_idx,segs,n_tr = heapq.heappop(heap)
            key=(cur_rid,cur_idx,n_tr)
            if key in visited and visited[key]<=cost: continue
            visited[key]=cost
            route=routes[cur_rid]['stops']

            for ni in range(cur_idx+1,len(route)):
                s=route[ni]; prev=route[ni-1]
                nc=cost+_hav(prev['lat'],prev['lon'],s['lat'],s['lon'])
                if s['stop_id']==dst_sid:
                    seg={'route_id':cur_rid,'stops':route[cur_idx:ni+1],'changeover':None}
                    full=segs+[seg]
                    # ── FIX 2: deduplicate by full stop-name sequence ────────
                    # Old sig used only first/last stop_id per segment, so two
                    # paths with identical stop sequences but different seg
                    # boundaries produced the same sig and slipped through as
                    # "different" results, OR truly different paths with same
                    # boundary ids looked like duplicates. Use every stop name
                    # in traversal order as the dedup key instead.
                    all_stops_sig = '>>'.join(
                        stp['name']
                        for seg2 in full
                        for stp in seg2['stops']
                    )
                    if all_stops_sig not in seen_sigs:
                        seen_sigs.add(all_stops_sig)
                        results.append({'cost':nc,'transfers':n_tr,'segs':full})
                    break
                if n_tr<3:
                    for orid in stop_routes.get(s['stop_id'],set()):
                        if orid==cur_rid: continue
                        for oi,os2 in enumerate(routes[orid]['stops']):
                            if os2['stop_id']==s['stop_id']:
                                seg={'route_id':cur_rid,'stops':route[cur_idx:ni+1],'changeover':s['name']}
                                heapq.heappush(heap,(nc+300,counter,orid,oi,segs+[seg],n_tr+1))
                                counter+=1

        # Format response
        out=[]
        for p in results:
            total_stops = sum(len(seg['stops']) for seg in p['segs'])
            out.append({
                'dist': round(p['cost']),
                'transfers': p['transfers'],
                'stop_count': total_stops,
                'segs': [{
                    'route_id': seg['route_id'],
                    'changeover': seg['changeover'],
                    'stops': [{'stop_id':s['stop_id'],'name':s['name'],'lat':s['lat'],'lon':s['lon'],'time':s['time']} for s in seg['stops']]
                } for seg in p['segs']]
            })

        return jsonify({"paths":out, "count":len(out)})

    except Exception as e:
        return jsonify({"error":str(e)}), 500
    
    
@app.route('/api/recluster')
def recluster():
    k = request.args.get('k', 7, type=int)
    if not 2 <= k <= 20:
        return jsonify({"error": "k must be between 2 and 20"}), 400
    try:
        result = subprocess.run(
            [sys.executable, "generate_clusters.py", "--k", str(k)],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode != 0:
            return jsonify({"error": result.stderr or "generate_clusters.py failed"}), 500
        with open(CLUSTERS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return jsonify(data)
    except subprocess.TimeoutExpired:
        return jsonify({"error": "Clustering timed out"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
    # ════════════════════════════════════════════════════════
#  APPEND THESE TWO ROUTES TO THE BOTTOM OF app.py
#  (before   if __name__ == '__main__':   )
# ════════════════════════════════════════════════════════

# --------------- Genetic Algorithm Scheduling ---------------

@app.route('/api/ga-schedule', methods=['POST'])
@admin_required
def ga_schedule():
    """
    POST /api/ga-schedule
    Generates a full-day schedule for ALL bus routes:
      - Every route gets exactly 1 driver + 1 conductor
      - Each crew member works 8h then rests 8h
      - Remaining crew are placed on Rest/Standby

    Body (JSON, all optional):
      population_size  int   – GA population size     (default 20)
      generations      int   – GA generations         (default 40)
      mutation_rate    float – mutation probability   (default 0.05)
      route_limit      int   – limit routes for speed (default: all)
    """
    try:
        from genetic_scheduler import run_genetic_algorithm
        data = request.get_json(silent=True) or {}

        population_size = int(data.get('population_size', 20))
        generations     = int(data.get('generations',     40))
        mutation_rate   = float(data.get('mutation_rate', 0.05))
        route_limit     = data.get('route_limit', None)

        # Clamp to safe ranges
        population_size = max(5,  min(population_size, 50))
        generations     = max(10, min(generations,     100))
        mutation_rate   = max(0.01, min(mutation_rate, 0.5))

        # ── Load routes from CSV ────────────────────────────────
        if not os.path.exists(CSV_FILE):
            return jsonify({"error": f"{CSV_FILE} not found"}), 404

        df = pd.read_csv(CSV_FILE)
        routes = []
        for route_id, group in df.groupby('route_id'):
            group = group.sort_values('departure_time')
            stops = group.drop_duplicates(subset='stop_id').reset_index(drop=True)
            if len(stops) < 1:
                continue
            routes.append({
                "route_id":   int(route_id),
                "from":       str(stops.iloc[0]['stop_name']),
                "to":         str(stops.iloc[-1]['stop_name']),
                "start_time": str(stops.iloc[0]['departure_time']),
                "stop_count": len(stops),
            })

        # Optional limit for faster response during development
        if route_limit and isinstance(route_limit, int) and route_limit > 0:
            routes = routes[:route_limit]

        if not routes:
            return jsonify({"error": "No routes found in CSV"}), 500

        # ── Load crew from CSV ──────────────────────────────────
        CREW_FILE = "dtc_driver_data.csv"
        if not os.path.exists(CREW_FILE):
            return jsonify({"error": f"{CREW_FILE} not found"}), 404

        crew_df      = pd.read_csv(CREW_FILE)
        driver_records = crew_df.to_dict(orient='records')

        # ── Run GA ─────────────────────────────────────────────
        result = run_genetic_algorithm(
            routes          = routes,
            population_size = population_size,
            generations     = generations,
            mutation_rate   = mutation_rate,
            driver_records  = driver_records,
        )

        duties = result.get('duties', [])

        # Routes covered
        routes_covered = len(set(d.get('route') or d.get('route_id') for d in duties if d.get('route') or d.get('route_id')))

        # Drivers used
        drivers_used = len(set(d.get('driver') or d.get('driver_id') for d in duties if d.get('driver') or d.get('driver_id')))

        rest_values = [float(d['rest_hours']) for d in duties if d.get('rest_hours') not in (None, '', 'undefined')]
        avg_rest = round(sum(rest_values) / len(rest_values), 2) if rest_values else 0

        # Linked / Unlinked
        linked   = sum(1 for d in duties if str(d.get('type','')).lower() == 'linked')
        unlinked = sum(1 for d in duties if str(d.get('type','')).lower() == 'unlinked')

        # Fitness normalized to 0-1
        raw_fitness = result.get('fitness', 0)
        normalized_fitness = round(min(raw_fitness / len(routes), 1.0), 4) if routes else 0

        result['routes_covered']  = routes_covered
        result['drivers_used']    = drivers_used
        result['avg_rest_hours']  = avg_rest
        result['linked']          = linked
        result['unlinked']        = unlinked
        result['total_duties']    = len(duties)
        result['fitness']         = normalized_fitness

        return jsonify(result)

    except FileNotFoundError as e:
        return jsonify({"error": str(e)}), 404
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        import traceback
        return jsonify({"error": str(e), "trace": traceback.format_exc()}), 500


@app.route('/api/ga-schedule/explain', methods=['POST'])
@admin_required
def ga_schedule_explain():
    """
    POST /api/ga-schedule/explain
    Body: { "duty": { ...duty object... }, "summary": { ...summary... } }
    Calls Anthropic API to explain the schedule or a specific duty.
    Returns { "explanation": "..." }
    """
    try:
        import anthropic
        data = request.get_json(silent=True) or {}
        duty    = data.get('duty')
        summary = data.get('summary', {})

        if duty:
            prompt = (
                f"You are a DTC (Delhi Transport Corporation) operations analyst. "
                f"Explain this bus duty assignment in 2-3 clear sentences for an operations dashboard. "
                f"Duty: Driver {duty['driver']} assigned to Route {duty['route']} "
                f"({duty['duty_type']} duty, {duty['shift_type']} shift {duty['start_time']}–{duty['end_time']}). "
                f"Bus: {duty['bus']}. Rest hours before this duty: {duty['rest_hours']}h. "
                f"Mention if anything looks notable (e.g. low rest, night shift, busy route)."
            )
        else:
            prompt = (
                f"You are a DTC operations analyst. Summarise this Genetic Algorithm scheduling result "
                f"in 3-4 sentences for a manager. "
                f"Total duties: {summary.get('total_duties')}, "
                f"Linked: {summary.get('linked')}, Unlinked: {summary.get('unlinked')}, "
                f"Routes covered: {summary.get('unique_routes')}, "
                f"Average rest between duties: {summary.get('avg_rest_hours')}h, "
                f"Drivers used: {summary.get('drivers_used')}, "
                f"Fitness score: {data.get('fitness')}. "
                f"Comment on operational quality and any recommendations."
            )

        client = anthropic.Anthropic()
        message = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}]
        )
        explanation = message.content[0].text
        return jsonify({"explanation": explanation})

    except Exception as e:
        return jsonify({"explanation": f"AI explanation unavailable: {str(e)}"}), 200


if __name__ == '__main__':
    if not os.path.exists(CLUSTERS_FILE):
        print("⚠  clusters.json not found — run: python generate_clusters.py")
    if not os.path.exists(CSV_FILE):
        print(f"⚠  {CSV_FILE} not found")
    app.run(debug=True, port=5001)
    

