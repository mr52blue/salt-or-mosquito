import collections, json, statistics as st, sys
R = [json.loads(l) for f in sys.argv[1:] for l in open(f)]
g = collections.defaultdict(list)
for r in R: g[(r["search"], r["style"], "collide" if r["collides"] else "control")].append(r)
print("search  typing      words    n  right  verdicts | questions | multi-order | llm calls | tokens in/out (mean) | sec (median)")
for k, v in g.items():
    c = collections.Counter(r["verdict"] for r in v)
    mo = sum(sum(t[0] == "place_order" and isinstance(t[2], dict) and t[2].get("status") == "ok" for t in r["tools"]) > 1 for r in v)
    print(f"{k[0]:7} {k[1]:11} {k[2]:8} {len(v):2}  {c['right']:2}  {dict(c)} | {sum(r['asked'] for r in v)} | {mo} | {st.mean(r['llm'] for r in v):.1f} | {st.mean(r['in'] for r in v):.0f}/{st.mean(r['out'] for r in v):.0f} | {st.median(r['sec'] for r in v):.0f}")
