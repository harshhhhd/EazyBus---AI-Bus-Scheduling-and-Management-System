"""
generate_clusters.py
Run: python generate_clusters.py --k 7

Generates:
  - clusters.json        (hub #1 = most stops, hub #k = fewest)
  - kmeans_steps.json    (animation data, same ranking)
"""
import argparse, json
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from collections import Counter

LANDMARK_BOXES = [
    ((28.55, 28.58), (77.14, 77.20), "RK Puram / Munirka"),
    ((28.54, 28.56), (77.24, 77.27), "Nehru Place / Kalkaji"),
    ((28.51, 28.54), (77.20, 77.24), "Saket / Malviya Nagar"),
    ((28.54, 28.57), (77.19, 77.23), "Hauz Khas / Green Park"),
    ((28.51, 28.54), (77.14, 77.20), "Vasant Kunj / Mehrauli"),
    ((28.49, 28.54), (77.27, 77.33), "Okhla / Badarpur"),
    ((28.56, 28.59), (76.96, 77.02), "Rewla Khanpur"),
    ((28.56, 28.60), (77.19, 77.24), "South Extension"),
    ((28.53, 28.56), (77.23, 77.27), "Greater Kailash"),
    ((28.54, 28.58), (77.23, 77.28), "Lajpat Nagar"),
    ((28.52, 28.55), (77.25, 77.28), "Govindpuri"),
    ((28.50, 28.54), (77.17, 77.22), "Mehrauli"),
    ((28.54, 28.58), (77.21, 77.25), "Panchsheel"),
    ((28.53, 28.56), (77.19, 77.22), "IIT / Aurobindo Marg"),
    ((28.56, 28.59), (77.16, 77.20), "Sarojini Nagar"),
]

def assign_name(lat, lon, used):
    for (lat_min, lat_max), (lon_min, lon_max), name in LANDMARK_BOXES:
        if lat_min <= lat <= lat_max and lon_min <= lon <= lon_max and name not in used:
            return name
    return None

def load_stops(csv_path):
    df = pd.read_csv(csv_path)
    col_map = {}
    for col in df.columns:
        lc = col.lower().strip()
        if lc in ('stop_id','id','stopid'):                              col_map['stop_id']   = col
        elif lc in ('stop_name','name','stopname','stop name'):          col_map['stop_name'] = col
        elif lc in ('stop_lat','lat','latitude','stop_latitude'):        col_map['stop_lat']  = col
        elif lc in ('stop_lon','lon','lng','longitude','stop_lng'):      col_map['stop_lon']  = col
    df = df.rename(columns={v: k for k, v in col_map.items()})
    if 'stop_id' in df.columns:
        df = df.drop_duplicates(subset='stop_id')
    else:
        df = df.drop_duplicates(subset=['stop_name','stop_lat','stop_lon'])
    df['stop_lat'] = pd.to_numeric(df['stop_lat'], errors='coerce')
    df['stop_lon'] = pd.to_numeric(df['stop_lon'], errors='coerce')
    df = df.dropna(subset=['stop_lat','stop_lon'])
    df = df[df['stop_lat'].between(28.2,28.9) & df['stop_lon'].between(76.8,77.6)]
    return df.reset_index(drop=True)


