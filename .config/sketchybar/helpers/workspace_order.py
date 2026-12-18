#!/usr/bin/env python3
"""Print AeroSpace windows grouped per workspace in workspace-tree order.

`aerospace list-windows` sorts windows by app name/title, but the sketchybar
workspace labels want the AeroSpace tree DFS order (left-to-right /
top-to-bottom, the order `focus --dfs-next` walks).

AeroSpace parks windows of hidden workspaces in a screen corner, so their real
frames are only observable while their workspace is visible. This helper:

* reconstructs the exact order of visible workspaces from their window frames
  and layout metadata (tile geometry, accordion padding roles),
* remembers the last known order per workspace in a small state file, and
  appends newly moved windows for hidden workspaces (AeroSpace appends moved
  windows at the end of the workspace container),
* is run with `--seed` by the reload script (before sketchybar starts) to visit
  any hidden workspace whose windows are not in the cache yet and record its
  order once.

Output (default mode): JSON array of {"workspace", "app-name"} entries, in the
same shape sketchybar previously got from `aerospace list-windows --json`.
"""

import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter

AEROSPACE = (
    os.environ.get("AEROSPACE")
    or shutil.which("aerospace")
    or "/opt/homebrew/bin/aerospace"
)
CONFIG = os.path.expanduser("~/.aerospace.toml")
CACHE_FILE = os.path.expanduser("~/.local/state/sketchybar/workspace_order.json")
FRAMES_JS = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "window_frames.js"
)

TILING_LAYOUTS = {"h_tiles", "v_tiles", "h_accordion", "v_accordion"}


