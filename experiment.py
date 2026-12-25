import concurrent.futures as cf, json, os, sys
import sentry_sdk
import agent, shop

SEARCH = {"folded": shop.search_v1, "stop_only": shop.search_v1, "exact": shop.search_exact}
if hasattr(shop, "search_fixed"):
    SEARCH["search_fix"] = SEARCH["fixed"] = shop.search_fixed


def main(styles, searches, orders, out, workers=2):
    dsn = os.environ.get("SENTRY_DSN")
    if dsn:
        sentry_sdk.init(dsn=dsn, traces_sample_rate=1.0, data_collection={"gen_ai": {"inputs": True, "outputs": True}})
    done = {(r["order_no"], r["style"], r["search"]) for r in map(json.loads, open(out))} if os.path.exists(out) else set()
    jobs = [(o, st, SEARCH[s], s) for s in searches for st in styles for o in orders if (o, st, s) not in done]
    with open(out, "a") as f, cf.ThreadPoolExecutor(workers) as ex:
        for r in ex.map(lambda j: agent.run(*j), jobs):
            f.write(json.dumps(r, ensure_ascii=False) + "\n"); f.flush()
            print(r["search"], r["style"], r["order_no"], r["verdict"], "llm", r["llm"], "in", r["in"], "out", r["out"], "asked", r["asked"], r["sec"], "s", flush=True)
    sentry_sdk.flush(20)


if __name__ == "__main__":
    a = sys.argv
    main(a[1].split(","), a[2].split(","), [int(x) for x in a[3].split(",")] if len(a) > 3 and a[3] != "all" else range(len(shop.ORDERS)), a[4] if len(a) > 4 else "runs.jsonl")
