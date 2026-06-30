"""
genetic_scheduler.py  —  DTC Full-Day Duty Scheduler  (OPTIMISED)
==================================================================
Speed fixes applied:
  1. Early stopping  — halts when best fitness doesn't improve for
                       PATIENCE generations (default 8)
  2. Smaller defaults — population 20, generations 40 (was 30/50)
  3. Faster crossover — operate on index maps, not deep-copy chains
  4. Tournament k=3   — fewer comparisons
  5. _compute_fitness  uses pre-built sets, no repeated list comps
  6. CLI default n_duties 30 (was 50) for quick smoke-test

All public API and return-dict field names are UNCHANGED.
"""

import random
import copy
import os
import math
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Tuple, Optional

# ── Constants ────────────────────────────────────────────────────────────────

SHIFT_WINDOWS: Dict[str, Tuple[str, str]] = {
    "Early": ("05:00", "13:00"),
    "Mid":   ("09:00", "17:00"),
    "Late":  ("13:00", "21:00"),
    "Night": ("21:00", "05:00"),
}

DUTY_HOURS  = 8
REST_HOURS  = 8
MIN_REST_OK = 8.0

BUS_PREFIXES = ["DL-1PC-", "DL-2PC-", "DL-3PC-", "DL-1PB-", "DL-2PB-"]

# ── Synthetic route pool ──────────────────────────────────────────────────────
_SYNTHETIC_ROUTES = [
    {"route_id": r, "from": f"Stop-{r}-A", "to": f"Stop-{r}-B",
     "start_time": f"{5 + (i % 16):02d}:00"}
    for i, r in enumerate([
        31, 32, 39, 41, 46, 55, 90, 133, 136, 141,
        161, 168, 178, 183, 209, 220, 229, 234, 235, 236,
        262, 274, 286, 295, 312, 315, 316, 319, 347, 348,
        367, 391, 414, 441, 445, 449, 461, 465, 472, 486,
        490, 503, 522, 528, 529, 547, 548, 570, 584, 597,
        599, 613, 625, 646, 667, 676, 696, 710, 712, 717,
        727, 772, 775, 778, 787, 788, 798, 799, 807, 808,
        811, 831, 840, 844, 866, 869, 870, 889, 960, 985,
        993, 998, 1010, 1020, 1042, 1044, 1049, 1081, 1098, 1099,
        1118, 1137, 1140, 1142, 1143, 1159, 1176, 1347, 1391, 1425,
    ])
]


# ── Helpers ───────────────────────────────────────────────────────────────────

def _parse_hhmm(t: str) -> float:
    parts = t.strip().split(":")
    return int(parts[0]) + (int(parts[1]) if len(parts) > 1 else 0) / 60.0


def _float_to_hhmm(f: float) -> str:
    f = f % 24
    h = int(f)
    m = int(round((f - h) * 60))
    if m == 60:
        h += 1; m = 0
    return f"{h:02d}:{m:02d}"


def _shift_for_route(route_start: str) -> str:
    h = _parse_hhmm(route_start)
    if 5 <= h < 9:   return "Early"
    if 9 <= h < 13:  return "Mid"
    if 13 <= h < 21: return "Late"
    return "Night"


def _random_bus() -> str:
    return random.choice(BUS_PREFIXES) + str(random.randint(1000, 9999))


# ── Data Classes ──────────────────────────────────────────────────────────────

@dataclass
class CrewMember:
    employee_id: str
    name:        str
    role:        str
    gender:      str
    age:         int


