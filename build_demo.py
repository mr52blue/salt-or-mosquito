"""runs/r1.jsonl runs/r2.jsonl -> docs/data.js for the replay page. Replays show round 1; the table covers every arm."""
import json, statistics as st
import shop
EN = ["2 bags of salt", "1 box of mosquito coils", "1 bag of pickled mustard greens", "3 coconuts", "2 pineapples", "1 chicken", "4 gas canisters",
      "1 bag of tamarind", "2 bags of sesame", "1 bottle of oil", "2 bags of mung beans", "1 box of strawberries", "2 packs of mackerel", "1 pack of aubergine",
      "3 packs of rice noodles", "1 bag of sugar", "2 trays of eggs", "6 cartons of milk", "1 bag of garlic", "1 bag of rice",
      "any salt left? 5 bags", "so many mosquitoes at home, 2 boxes of coils", "4 coconuts", "1 pineapple for soup", "2 chickens for an offering", "out of gas, 3 cans",
      "2 boxes of strawberries for the kid", "3 bags of beans for sweet soup", "2 bags of ST25 rice", "4 bags of garlic"]
GLOSS = {i: g for i, _, _, g in shop.CATALOG}
TR = json.load(open("translations.json"))
rounds = [[json.loads(l) for l in open(f)] for f in ("runs/r1.jsonl", "runs/r2.jsonl")]
runs = []
for r in rounds[0]:
    if r["search"] not in ("folded", "fixed"):
        continue
    runs.append({k: r[k] for k in ("order_no", "typed", "style", "search", "verdict", "asked", "spans")} | {
        "text": shop.ORDERS[r["order_no"]][0], "english": EN[r["order_no"]],
        "chat": [[w, t, TR.get(t.strip(), "")] for w, t in r["chat"]],
        "wanted": ", ".join(f"{n} x {GLOSS[p]}" for p, n in r["want"].items()),
        "placed": ", ".join(f"{n} x {GLOSS[p]}" for p, n in r["placed"].items()) or "nothing"})
ARMS = [("no_accents", "folded", "No accents: before"), ("no_accents", "search_fix", "No accents: better search only"), ("no_accents", "stop_only", "No accents: one call at a time only"),
        ("no_accents", "fixed", "No accents: better search + all fixes"), ("accents", "folded", "With accents: before"), ("accents", "fixed", "With accents: better search + all fixes")]
table = []
for style, search, label in ARMS:
    qs = [[r for r in rd if (r["style"], r["search"]) == (style, search)] for rd in rounds]
    q = qs[0] + qs[1]
    extra = ", ".join(str(sum(max(0, sum(r["placed"].values()) - sum(r["want"].values())) for r in x)) for x in qs if x)
    table.append([label, ", ".join(f"{sum(r['verdict'] == 'right' for r in x)}/{len(x)}" for x in qs if x), extra, round(st.mean(r["in"] + r["out"] for r in q)), round(st.median(r["sec"] for r in q))])
open("docs/data.js", "w").write("const RUNS=" + json.dumps(runs, ensure_ascii=False) + ";\nconst TABLE=" + json.dumps(table) + "\n")
print(len(runs), "runs"); print(*table, sep="\n")
