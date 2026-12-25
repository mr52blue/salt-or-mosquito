# Salt or mosquito

An order-taking agent for a small Vietnamese grocery shop, traced with [Sentry Agent Tracing](https://docs.sentry.io/). "Muối" is salt, "muỗi" is mosquito, and many people type both as "muoi".

- Replay the recorded orders: https://mr52blue.github.io/salt-or-mosquito/
- `agent.py`: the agent loop, the Sentry spans and the fixes
- `shop.py`: catalog, search functions and the test orders (30 used while tuning, 10 written afterwards)
- `experiment.py`: runs orders and writes one JSON line per run
- `report.py`: summary table
- `build_demo.py`: builds `docs/data.js` for the replay page
- `runs/`: every recorded run used in the write-up

## Run it

Start any OpenAI-compatible server with a tool-calling model. The recorded runs used Qwen3 4B Instruct 2507 (Q4_K_M) on llama.cpp:

```
llama-server -m model.gguf --port 8090 -c 12288 -np 2 --jinja
```

Then:

```
pip install "sentry-sdk>=3.1"
export SENTRY_DSN=...            # optional: without it nothing is sent
python3 experiment.py no_accents,accents folded,fixed all out.jsonl
python3 report.py out.jsonl
```

Agent variants: `folded` (before), `search_fix` (better search only), `stop_only` (one tool call per generation), `fixed` (all fixes). `LLM_URL` changes the server address.

Built with Claude. MIT licence.
