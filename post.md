---
title: "I blamed the accents. The trace showed one model call ordering 20 bags of salt."
published: false
tags: devchallenge, sentrychallenge, ai, python
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

*AI disclosure: I directed this project and Claude (Anthropic's AI) wrote the code, ran the experiments and drafted this post. The agent under test is a different, much smaller model.*

## What I Built

A customer asked my shop agent for 5 bags of salt. It ordered 20, then crashed.

The agent takes orders for a small Vietnamese grocery shop. It runs on an open-weight model, Qwen3 4B Instruct, with llama.cpp on four CPU cores. It has two tools: `search_products` and `place_order`.

I had expected a different bug. Vietnamese customers often skip accents when they type on a phone, and accents carry meaning:

| Typed | Could mean |
| --- | --- |
| muoi | muối (salt) or muỗi (mosquito) |
| dua | dừa (coconut), dứa (pineapple) or dưa (pickled greens) |
| ca | cá (fish) or cà (aubergine) |

So the test was 30 orders, typed with and without accents, and I waited for the agent to sell somebody mosquito coils instead of salt. In 60 unaccented runs of the first version, a mix-up like that happened once: a coconut instead of a pineapple. Something else did far more damage.

## Demo

**[Replay the first round of orders](https://mr52blue.github.io/salt-or-mosquito/)**. Pick an order, switch the accents and the fixes on or off, and step through the model calls and tool calls. The agent's Vietnamese replies are translated. No login needed.

## Code

{% github mr52blue/salt-or-mosquito %}

## How I Traced My Agent with Sentry

There is no framework here, so the spans are opened by hand with the Python SDK:

- `gen_ai.invoke_agent` for each customer message
- `gen_ai.chat` for each model call, with input, output and cached tokens
- `gen_ai.execute_tool` for each tool call, with arguments and result

Two attributes mattered most:

```python
"gen_ai.conversation.id": conv,   # one id for the whole order, so the follow-up answer lands in the same conversation
"shop.verdict": verdict,          # order book compared with what the customer wanted
```

The first one turns on Sentry's Conversations view. The second matters because the model's own "ordered!" can't be trusted.

## What the Traces Showed

### 1. One model call, 20 bags of salt

A customer asks "con muoi khong em, lay chi 5 goi" (any salt left? 5 bags). The agent asks salt or mosquitoes, which is the right question. The customer answers salt. Then this happens:

![Sentry conversation timeline: one 1.04 minute model call with 220 output tokens, followed by five place_order calls, the last one failed](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/salt-timeline.png)

If you only counted tool calls, this would look like an agent loop. The timeline shows one model call: a single `chat` span of 1.04 minutes with 220 output tokens, and then all five `place_order` spans. The model wrote the same tool call again and again inside one generation until it hit `max_tokens`. My code ran each copy: four orders of 5 bags, then one piece of cut-off JSON that crashed the run.

220 was my token limit, so I searched Sentry for every model call that hit it in the first version of the agent (`folded` in my tags):

![Sentry span search for exp.search folded and 220 output tokens: 11 matches of 3.1K spans](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/token-limit-search.png)

11 matches in 3.1K spans, and **all 11 were repeated tool calls**. A normal `place_order` call takes about 28 tokens and 7 seconds. These took about 50 seconds each.

### 2. "Ordered!" with zero errors

![Sentry transcript: the agent says it has ordered noodles and then aubergine, but the only tool calls are searches](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/aubergine-transcript.png)

The customer wants aubergine (cà). The agent says "Đã đặt hàng" (ordered) twice, first for noodles, then for aubergine. The Tools line lists only `search_products`. Nothing was ordered, and the error count is 0, because nothing failed.

Look at the title too. Sentry generated "Fish package order" for this conversation. It seems to have read "ca" as cá, fish.

### 3. It asked questions before looking anything up

In half of the unaccented orders (15 of 30), the first turn had no `search_products` span at all. The agent just asked which product the customer meant, and offered things the shop doesn't sell. A customer who wanted garlic was asked whether they meant "4 packs of shrimp" or "4 packs of beans".

### My first fix made it worse

I had already written the fix for the bug I expected: a smarter search that notices ambiguous words and tells the agent to ask. On its own it took the agent from 24 right orders of 30 down to 16, and the salt order grew from 20 bags to 30.

The better search did not make the agent ask much more often: it asked in 27 of 30 orders instead of 26. What changed was the turn *after* the customer answered. Now 10 runs of 30 repeated `place_order` there, instead of 2. I don't know why the new search results make this model repeat more, and I ran this version only once. But every repeat I recorded came right after a customer's answer, so that is where I looked.

### What fixed it

1. **One tool call per generation.** The request now stops at `</tool_call>`. I tried `parallel_tool_calls: false` first (outside the recorded runs), and on this model and server it changed nothing. On its own the stop removes the extra units, but not the missing orders.
2. **The app runs the first search**, using the customer's own words. The model can't skip that search or rewrite its query.
3. **One order per conversation.** A second `place_order` adds nothing.
4. **A reminder when nothing was ordered.** If the agent finishes without a question and the order book is empty, it is told once to place the order or ask. It fired in only 3 of 110 runs, so it is a safety net and not a guarantee.

The final agent also keeps the better search. I tested only two of these changes alone, so I can't say how much each of the others adds.

## Traces and Screenshots

The traces above are from the first version. This is the salt order after the fixes:

![Sentry timeline after the fix: a search, a question, one place_order call for 5 bags, and a short confirmation](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/salt-after.png)

One search, one question, one `place_order`. It uses more tokens than the broken run (2K against 1.5K) because the broken run crashed before it could finish. It took 35 seconds instead of 87.

### All versions, in one query

Every span carries the agent version, so one grouped query compares them:

![Sentry aggregates by agent version: longest model output is 220 tokens for folded and search_fix, 85 for stop_only and 76 for fixed](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/agent-versions.png)

`folded` is the first version, `search_fix` has only the better search, `stop_only` has only the one-call limit and `fixed` is the final agent. (My Sentry shows decimal commas, so 33,875 is 33.9 tokens. My very first round without accents is not in this view, because I added the round tag after it.)

The first column settles it. The first two versions run into the 220 limit. The last two never get past 85.

### Before and after

Where there are two numbers, I ran those 30 orders twice. The other rows are a single round. Tokens and time are averaged over both rounds where there are two. Two orders ran in parallel.

| Agent | Right orders | Extra units ordered | Tokens per order (mean) | Time per order (median) |
| --- | --- | --- | --- | --- |
| **Typed without accents** | | | | |
| Before | 24/30, 22/30 | 20, 33 | 1,628 | 30 s |
| Better search only | 16/30 | 104 | 1,635 | 28 s |
| One call at a time only | 23/30 | 0 | 1,575 | 25 s |
| Better search + all four fixes | **28/30, 29/30** | **0, 0** | **1,383** | **21 s** |
| **Typed with accents** | | | | |
| Before | 22/30 | 55 | 1,514 | 25 s |
| Better search + all four fixes | **30/30** | **0** | **1,118** | **14 s** |

**Cost.** Sentry shows no cost for this model, and there is no API bill because it runs locally. The price is CPU time: a mean of 33 seconds per unaccented order before and 21 after.

**New orders.** I tuned on those 30, so after the last code change I wrote 10 more and ran each one before and after, in both typing styles. Right orders went from 18 of 20 to 19 of 20, which is too close to call. The expensive failure did show up again: before the fixes, a customer who typed "5 pineapples" with perfect accents got 30. After them there were no extra units.

**The accents.** The row that surprised me is "typed with accents, before: 22/30". Correct spelling did not help. Part of that is my own search: it threw the accents away, so "dưa" still matched three products, and all 8 misses were on words like that. But the big damage came from one model call running on, not from choosing the wrong word.

**What is still broken.** All four remaining misses, new orders included, are the same mistake: the customer asks for 2, there is a question in between, and the agent orders 1. My next step is to compare the quantity with the customer's own message before `place_order` accepts it.

**What this doesn't prove.** It is one small model, 20 products and scripted customers who always answer with the full product name. Every order is for a single product, and with the one-order guard the agent can't take a two-product order yet. The rounds also differ a little even at temperature 0, which is why I ran the main comparison (without accents) twice.

## Bonus

- **Conversations:** the question comes in one agent run and the repeated order in the next. The conversation view shows both under each other, and that is how I noticed that the repeats follow the customer's answer.
- **Broken tool calls:** one red `place_order` span with `{ "` as its arguments led me to the four "successful" ones above it, which did the damage.
- **Wasted tokens:** in the salt order, about 190 of the 220 output tokens were copies of a call that was already complete. Across all unaccented orders, output fell from about 125 tokens per order to 70.

If you trace an agent, look for model calls whose output tokens equal your `max_tokens`. In my first version, all 11 were bugs.