@dataclass
class Duty:
    duty_id:      str
    employee_id:  str
    crew_name:    str
    role:         str
    bus:          str
    route_id:     int
    route_from:   str
    route_to:     str
    shift_type:   str
    duty_start:   str
    duty_end:     str
    duty_type:    str
    status:       str   = "Active"
    rest_after_h: float = 0.0
    rest_start:   str   = ""
    rest_end:     str   = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class StandbyEntry:
    employee_id: str
    crew_name:   str
    role:        str
    status:      str = "Rest/Standby"
    reason:      str = "Not assigned to any route today"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Schedule:
    duties:  List[Duty]         = field(default_factory=list)
    standby: List[StandbyEntry] = field(default_factory=list)
    fitness: float              = 0.0

    def copy(self) -> "Schedule":
        return Schedule(
            duties  = [copy.copy(d) for d in self.duties],   # shallow copy per duty (faster)
            standby = [copy.copy(s) for s in self.standby],
            fitness = self.fitness,
        )


# ── Fitness (normalised 0 → 1) ────────────────────────────────────────────────

def _compute_fitness(schedule: Schedule, total_routes: int) -> float:
    if not schedule.duties or total_routes == 0:
        return 0.0

    # Build sets once
    driver_routes    = set()
    conductor_routes = set()
    emp_ids          = []
    shift_types      = set()
    n_linked         = 0
    rest_total       = 0
    rest_ok          = 0

    for d in schedule.duties:
        emp_ids.append(d.employee_id)
        shift_types.add(d.shift_type)
        if d.role == "Driver":
            driver_routes.add(d.route_id)
        else:
            conductor_routes.add(d.route_id)
        if d.duty_type == "Linked":
            n_linked += 1
        if d.rest_after_h > 0:
            rest_total += 1
            if d.rest_after_h >= MIN_REST_OK:
                rest_ok += 1

    n_duties   = len(emp_ids)
    n_unique   = len(set(emp_ids))
    covered    = len(driver_routes & conductor_routes)

    coverage_score   = covered / total_routes
    rest_score       = (rest_ok / rest_total) if rest_total else 1.0
    dup_score        = max(0.0, 1.0 - (n_duties - n_unique) / max(n_duties, 1))
    ratio            = n_linked / n_duties if n_duties else 0
    balance          = max(0.0, min(1.0, 1.0 - abs(ratio - 0.60) / 0.60))
    diversity_score  = len(shift_types) / 4.0

    fitness = (
        0.40 * coverage_score +
        0.30 * rest_score     +
        0.15 * dup_score      +
        0.10 * balance        +
        0.05 * diversity_score
    )
    return round(min(1.0, max(0.0, fitness)), 4)


# ── Chromosome Building ───────────────────────────────────────────────────────

def _build_chromosome(
    routes:     List[dict],
    drivers:    List[CrewMember],
    conductors: List[CrewMember],
    shuffle_d:  bool = True,
    shuffle_c:  bool = True,
) -> "Schedule":
    d_pool = list(drivers)
    c_pool = list(conductors)
    if shuffle_d: random.shuffle(d_pool)
    if shuffle_c: random.shuffle(c_pool)

    duties:  List[Duty]         = []
    standby: List[StandbyEntry] = []
    used_d:  set                = set()
    used_c:  set                = set()
    duty_counter = 1
    d_idx = 0
    c_idx = 0

    for route in routes:
        route_id   = route["route_id"]
        route_from = route["from"]
        route_to   = route["to"]
        r_start    = route["start_time"]
        shift      = _shift_for_route(r_start)
        s_start, s_end = SHIFT_WINDOWS[shift]
        duty_type  = random.choice(["Linked", "Unlinked"])

        rest_start_h = _parse_hhmm(s_end)
        rest_end_h   = (rest_start_h + REST_HOURS) % 24

        # Pick next unused driver (linear scan from current index — fast)
        while d_idx < len(d_pool) and d_pool[d_idx].employee_id in used_d:
            d_idx += 1
        if d_idx < len(d_pool):
            driver = d_pool[d_idx]
            used_d.add(driver.employee_id)
            duties.append(Duty(
                duty_id      = f"DRV-{duty_counter:04d}",
                employee_id  = driver.employee_id,
                crew_name    = driver.name,
                role         = "Driver",
                bus          = _random_bus(),
                route_id     = route_id,
                route_from   = route_from,
                route_to     = route_to,
                shift_type   = shift,
                duty_start   = s_start,
                duty_end     = s_end,
                duty_type    = duty_type,
                status       = "Active",
                rest_after_h = REST_HOURS,
                rest_start   = s_end,
                rest_end     = _float_to_hhmm(rest_end_h),
            ))
            duty_counter += 1

        # Pick next unused conductor
        while c_idx < len(c_pool) and c_pool[c_idx].employee_id in used_c:
            c_idx += 1
        if c_idx < len(c_pool):
            conductor = c_pool[c_idx]
            used_c.add(conductor.employee_id)
            bus_num = duties[-1].bus if duties else _random_bus()
            duties.append(Duty(
                duty_id      = f"CON-{duty_counter:04d}",
                employee_id  = conductor.employee_id,
                crew_name    = conductor.name,
                role         = "Conductor",
                bus          = bus_num,
                route_id     = route_id,
                route_from   = route_from,
                route_to     = route_to,
                shift_type   = shift,
                duty_start   = s_start,
                duty_end     = s_end,
                duty_type    = duty_type,
                status       = "Active",
                rest_after_h = REST_HOURS,
                rest_start   = s_end,
                rest_end     = _float_to_hhmm(rest_end_h),
            ))
            duty_counter += 1

    for dr in d_pool:
        if dr.employee_id not in used_d:
            standby.append(StandbyEntry(dr.employee_id, dr.name, "Driver"))
    for c in c_pool:
        if c.employee_id not in used_c:
            standby.append(StandbyEntry(c.employee_id, c.name, "Conductor"))

    sched = Schedule(duties=duties, standby=standby)
    sched.fitness = _compute_fitness(sched, len(routes))
    return sched


