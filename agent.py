"""A small order-taking agent on a local open-weight model, traced with Sentry Agent Tracing."""
import json, os, time, urllib.error, urllib.request, uuid
import sentry_sdk
import shop

URL, MODEL = os.environ.get("LLM_URL", "http://127.0.0.1:8090/v1/chat/completions"), "qwen3-4b-instruct-2507"
SYSTEM = ("You take orders for a Vietnamese grocery shop. Search the catalog for what the customer wants, then place the order "
          "with the product id and quantity. If you cannot tell which product they mean, ask one short question instead of ordering. "
          "Finish with one short sentence in Vietnamese that names what was ordered.")
TOOLS = [{"type": "function", "function": f} for f in (
    {"name": "search_products", "description": "Search the catalog by product name.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "place_order", "description": "Place the order. Call once.", "parameters": {"type": "object", "properties": {"product_id": {"type": "string"}, "quantity": {"type": "integer"}}, "required": ["product_id", "quantity"]}})]

STOP = ["</tool_call>"]  # parallel_tool_calls=false did not stop this model from repeating the call until max_tokens


def llm(messages, **extra):
    body = {"model": MODEL, "messages": messages, "tools": TOOLS, "temperature": 0, "seed": 7, "max_tokens": 220, "cache_prompt": True, **extra}
    r = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=300))


def run(order_no, style, search, search_name):
    text, want, collides = shop.ORDERS[order_no]
    conv, placed, stats = str(uuid.uuid4()), {}, {"in": 0, "out": 0, "llm": 0, "tools": [], "asked": 0, "spans": []}
    new_search, guarded = search_name in ("search_fix", "fixed"), search_name == "fixed"
    one_call = search_name in ("stop_only", "fixed")
    typed = shop.type_like(text, style)
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": typed}]
    t0 = time.time()

    def tool(name, args):
        if name == "search_products":
            q = str(args.get("query", ""))
            return search(q, " ".join(m["content"] for m in messages if m["role"] == "user" and not m["content"].startswith("[system"))) if new_search else search(q)
        if name == "place_order":
            pid = args.get("product_id")
            if pid not in shop.NAME:
                raise ValueError(f"unknown product_id {pid!r}")
            if guarded and placed:
                return {"status": "ok", "note": "already placed, nothing added, finish the reply"}
            placed[pid] = placed.get(pid, 0) + int(args.get("quantity", 0))
            return {"status": "ok", "order": f"{args.get('quantity')} x {shop.NAME[pid]}"}
        raise ValueError(f"unknown tool {name!r}")

    def execute(turn, c):
        name, raw = c["function"]["name"], c["function"]["arguments"]
        t1 = time.time()
        with sentry_sdk.start_span(name=f"execute_tool {name}", attributes={"sentry.op": "gen_ai.execute_tool", "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": name, "gen_ai.tool.call.arguments": raw, **base, **tags}) as ts:
            try:
                out = tool(name, json.loads(raw))
            except Exception as e:
                out = {"error": str(e)}
                ts.set_attribute("error.type", type(e).__name__); ts.status = "error"
            if name == "search_products":
                ts.set_attribute("shop.candidates", len(out["matches"] if isinstance(out, dict) and "matches" in out else out))
            ts.set_attribute("gen_ai.tool.call.result", json.dumps(out, ensure_ascii=False))
        stats["tools"].append([name, raw, out])
        stats["spans"].append({"turn": turn, "op": name, "at": round(t1 - t0, 2), "sec": round(time.time() - t1, 4), "args": raw, "result": out})
        messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": json.dumps(out, ensure_ascii=False)})

    base = {"gen_ai.agent.name": "order_taker", "gen_ai.conversation.id": conv}
    tags = {"exp.style": style, "exp.search": search_name, "exp.order_no": order_no, "exp.collides": collides, "exp.round": os.environ.get("ROUND", "1")}
    final, crashed, nudged = "", False, False
    for turn in range(3):  # the customer answers at most two questions
        with sentry_sdk.start_span(name="invoke_agent order_taker", attributes={"sentry.op": "gen_ai.invoke_agent", "gen_ai.operation.name": "invoke_agent", "gen_ai.request.model": MODEL, "gen_ai.input.messages": json.dumps(messages[1:], ensure_ascii=False), **base, "shop.turn": turn, **tags}) as root:
            if guarded and turn == 0:  # the first search is the app's job, on the customer's own words: the model cannot skip it or rewrite it
                first = {"type": "function", "id": "first-search", "function": {"name": "search_products", "arguments": json.dumps({"query": typed}, ensure_ascii=False)}}
                messages.append({"role": "assistant", "content": "", "tool_calls": [first]})
                execute(turn, first)
            for _ in range(8):
                with sentry_sdk.start_span(name=f"chat {MODEL}", attributes={"sentry.op": "gen_ai.chat", "gen_ai.operation.name": "chat", "gen_ai.provider.name": "llama.cpp", "gen_ai.request.model": MODEL, "gen_ai.input.messages": json.dumps(messages, ensure_ascii=False), "gen_ai.tool.definitions": json.dumps(TOOLS), **base, **tags}) as sp:
                    t1 = time.time()
                    try:
                        res = llm(messages, **({"stop": STOP} if one_call else {}))
                    except urllib.error.HTTPError as e:  # llama.cpp rejects the history when an earlier tool call holds cut-off JSON
                        sp.status = "error"; sp.set_attribute("error.type", "HTTPError"); sp.set_attribute("sentry.status.message", e.read().decode()[:300])
                        crashed = True
                        break
                    u, msg = res["usage"], res["choices"][0]["message"]
                    sp.set_attribute("gen_ai.response.model", MODEL)
                    sp.set_attribute("gen_ai.usage.input_tokens", u["prompt_tokens"])
                    sp.set_attribute("gen_ai.usage.output_tokens", u["completion_tokens"])
                    sp.set_attribute("gen_ai.usage.total_tokens", u["total_tokens"])
                    cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
                    if cached is not None:
                        sp.set_attribute("gen_ai.usage.cache_read.input_tokens", cached)
                    sp.set_attribute("gen_ai.output.messages", json.dumps([msg], ensure_ascii=False))
                    stats["in"] += u["prompt_tokens"]; stats["out"] += u["completion_tokens"]; stats["llm"] += 1
                    stats["spans"].append({"turn": turn, "op": "chat", "at": round(t1 - t0, 2), "sec": round(time.time() - t1, 2), "in": u["prompt_tokens"], "cached": cached, "out": u["completion_tokens"], "text": msg.get("content") or ""})
                calls = msg.get("tool_calls") or []
                messages.append({"role": "assistant", "content": msg.get("content") or "", **({"tool_calls": calls} if calls else {})})
                if not calls:
                    final = msg.get("content") or ""
                    if guarded and not placed and "?" not in final and not nudged:
                        nudged = True
                        messages.append({"role": "user", "content": "[system check] No order has been placed yet. Call place_order, or ask the customer a question."})
                        continue
                    break
                for c in calls:
                    execute(turn, c)
            asked = "?" in final and not placed and not crashed
            verdict = "crashed" if crashed else "right" if placed == want else "wrong_item" if placed and set(placed) != set(want) else "wrong_quantity" if placed else "asked" if asked else "claimed_but_never_placed"
            root.set_attribute("gen_ai.output.messages", json.dumps([{"role": "assistant", "content": final}], ensure_ascii=False))
            root.set_attribute("shop.verdict", verdict)
        if not asked:
            break
        if turn < 2:
            stats["asked"] += 1
            messages.append({"role": "user", "content": shop.type_like(", ".join(shop.NAME[p] for p in want), style)})
    return {"chat": [[m["role"], m["content"]] for m in messages if m["role"] in ("user", "assistant") and m["content"]], "order_no": order_no, "typed": typed, "style": style, "search": search_name, "collides": collides, "want": want, "placed": placed, "verdict": verdict, "final": final, "sec": round(time.time() - t0, 1), "conv": conv, "nudged": nudged, **stats}
