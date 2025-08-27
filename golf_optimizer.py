import itertools
import numpy as np
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Golf Club Optimizer (3-Club + Caddie)", layout="centered")

st.title("Golf Club Optimizer")
st.caption("Pick the best 3 clubs for a challenge — or get a full-bag, hole-by-hole plan for everyday rounds.")

# -----------------------------
# Inputs
# -----------------------------
default_clubs = {
    "D": 265, "3w": 250, "dhy": 235, "4": 210, "5": 200, "6": 190,
    "7": 180, "8": 170, "9": 160, "PW": 140, "52": 110, "56": 100, "60": 90
}
st.subheader("Your Clubs (yards)")
st.write("Edit your stock yardages. (Use carry or total — be consistent.)")
club_df = pd.DataFrame({"Club": list(default_clubs.keys()), "Yds": list(default_clubs.values())})
club_df = st.data_editor(club_df, num_rows="dynamic", use_container_width=True)

clubs = {row["Club"]: float(row["Yds"]) for _, row in club_df.iterrows()
         if str(row["Club"]).strip() and row["Yds"]}

st.subheader("Course Yardages")
st.write("Paste hole yardages (yards). One per line or comma-separated.")
default_holes = "\n".join(map(str, [419,521,412,401,181,506,360,168,356]))
holes_text = st.text_area("Holes (yards)", value=default_holes, height=160)
hole_yards = []
for ln in holes_text.replace(",", "\n").splitlines():
    ln = ln.strip()
    if ln:
        try: hole_yards.append(int(ln))
        except: pass

st.divider()

mode = st.radio("Select Mode", ["3-Club Challenge", "Caddie Mode (Everyday Round)"])

# Common tuning
st.markdown("### Tuning & Preferences")
green_radius = st.number_input("Target 'on green' distance (yards)", 5, 30, 10, 1)
w_stroke = st.slider("Stroke cost weight", 0.5, 5.0, 1.0, 0.1)
w_resid  = st.slider("Residual distance weight", 0.0, 0.05, 0.01, 0.005)
w_awk    = st.slider("Awkward partial wedge penalty", 0.0, 1.0, 0.2, 0.05)
max_shots_per_hole = st.slider("Max shots to simulate per hole", 3, 8, 6, 1)

def shot_sequence(distance, bag, green_radius, max_shots=6):
    """
    Greedy sequence: pick the club that minimizes remaining distance each shot.
    Small penalty for flying it long. Returns strokes, residual, and sequence.
    """
    seq = []
    d = float(distance)
    strokes = 0
    for _ in range(max_shots):
        if d <= green_radius:
            break
        best = None
        best_score = 1e9
        for name, yards in bag.items():
            resid = abs(d - yards)
            over_pen = 0.05 * max(0.0, yards - d)  # slight penalty if long
            s = resid + over_pen
            if s < best_score:
                best_score = s
                best = (name, yards, resid, d - yards)
        if best is None: break
        name, yards, resid, remaining = best
        strokes += 1
        seq.append((name, yards, d, remaining))
        d = abs(remaining)
    return strokes, d, seq

def awkward_wedge_penalty(seq):
    """Penalize non-ideal partials (encourages full swings)."""
    pen = 0.0
    for name, yards, before, remaining in seq:
        need = before
        frac = min(yards, need) / max(1.0, yards)
        if 0.35 < frac < 0.9:
            pen += 1.0
    return pen

def score_bag(bag, holes):
    total_score = 0.0
    details = []
    for h, dist in enumerate(holes, start=1):
        strokes, resid, seq = shot_sequence(dist, bag, green_radius, max_shots_per_hole)
        awk = awkward_wedge_penalty(seq)
        hole_score = w_stroke*strokes + w_resid*resid + w_awk*awk
        total_score += hole_score
        details.append((h, dist, strokes, resid, awk, seq, hole_score))
    return total_score, details