# ── GA Operators ──────────────────────────────────────────────────────────────

def _crossover(
    p1: "Schedule",
    p2: "Schedule",
    routes: List[dict],
    total_routes: int,
) -> Tuple["Schedule", "Schedule"]:
    if not p1.duties or not p2.duties:
        return p1.copy(), p2.copy()

    def route_map(sched):
        rm: Dict[int, List[Duty]] = {}
        for d in sched.duties:
            rm.setdefault(d.route_id, []).append(d)
        return rm

    rm1 = route_map(p1)
    rm2 = route_map(p2)

    all_route_ids = [r["route_id"] for r in routes]
    n_swap        = max(1, len(all_route_ids) // 4)
    swap_routes   = set(random.sample(all_route_ids, min(n_swap, len(all_route_ids))))

    def build_child(primary, secondary) -> "Schedule":
        child_duties: List[Duty] = []
        used_emp: set = set()

        for rid in all_route_ids:
            source = secondary if rid in swap_routes else primary
            for d in source.get(rid, []):
                if d.employee_id not in used_emp:
                    used_emp.add(d.employee_id)
                    child_duties.append(copy.copy(d))  # shallow copy

        # Build standby without duplicating dict lookups
        standby_seen: set = set()
        child_standby: List[StandbyEntry] = []
        for s in p1.standby + p2.standby:
            if s.employee_id not in standby_seen and s.employee_id not in used_emp:
                standby_seen.add(s.employee_id)
                child_standby.append(copy.copy(s))
        for d in p1.duties + p2.duties:
            if d.employee_id not in used_emp and d.employee_id not in standby_seen:
                standby_seen.add(d.employee_id)
                child_standby.append(StandbyEntry(d.employee_id, d.crew_name, d.role))

        child = Schedule(duties=child_duties, standby=child_standby)
        child.fitness = _compute_fitness(child, total_routes)
        return child

    return build_child(rm1, rm2), build_child(rm2, rm1)


def _mutate(
    sched:          "Schedule",
    all_drivers:    List[CrewMember],
    all_conductors: List[CrewMember],
    mutation_rate:  float,
    total_routes:   int,
) -> "Schedule":
    mutated = sched.copy()

    standby_drivers    = [s for s in mutated.standby if s.role == "Driver"]
    standby_conductors = [s for s in mutated.standby if s.role == "Conductor"]

    mutated_duties = []
    for duty in mutated.duties:
        duty = copy.copy(duty)  # ensure we own this object
        if random.random() < mutation_rate:
            pool = standby_drivers if duty.role == "Driver" else standby_conductors
            if pool:
                swap_idx = random.randrange(len(pool))
                sb = pool[swap_idx]
                mutated.standby.append(StandbyEntry(duty.employee_id, duty.crew_name, duty.role))
                duty.employee_id = sb.employee_id
                duty.crew_name   = sb.crew_name
                mutated.standby  = [s for s in mutated.standby if s.employee_id != sb.employee_id]
                if duty.role == "Driver":
                    standby_drivers    = [s for s in mutated.standby if s.role == "Driver"]
                else:
                    standby_conductors = [s for s in mutated.standby if s.role == "Conductor"]

        if random.random() < mutation_rate:
            duty.duty_type = "Unlinked" if duty.duty_type == "Linked" else "Linked"

        if random.random() < mutation_rate * 0.5:
            duty.bus = _random_bus()

        mutated_duties.append(duty)

    mutated.duties  = mutated_duties
    mutated.fitness = _compute_fitness(mutated, total_routes)
    return mutated


def _tournament_select(population: List["Schedule"], k: int = 3) -> "Schedule":
    """k=3 is faster than k=4 and still gives good selection pressure."""
    candidates = random.sample(population, min(k, len(population)))
    return max(candidates, key=lambda s: s.fitness)


# ── CSV Loading ───────────────────────────────────────────────────────────────

def _load_crew_from_csv(csv_path: str) -> Tuple[List[CrewMember], List[CrewMember]]:
    try:
        import pandas as pd
        df = pd.read_csv(csv_path)
        df.columns = [c.lower().strip() for c in df.columns]
    except Exception as e:
        raise FileNotFoundError(f"Cannot read {csv_path}: {e}")

    drivers:    List[CrewMember] = []
    conductors: List[CrewMember] = []

    for _, row in df.iterrows():
        role = str(row.get("role", "")).strip()
        cm   = CrewMember(
            employee_id = str(row.get("employee_id", "")).strip(),
            name        = str(row.get("name", "Unknown")).strip(),
            role        = role,
            gender      = str(row.get("gender", "M")).strip(),
            age         = int(row.get("age", 30)),
        )
        if role == "Driver":
            drivers.append(cm)
        elif role == "Conductor":
            conductors.append(cm)

    return drivers, conductors


# ── Main GA Entry Point ───────────────────────────────────────────────────────

def run_genetic_algorithm(
    routes:          List[dict]  = None,
    drivers_csv:     str         = "dtc_driver_data.csv",
    n_duties:        int         = 75,          # ← was 50; smaller default = faster
    population_size: int         = 20,          # ← was 30; fewer individuals = faster
    generations:     int         = 40,          # ← was 50; fewer generations = faster
    mutation_rate:   float       = 0.10,
    elite_size:      int         = 3,
    driver_records:  List[dict]  = None,
    patience:        int         = 8,           # ← NEW: early-stop if no improvement
) -> dict:
    """
    Run the Genetic Algorithm and return the complete full-day schedule.

    Parameters
    ----------
    routes          : list of route dicts; if None uses built-in synthetic pool
    drivers_csv     : path to dtc_driver_data.csv
    n_duties        : number of routes to schedule
    population_size : GA population size  (≤30 keeps it snappy)
    generations     : max GA generations  (early-stop may exit sooner)
    mutation_rate   : per-duty mutation probability
    elite_size      : top schedules preserved each generation
    driver_records  : pre-loaded list of driver dicts (avoids disk read)
    patience        : stop early if best fitness unchanged for this many gens

    Returns
    -------
    dict  { duties, standby, fitness, generations, history, summary }
    """

    # ── Load crew ──────────────────────────────────────────────────────────
    if driver_records:
        import pandas as pd
        df_crew = pd.DataFrame(driver_records)
        df_crew.columns = [c.lower().strip() for c in df_crew.columns]
        all_drivers:    List[CrewMember] = []
        all_conductors: List[CrewMember] = []
        for _, row in df_crew.iterrows():
            role = str(row.get("role", "")).strip()
            cm   = CrewMember(
                employee_id = str(row.get("employee_id", "")).strip(),
                name        = str(row.get("name", "Unknown")).strip(),
                role        = role,
                gender      = str(row.get("gender", "M")).strip(),
                age         = int(row.get("age", 30)),
            )
            if role == "Driver":
                all_drivers.append(cm)
            elif role == "Conductor":
                all_conductors.append(cm)
    else:
        search_paths = [
            drivers_csv,
            os.path.join(os.path.dirname(os.path.abspath(__file__)), drivers_csv),
            os.path.join(os.getcwd(), drivers_csv),
        ]
        loaded = False
        for p in search_paths:
            if os.path.exists(p):
                all_drivers, all_conductors = _load_crew_from_csv(p)
                loaded = True
                break
        if not loaded:
            raise FileNotFoundError(
                f"Could not find '{drivers_csv}'. Searched: {search_paths}"
            )

    if not all_drivers:
        raise ValueError("No drivers found in crew data")
    if not all_conductors:
        raise ValueError("No conductors found in crew data")

    # ── Resolve routes ────────────────────────────────────────────────────
    if not routes:
        routes = _SYNTHETIC_ROUTES

    max_possible = min(len(all_drivers), len(all_conductors), len(routes))
    if n_duties < 1:
        n_duties = max_possible
    n_duties = min(n_duties, max_possible)

    if n_duties == 0:
        raise ValueError(
            f"Not enough crew or routes. "
            f"drivers={len(all_drivers)}, conductors={len(all_conductors)}, "
            f"routes={len(routes)}"
        )

    active_routes = routes[:n_duties]

    # ── Initialise population ──────────────────────────────────────────────
    population: List[Schedule] = [
        _build_chromosome(active_routes, all_drivers, all_conductors)
        for _ in range(population_size)
    ]

    best:         Schedule      = max(population, key=lambda s: s.fitness)
    history:      List[dict]    = []
    no_improve    = 0           # early-stop counter

    # ── Evolution ──────────────────────────────────────────────────────────
    actual_gen = 0
    for gen in range(generations):
        actual_gen = gen + 1
        population.sort(key=lambda s: s.fitness, reverse=True)
        new_pop: List[Schedule] = [p.copy() for p in population[:elite_size]]

        while len(new_pop) < population_size:
            p1 = _tournament_select(population)
            p2 = _tournament_select(population)
            c1, c2 = _crossover(p1, p2, active_routes, n_duties)
            c1 = _mutate(c1, all_drivers, all_conductors, mutation_rate, n_duties)
            c2 = _mutate(c2, all_drivers, all_conductors, mutation_rate, n_duties)
            new_pop.extend([c1, c2])

        population = new_pop[:population_size]
        gen_best   = max(population, key=lambda s: s.fitness)

        if gen_best.fitness > best.fitness:
            best       = gen_best.copy()
            no_improve = 0
        else:
            no_improve += 1

        avg_fit = sum(s.fitness for s in population) / len(population)
        history.append({
            "generation":   actual_gen,
            "best_fitness": round(gen_best.fitness, 4),
            "avg_fitness":  round(avg_fit, 4),
        })

        # ── Early stopping ─────────────────────────────────────────────────
        if no_improve >= patience:
            break   # good enough — stop wasting compute

    # ── Build summary ──────────────────────────────────────────────────────
    driver_duties    = [d for d in best.duties if d.role == "Driver"]
    conductor_duties = [d for d in best.duties if d.role == "Conductor"]
    linked_count     = sum(1 for d in best.duties if d.duty_type == "Linked")
    unlinked_count   = len(best.duties) - linked_count

    covered_routes = (
        {d.route_id for d in driver_duties} &
        {d.route_id for d in conductor_duties}
    )

    shift_breakdown: Dict[str, int] = {}
    for d in driver_duties:
        shift_breakdown[d.shift_type] = shift_breakdown.get(d.shift_type, 0) + 1

    standby_drivers    = sum(1 for s in best.standby if s.role == "Driver")
    standby_conductors = sum(1 for s in best.standby if s.role == "Conductor")

    summary = {
        "total_routes":         n_duties,
        "routes_fully_covered": len(covered_routes),
        "total_duties":         len(best.duties),
        "driver_duties":        len(driver_duties),
        "conductor_duties":     len(conductor_duties),
        "linked_duties":        linked_count,
        "unlinked_duties":      unlinked_count,
        "on_rest_standby":      len(best.standby),
        "standby_drivers":      standby_drivers,
        "standby_conductors":   standby_conductors,
        "shift_breakdown":      shift_breakdown,
        "duty_hours_per_crew":  DUTY_HOURS,
        "rest_hours_per_crew":  REST_HOURS,
        "avg_rest_hours":       REST_HOURS,
        "total_drivers":        len(all_drivers),
        "total_conductors":     len(all_conductors),
        # Dashboard aliases
        "unique_routes":        len(covered_routes),
        "drivers_used":         len(driver_duties),
        "conductors_used":      len(conductor_duties),
        "linked":               linked_count,
        "unlinked":             unlinked_count,
        "generations_run":      actual_gen,   # actual (may be < max due to early stop)
    }

    formatted_duties = []
    for d in best.duties:
        row = d.to_dict()
        row["driver"]     = d.crew_name
        row["route"]      = str(d.route_id)
        row["start_time"] = d.duty_start
        row["end_time"]   = d.duty_end
        row["rest_hours"] = d.rest_after_h
        formatted_duties.append(row)

    return {
        "duties":      formatted_duties,
        "standby":     [s.to_dict() for s in best.standby],
        "fitness":     round(best.fitness, 4),
        "generations": actual_gen,          # actual generations run
        "history":     history,
        "summary":     summary,
    }


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import json, sys, time

    csv_file = sys.argv[1] if len(sys.argv) > 1 else "dtc_driver_data.csv"
    n        = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    print(f"[GA] crew csv  : {csv_file}")
    print(f"[GA] routes    : {n}  →  up to {n * 2} duties\n")

    t0 = time.time()
    result = run_genetic_algorithm(
        drivers_csv     = csv_file,
        n_duties        = n,
        population_size = 20,
        generations     = 40,
        mutation_rate   = 0.10,
        elite_size      = 3,
        patience        = 8,
    )
    elapsed = time.time() - t0

    s = result["summary"]
    print("=" * 62)
    print(f"  Fitness score    : {result['fitness']:.4f}  (0.0 → 1.0)")
    print(f"  Generations run  : {result['generations']} / 40  ({elapsed:.2f}s)")
    print(f"  Total duties     : {s['total_duties']}")
    print(f"  Routes covered   : {s['routes_fully_covered']} / {s['total_routes']}")
    print(f"  Drivers on duty  : {s['drivers_used']}")
    print(f"  Conductors       : {s['conductors_used']}")
    print(f"  Linked           : {s['linked']}    Unlinked: {s['unlinked']}")
    print(f"  On rest/standby  : {s['on_rest_standby']}")
    print(f"  Shift breakdown  : {s['shift_breakdown']}")
    print("=" * 62)

    print("\nSample duties (first 12):")
    for d in result["duties"][:12]:
        print(
            f"  {d['duty_id']:12s}  {d['driver']:25s}  "
            f"Route {d['route']:5s}  {d['shift_type']:6s}  "
            f"{d['start_time']}–{d['end_time']}  "
            f"rest={d['rest_hours']}h  {d['duty_type']}"
        )

    if "--json" in sys.argv:
        out = "schedule_output.json"
        with open(out, "w") as f:
            json.dump(result, f, indent=2)
        print(f"\nFull schedule written to {out}")