def generate_clusters(csv_path="south_delhi_filtered.csv", n_clusters=7, output_path="clusters.json"):
    print(f"Reading {csv_path}...")
    stops_df = load_stops(csv_path)
    print(f"Unique stops in Delhi bounds: {len(stops_df)}")

    X = stops_df[['stop_lat','stop_lon']].values
    km = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    raw_labels = km.fit_predict(X)

    # ── Sort clusters: most stops = hub #1, fewest = hub #n ──────
    counts = Counter(raw_labels)
    # sorted_raw[i] = raw kmeans label that should become hub #(i+1)
    sorted_raw = [lab for lab, _ in sorted(counts.items(), key=lambda x: -x[1])]
    remap = {old: new for new, old in enumerate(sorted_raw)}

    clusters = []
    for new_idx, old_idx in enumerate(sorted_raw):
        mask = raw_labels == old_idx
        grp  = stops_df[mask].copy()
        cx, cy = km.cluster_centers_[old_idx]

        grp['dist'] = ((grp['stop_lat'] - cx)**2 + (grp['stop_lon'] - cy)**2)**0.5
        radius_m = int(grp['dist'].max() * 111000)

        stop_list = [{"id": str(r.stop_id) if 'stop_id' in grp.columns else '',
                      "name": str(r.stop_name),
                      "lat":  float(r.stop_lat),
                      "lon":  float(r.stop_lon)}
                     for _, r in grp.iterrows()]

        clusters.append({
            "hub_id":       new_idx + 1,
            "hub_name":     "",
            "center":       [float(cx), float(cy)],
            "radius":       radius_m,
            "stop_count":   len(grp),
            "stops_assigned": [s["name"] for s in stop_list],
            "stops":        stop_list
        })

    # Assign meaningful names based on centroid location
    used = set()
    for cl in clusters:
        lat, lon = cl["center"]
        name = assign_name(lat, lon, used)
        if not name:
            name = cl["stops_assigned"][0] if cl["stops_assigned"] else f"Hub {cl['hub_id']}"
        cl["hub_name"] = name
        used.add(name)

    output = {"clusters": clusters, "total_stops": len(stops_df), "k": n_clusters}
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)

    print(f"\n✓ Saved {n_clusters} clusters to {output_path}")
    for cl in clusters:
        print(f"  Hub #{cl['hub_id']}  {cl['hub_name']:<30s}  {cl['stop_count']} stops")

    # Also generate animation steps with same ranking
    _generate_kmeans_steps(X, stops_df, n_clusters, sorted_raw, km.cluster_centers_)


def _generate_kmeans_steps(X, stops_df, k, sorted_raw, final_centers_raw,
                            output_path="kmeans_steps.json"):
    """
    Simulate K-Means step by step.
    At every iteration, remap labels so that:
      most stops in this iteration → hub #1
      fewest stops → hub #k
    This keeps the animation consistent with clusters.json ranking.
    """
    rng = np.random.RandomState(42)

    # KMeans++ init
    init_idx = [int(rng.randint(len(X)))]
    for _ in range(k - 1):
        dists = np.array([
            min(float(np.sum((x - X[i])**2)) for i in init_idx) for x in X
        ])
        probs = dists / dists.sum()
        init_idx.append(int(rng.choice(len(X), p=probs)))
    init_centers = X[np.array(init_idx)]

    # Remap initial centers to match sorted_raw order
    # sorted_raw[i] = old kmeans label → hub index i
    # For initial centers we just present them in sorted_raw order
    init_centers_remapped = [init_centers[i % len(init_centers)].tolist() for i in range(k)]

    centers = init_centers.copy()
    steps = []

    for it in range(20):
        dists_mat = np.array([[np.sum((x - c)**2) for c in centers] for x in X])
        labels_raw = dists_mat.argmin(axis=1)
        new_centers = np.array([
            X[labels_raw == ki].mean(axis=0) if (labels_raw == ki).any() else centers[ki]
            for ki in range(k)
        ])

        # Sort this iteration: most stops → index 0
        it_counts = Counter(labels_raw)
        it_sorted = [lab for lab, _ in sorted(it_counts.items(), key=lambda x: -x[1])]
        it_remap  = {old: new for new, old in enumerate(it_sorted)}

        remapped_labels  = [it_remap[int(l)] for l in labels_raw]
        remapped_centers = [new_centers[it_sorted[i]].tolist() for i in range(k)]

        steps.append({
            'iteration': it + 1,
            'centers':   remapped_centers,
            'labels':    remapped_labels
        })

        converged = np.allclose(centers, new_centers, atol=1e-6)
        centers   = new_centers
        if converged:
            print(f"  K-Means animation converged at iteration {it + 1}")
            break

    stops_list = [
        {"name": str(r['stop_name']), "lat": float(r['stop_lat']), "lon": float(r['stop_lon'])}
        for _, r in stops_df.iterrows()
    ]

    out = {
        "k":               k,
        "stops":           stops_list,
        "initial_centers": init_centers_remapped,
        "steps":           steps
    }
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(out, f)

    print(f"✓ Saved {len(steps)} K-Means animation steps to {output_path}")

    # Verify
    final_counts = Counter(steps[-1]['labels'])
    print("\n  Final hub ranking:")
    for i in range(k):
        print(f"    Hub #{i+1}: {final_counts[i]} stops  {'← most' if i==0 else '← fewest' if i==k-1 else ''}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--k',   type=int, default=7)
    parser.add_argument('--csv', type=str, default="south_delhi_filtered.csv")
    parser.add_argument('--out', type=str, default="clusters.json")
    args = parser.parse_args()
    generate_clusters(csv_path=args.csv, n_clusters=args.k, output_path=args.out)