if mode == "3-Club Challenge":
    st.markdown("#### 3-Club Setup")
    n_pick = st.slider("How many clubs? (Classic is 3)", 3, 6, 3, 1)
    if st.button("Find Best N-Club Set"):
        if len(hole_yards) == 0 or len(clubs) < n_pick:
            st.error("Please provide hole yardages and at least N clubs.")
        else:
            combos = list(itertools.combinations(clubs.items(), n_pick))
            results = []
            for combo in combos:
                bag = dict(combo)
                score, details = score_bag(bag, hole_yards)
                results.append((score, bag, details))
            results.sort(key=lambda x: x[0])

            st.success(f"Found {len(results)} combinations. Top options below.")
            top_k = results[:5]
            for rank, (score, bag, details) in enumerate(top_k, start=1):
                st.markdown(f"### 🏅 Option {rank}: {', '.join(bag.keys())} — Score: **{score:.2f}**")
                rows = []
                for (h, dist, strokes, resid, awk, seq, hole_score) in details:
                    plan_str = " → ".join([f"{name} ({int(y)})" for (name,y,_,_) in seq]) if seq else "-"
                    rows.append([h, dist, strokes, f"{resid:.1f}", int(awk), plan_str, f"{hole_score:.2f}"])
                df = pd.DataFrame(rows, columns=["Hole","Yds","Strokes","Residual","Awk","Plan","Hole Score"])
                st.dataframe(df, use_container_width=True)

            best_score, best_bag, best_details = top_k[0]
            export_rows = []
            for (h, dist, strokes, resid, awk, seq, hole_score) in best_details:
                plan_str = " → ".join([f"{name}({int(y)})" for (name,y,_,_) in seq]) if seq else "-"
                export_rows.append([h, dist, strokes, resid, awk, plan_str, hole_score])
            export_df = pd.DataFrame(export_rows, columns=["Hole","Yardage","Strokes","Residual","Awkwardness","Plan","HoleScore"])
            st.download_button("⬇️ Download Best Option (CSV)", export_df.to_csv(index=False),
                               file_name="best_3club_option.csv", mime="text/csv")

else:
    st.markdown("#### Caddie Mode (Full Bag)")
    st.write("Generates a lowest-cost plan per hole using **all** your clubs.")
    if st.button("Generate Caddie Plan"):
        if len(hole_yards) == 0 or len(clubs) < 2:
            st.error("Please provide hole yardages and at least a couple of clubs.")
        else:
            bag = clubs
            score, details = score_bag(bag, hole_yards)
            st.success(f"Full-bag plan generated. Total score: **{score:.2f}** (lower is better)")
            rows = []
            for (h, dist, strokes, resid, awk, seq, hole_score) in details:
                plan_str = " → ".join([f"{name} ({int(y)})" for (name,y,_,_) in seq]) if seq else "-"
                rows.append([h, dist, strokes, f"{resid:.1f}", int(awk), plan_str, f"{hole_score:.2f}"])
            df = pd.DataFrame(rows, columns=["Hole","Yds","Strokes","Residual","Awk","Plan","Hole Score"])
            st.dataframe(df, use_container_width=True)

            # Par-3 tee suggestions
            par3_suggestions = []
            for (h, dist, _, _, _, _, _) in details:
                best = min(bag.items(), key=lambda kv: abs(dist - kv[1]))
                par3_suggestions.append((h, dist, best[0], int(best[1])))
            par3_df = pd.DataFrame(par3_suggestions, columns=["Hole","Yds","Suggested Tee Club","Club Yds"])
            st.markdown("##### Par-3 Tee Suggestions")
            st.dataframe(par3_df, use_container_width=True)

            st.download_button("⬇️ Download Caddie Plan (CSV)", df.to_csv(index=False),
                               file_name="caddie_plan.csv", mime="text/csv")

st.info("Tip: Increase 'Awkward partial wedge penalty' to bias the plan toward full swings. Increase 'Residual' weight to prioritize leaving shorter next shots.")
