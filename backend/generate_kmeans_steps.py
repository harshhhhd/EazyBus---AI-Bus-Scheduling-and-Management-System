"""
generate_kmeans_steps.py
Run: python generate_kmeans_steps.py --k 7
Creates kmeans_steps.json used by cluster.html animation.
"""
import argparse
import json
import numpy as np
import pandas as pd

CSV_FILE  = "south_delhi_filtered.csv"
OUT_FILE  = "kmeans_steps.json"


def run(k=7, csv_path=CSV_FILE, out_path=OUT_FILE, max_iter=15):
    print(f"Reading {csv_path}…")
    df = pd.read_csv(csv_path)

    stops = df[['stop_id','stop_name','stop_lat','stop_lon']].drop_duplicates(subset='stop_id')
    stops = stops.dropna(subset=['stop_lat','stop_lon'])
    stops = stops[
        stops['stop_lat'].between(28.2, 28.9) &
        stops['stop_lon'].between(76.8, 77.6)
    ].reset_index(drop=True)
    print(f"Unique stops: {len(stops)}")

    X = stops[['stop_lat','stop_lon']].values

    # ── KMeans++ initialisation ──────────────────────────────────
    rng = np.random.RandomState(42)
    init_idx = [int(rng.randint(0, len(X)))]
    for _ in range(k - 1):
        dists = np.array([
            min(float(np.sum((x - X[i])**2)) for i in init_idx)
            for x in X
        ])
        probs = dists / dists.sum()
        init_idx.append(int(rng.choice(len(X), p=probs)))

    initial_centers = X[init_idx].tolist()
    centers = np.array(initial_centers, dtype=float)

    # ── Iterate until convergence ────────────────────────────────
    steps = []
    for it in range(max_iter):
        dists  = np.array([[np.sum((x - c)**2) for c in centers] for x in X])
        labels = dists.argmin(axis=1)

        new_centers = np.array([
            X[labels == ki].mean(axis=0) if (labels == ki).any() else centers[ki]
            for ki in range(k)
        ])

        steps.append({
            "iteration": it + 1,
            "centers":   new_centers.tolist(),
            "labels":    labels.tolist()
        })

        converged = np.allclose(centers, new_centers, atol=1e-8)
        centers   = new_centers
        if converged:
            print(f"Converged at iteration {it + 1}")
            break
    else:
        print(f"Reached max iterations ({max_iter})")

    # ── Build stops list ─────────────────────────────────────────
    stops_list = [
        {"name": str(r['stop_name']),
         "lat":  float(r['stop_lat']),
         "lon":  float(r['stop_lon'])}
        for _, r in stops.iterrows()
    ]

    out = {
        "k":               k,
        "stops":           stops_list,
        "initial_centers": initial_centers,
        "steps":           steps
    }

    with open(out_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)

    print(f"✓ Saved {len(steps)} iterations, {len(stops_list)} stops → {out_path}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--k',   type=int, default=7)
    parser.add_argument('--csv', type=str, default=CSV_FILE)
    parser.add_argument('--out', type=str, default=OUT_FILE)
    args = parser.parse_args()
    run(k=args.k, csv_path=args.csv, out_path=args.out)