def aerospace(args, env=None, timeout=4):
    try:
        proc = subprocess.run(
            [AEROSPACE] + args,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def query_windows():
    out = aerospace(
        [
            "list-windows",
            "--all",
            "--format",
            "%{workspace} %{window-id} %{app-name} %{window-title} "
            "%{window-layout} %{workspace-root-container-layout} "
            "%{workspace-is-visible}",
            "--json",
        ]
    )
    if not out:
        return []
    try:
        raw = json.loads(out)
    except json.JSONDecodeError:
        return []
    windows = []
    for entry in raw:
        ws = entry.get("workspace")
        if not ws:
            continue
        windows.append(
            {
                "ws": ws,
                "id": int(entry["window-id"]),
                "app": entry.get("app-name") or "",
                "title": entry.get("window-title") or "",
                "layout": entry.get("window-layout") or "",
                "root_layout": entry.get("workspace-root-container-layout") or "",
                "visible": bool(entry.get("workspace-is-visible")),
            }
        )
    return windows


def query_focused():
    ws = aerospace(["list-workspaces", "--focused"])
    win = aerospace(["list-windows", "--focused", "--format", "%{window-id}"])
    ws = ws.strip() if ws else None
    try:
        win = int(win.strip()) if win else None
    except ValueError:
        win = None
    return ws, win


def query_most_recent(ws):
    env = os.environ.copy()
    env["AEROSPACE_WORKSPACE"] = ws
    out = aerospace(["echo", "--", "%{window-id}"], env=env)
    if not out:
        return None
    try:
        return int(out.strip())
    except ValueError:
        return None


def query_frames(ids):
    ids = [str(i) for i in ids]
    if not ids:
        return {}
    try:
        proc = subprocess.run(
            ["osascript", "-l", "JavaScript", FRAMES_JS] + ids,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {}
    if proc.returncode != 0:
        return {}
    try:
        raw = json.loads(proc.stdout)
    except json.JSONDecodeError:
        return {}
    frames = {}
    for key, value in raw.items():
        if isinstance(value, list) and len(value) == 4:
            frames[int(key)] = [float(v) for v in value]
    return frames


def accordion_padding():
    try:
        with open(CONFIG) as f:
            text = f.read()
    except OSError:
        return 0
    match = re.search(r"(?m)^\s*accordion-padding\s*=\s*(\d+)", text)
    return int(match.group(1)) if match else 0


def kind_of(window):
    layout = window["layout"]
    if layout == "floating":
        return "floating"
    if layout in TILING_LAYOUTS:
        return "tiling"
    return "other"


def center(frame, axis):
    return frame[axis] + frame[axis + 2] / 2.0


def _accordion_role(m, i, n):
    if n == 1:
        return "single"
    if i == 0:
        return "first"
    if i == n - 1:
        return "last"
    if i == m - 1:
        return "before_prev"
    if i == m + 1:
        return "after_next"
    return "middle"


def order_flat_accordion(windows, frames, mru_id, padding, orientation, prefer):
    if padding <= 0:
        return None
    axis = 0 if orientation == "h" else 1
    n = len(windows)
    c_min = min(frames[w["id"]][axis] for w in windows)
    c_max = max(frames[w["id"]][axis] + frames[w["id"]][axis + 2] for w in windows)
    tol = 2.0

    def role_for_frame(window):
        frame = frames[window["id"]]
        l = frame[axis] - c_min
        r = c_max - (frame[axis] + frame[axis + 2])
        expected = {
            "single": (0, 0),
            "first": (0, padding),
            "last": (padding, 0),
            "before_prev": (0, 2 * padding),
            "after_next": (2 * padding, 0),
            "middle": (padding, padding),
        }
        for name, (el, er) in expected.items():
            if abs(l - el) <= tol and abs(r - er) <= tol:
                return name
        return None

    observed = {}
    for window in windows:
        role = role_for_frame(window)
        if role is None:
            return None
        observed[window["id"]] = role

    by_id = {w["id"]: w for w in windows}
    observed_counts = Counter(observed.values())
    best = None
    best_score = None

    for m in range(n):
        expected_roles = [_accordion_role(m, i, n) for i in range(n)]
        if Counter(expected_roles) != observed_counts:
            continue
        if mru_id in observed:
            if observed[mru_id] != expected_roles[m]:
                continue
        slots = [None] * n
        used = set()
        if mru_id in observed:
            slots[m] = mru_id
            used.add(mru_id)
        by_role = {}
        for window in windows:
            if window["id"] not in used:
                by_role.setdefault(observed[window["id"]], []).append(window["id"])
        ok = True
        for role in set(expected_roles):
            role_slots = [
                i for i in range(n) if slots[i] is None and expected_roles[i] == role
            ]
            candidates = by_role.get(role, [])
            if len(role_slots) != len(candidates):
                ok = False
                break
            candidates.sort(
                key=lambda wid: (
                    prefer.get(wid, len(prefer) + by_id[wid]["id"]),
                    by_id[wid]["id"],
                )
            )
            for slot, wid in zip(role_slots, candidates):
                slots[slot] = wid
        if not ok or any(s is None for s in slots):
            continue
        # Rank ambiguous m candidates by how well they preserve prior order.
        rank = {wid: idx for idx, wid in enumerate(prefer)}
        score = 0
        for a, b in zip(slots, slots[1:]):
            if a in rank and b in rank and rank[a] > rank[b]:
                score += 1
        if best_score is None or score < best_score:
            best_score = score
            best = [by_id[wid] for wid in slots]
    return best


def order_tiling(windows, frames, mru_id, padding, prefer):
    n = len(windows)
    if n <= 1:
        return list(windows)
    if any(w["id"] not in frames for w in windows):
        return None
    layouts = {w["layout"] for w in windows}
    root_layout = windows[0]["root_layout"]
    if len(layouts) == 1:
        layout = next(iter(layouts))
        if layout == root_layout and layout.endswith("_accordion"):
            result = order_flat_accordion(
                windows, frames, mru_id, padding, layout[0], prefer
            )
            if result is not None:
                return result
        if layout == root_layout and layout.endswith("_tiles"):
            axis = 0 if layout[0] == "h" else 1
            other = 1 - axis
            return sorted(
                windows,
                key=lambda w: (frames[w["id"]][axis], frames[w["id"]][other]),
            )
    # Nested or mixed containers: approximate DFS with a lexicographic
    # projection along the root container's orientation.
    axis = 0 if root_layout.startswith("h") else 1
    other = 1 - axis
    return sorted(
        windows,
        key=lambda w: (center(frames[w["id"]], axis), center(frames[w["id"]], other)),
    )


def compute_visible_order(wins, frames, mru_id, padding, prefer):
    tiling = []
    floating = []
    other = []
    for window in wins:
        kind = kind_of(window)
        if kind == "tiling":
            tiling.append(window)
        elif kind == "floating":
            floating.append(window)
        else:
            other.append(window)

    tiling_order = order_tiling(tiling, frames, mru_id, padding, prefer)
    if tiling_order is None:
        return None

    if floating and all(w["id"] in frames for w in floating):
        floating_order = sorted(
            floating, key=lambda w: (frames[w["id"]][0], frames[w["id"]][1])
        )
    else:
        floating_order = floating
    return tiling_order + floating_order + other


def visible_order_with_retry(wins, frames, mru_id, padding, prefer):
    order = compute_visible_order(wins, frames, mru_id, padding, prefer)
    if order is None:
        # A workspace switch may still be laying out its frames.
        time.sleep(0.08)
        retry_frames = query_frames([w["id"] for w in wins])
        if retry_frames:
            order = compute_visible_order(wins, retry_frames, mru_id, padding, prefer)
    return order


def entry(window):
    return {"id": window["id"], "app": window["app"], "title": window["title"]}


def reconcile_hidden(wins, cached_order):
    if not cached_order:
        return list(wins), False
    cached_ids = {e["id"] for e in cached_order}
    current_by_id = {w["id"]: w for w in wins}
    if not (cached_ids & current_by_id.keys()):
        # Window ids were recreated (eg app restart / reboot): try to reuse the
        # cached order by matching app and title, then plain app name.
        used = set()
        ordered = []
        for item in cached_order:
            match = next(
                (
                    w
                    for w in wins
                    if w["id"] not in used
                    and w["app"] == item["app"]
                    and w["title"] == item["title"]
                ),
                None,
            )
            if match is None:
                match = next(
                    (
                        w
                        for w in wins
                        if w["id"] not in used and w["app"] == item["app"]
                    ),
                    None,
                )
            if match is not None:
                used.add(match["id"])
                ordered.append(match)
        ordered.extend(w for w in wins if w["id"] not in used)
        return ordered, False

    groups = {"tiling": [], "floating": [], "other": []}
    seen = set()
    for item in cached_order:
        window = current_by_id.get(item["id"])
        if window is not None:
            groups[kind_of(window)].append(window)
            seen.add(window["id"])
    for window in wins:
        if window["id"] not in seen:
            groups[kind_of(window)].append(window)
    return groups["tiling"] + groups["floating"] + groups["other"], True


def load_cache():
    try:
        with open(CACHE_FILE) as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}
    workspaces = data.get("workspaces") if isinstance(data, dict) else None
    return workspaces if isinstance(workspaces, dict) else {}


def save_cache(workspaces):
    directory = os.path.dirname(CACHE_FILE)
    try:
        os.makedirs(directory, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".workspace_order.", dir=directory)
        with os.fdopen(fd, "w") as f:
            json.dump({"version": 1, "workspaces": workspaces}, f)
        os.replace(tmp, CACHE_FILE)
    except OSError:
        pass


def grouped(windows):
    result = {}
    for window in windows:
        result.setdefault(window["ws"], []).append(window)
    return result


def normal_run():
    windows = query_windows()
    if not windows:
        return []
    wins_by_ws = grouped(windows)
    visible = {w["ws"] for w in windows if w["visible"]}
    need_frames = any(
        len(wins) > 1 for ws, wins in wins_by_ws.items() if ws in visible
    )
    frames = (
        query_frames([w["id"] for w in windows]) if need_frames else {}
    )
    padding = accordion_padding()
    cached_ws = load_cache()
    updated = {}

    for ws, wins in wins_by_ws.items():
        cached = cached_ws.get(ws) or {}
        cached_order = cached.get("order") or []
        prefer = {e["id"]: i for i, e in enumerate(cached_order)}
        order = None
        exact = bool(cached.get("exact"))
        if len(wins) <= 1:
            order = list(wins)
            exact = True
        elif ws in visible:
            mru_id = query_most_recent(ws)
            order = visible_order_with_retry(wins, frames, mru_id, padding, prefer)
            if order is not None:
                exact = True
        if order is None:
            order, keep_exact = reconcile_hidden(wins, cached_order)
            exact = exact and keep_exact
        updated[ws] = {"exact": exact, "order": [entry(w) for w in order]}

    if updated != cached_ws:
        save_cache(updated)

    output = []
    for ws in sorted(updated):
        for item in updated[ws]["order"]:
            output.append({"workspace": ws, "app-name": item["app"]})
    return output


def seed_run():
    """Run before sketchybar starts: record exact order for hidden workspaces."""
    windows = query_windows()
    if not windows:
        return
    wins_by_ws = grouped(windows)
    visible = {w["ws"] for w in windows if w["visible"]}
    need_frames = any(
        len(wins) > 1 for ws, wins in wins_by_ws.items() if ws in visible
    )
    frames = (
        query_frames([w["id"] for w in windows]) if need_frames else {}
    )
    padding = accordion_padding()
    cached_ws = load_cache()
    updated = {}
    needs_switch = []

    for ws, wins in wins_by_ws.items():
        cached = cached_ws.get(ws) or {}
        cached_order = cached.get("order") or []
        prefer = {e["id"]: i for i, e in enumerate(cached_order)}
        order = None
        exact = bool(cached.get("exact"))
        if len(wins) <= 1:
            order = list(wins)
            exact = True
        elif ws in visible:
            mru_id = query_most_recent(ws)
            order = visible_order_with_retry(wins, frames, mru_id, padding, prefer)
            if order is not None:
                exact = True
        if order is None:
            cached_ids = {e["id"] for e in cached_order}
            current_ids = {w["id"] for w in wins}
            if (
                ws not in visible
                and len(wins) > 1
                and not (cached.get("exact") and current_ids <= cached_ids)
            ):
                needs_switch.append(ws)
            order, keep_exact = reconcile_hidden(wins, cached_order)
            exact = exact and keep_exact
        updated[ws] = {"exact": exact, "order": [entry(w) for w in order]}

    if needs_switch:
        orig_ws, orig_win = query_focused()
        try:
            for ws in needs_switch:
                wins = wins_by_ws[ws]
                if aerospace(["workspace", ws]) is None:
                    continue
                time.sleep(0.02)
                frames = query_frames([w["id"] for w in wins])
                mru_id = query_most_recent(ws)
                cached_order = (updated.get(ws) or {}).get("order") or []
                prefer = {e["id"]: i for i, e in enumerate(cached_order)}
                order = visible_order_with_retry(wins, frames, mru_id, padding, prefer)
                if order is not None:
                    updated[ws] = {"exact": True, "order": [entry(w) for w in order]}
        finally:
            if orig_ws:
                aerospace(["workspace", orig_ws])
            if orig_win:
                aerospace(["focus", "--window-id", str(orig_win)])

    save_cache(updated)


def main(argv):
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        lock = open(CACHE_FILE + ".lock", "w")
        fcntl.flock(lock, fcntl.LOCK_EX)
    except OSError:
        lock = None
    try:
        if "--seed" in argv:
            seed_run()
            return 0
        try:
            output = normal_run()
        except Exception:
            output = []
        print(json.dumps(output))
        return 0
    finally:
        if lock is not None:
            fcntl.flock(lock, fcntl.LOCK_UN)
            lock.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
