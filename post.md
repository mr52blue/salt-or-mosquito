---
title: "I blamed Vietnamese accents. The trace showed one model call ordering 20 bags of salt."
published: false
tags: devchallenge, sentrychallenge, ai, python
---

*This is a submission for the [Sentry Agent Tracing Challenge](https://dev.to/challenges/sentry-2026-12-02).*

*AI disclosure: I directed this project and Claude (Anthropic's AI) wrote the code, ran the experiments and drafted this post. The agent under test is a different, much smaller model.*

## What I Built

An order-taking agent for a small Vietnamese grocery shop. It runs on an open-weight model, Qwen3 4B Instruct, with llama.cpp on four CPU cores. It has two tools: `search_products` and `place_order`.

I expected one particular bug. Vietnamese customers often skip accents when they type on a phone, and accents carry meaning:

| Typed | Could mean |
| --- | --- |
| muoi | muối (salt) or muỗi (mosquito) |
| dua | dừa (coconut), dứa (pineapple) or dưa (pickled greens) |
| ca | cá (fish) or cà (aubergine) |

So I wrote 30 orders, typed them with and without accents, and waited for the agent to sell somebody mosquito coils instead of salt. That is not what went wrong.

## Demo

**[Replay the recorded orders](https://mr52blue.github.io/salt-or-mosquito/)**. Pick an order, switch the accents and the fixes on or off, and step through the model calls and tool calls. Every chat has an English translation. No login needed.

## Code

{% github mr52blue/salt-or-mosquito %}

## How I Traced My Agent with Sentry

There is no framework here, so I opened the spans by hand with the Python SDK:

- `gen_ai.invoke_agent` for each customer message
- `gen_ai.chat` for each model call, with input, output and cached tokens
- `gen_ai.execute_tool` for each tool call, with arguments and result

Two extra attributes did most of the work:

```python
"gen_ai.conversation.id": conv,   # one id for the whole order, so the follow-up answer lands in the same conversation
"shop.verdict": verdict,          # order book compared with what the customer wanted
```

The first one turns on Sentry's Conversations view. The second matters because the model's own "ordered!" turned out to be worthless as a success signal.

## What the Traces Showed

### 1. One model call, 20 bags of salt

A customer asks "con muoi khong em, lay chi 5 goi" (any salt left? 5 bags). The agent asks salt or mosquitoes, which is the right question. The customer answers salt. Then this happens:

![Sentry conversation timeline: one 1.04 minute model call with 220 output tokens, followed by five place_order calls, the last one failed](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/salt-timeline.png)

In the application log this looks like an agent loop. The timeline says otherwise. There is a single `chat` span of 1.04 minutes with 220 output tokens, and all five `place_order` spans hang after it. The model wrote the same tool call again and again inside one generation until it hit `max_tokens`. My code ran each copy: four orders of 5 bags, then one piece of cut-off JSON that crashed the run.

220 was my token limit, so I searched for every model call that hit it. In all my baseline runs there were 11, and **all 11 were repeated tool calls**. A normal `place_order` call takes 28 tokens and about 8 seconds. The repeating ones took about 47 seconds.

### 2. "Ordered!" with zero errors

![Sentry transcript: the agent says it has ordered noodles and then aubergine, but the only tool calls are searches](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/aubergine-transcript.png)

The customer wants aubergine (cà). The agent says "Đã đặt hàng" (ordered) twice, first for noodles, then for aubergine. The Tools line lists only `search_products`. Nothing was ordered, and the error count is 0, because nothing failed.

Look at the title too. Sentry generated "Fish package order" for this conversation. It read "ca" as cá, fish. The accents fooled the observer as well.

### 3. It asked questions before looking anything up

In half of the unaccented orders (15 of 30), the first turn had no `search_products` span at all. The agent just asked "which product do you mean?" and guessed at things the shop doesn't sell. "Do you mean shrimp?" was its reply to a customer who wanted garlic.

### My first fix made it worse

I had already written the fix for the bug I expected: a smarter search that notices ambiguous words and tells the agent to ask. On its own it took the agent from 24 right orders of 30 down to 16, and the salt order grew from 20 bags to 30.

The spans explain it. The better search did its job and the agent asked. But the runaway calls always came in the turn *after* the customer answers, and now 10 runs of 30 repeated `place_order` instead of 2. I had been feeding the real bug.

### What fixed it

1. **One tool call per generation.** I pass `stop=["</tool_call>"]`. I tried `parallel_tool_calls: false` first, and on this model and server it changed nothing.
2. **The app runs the first search**, using the customer's own words. The model can't skip it, and can't "helpfully" add the wrong accents to the query.
3. **`place_order` works once per customer.** A second call adds nothing.
4. **No order, no success message.** If the agent wraps up with an empty order book, it gets one reminder to place the order or ask.

Same order after the fixes:

![Sentry timeline after the fix: a search, a question, one place_order call for 5 bags, and a short confirmation](https://raw.githubusercontent.com/mr52blue/salt-or-mosquito/main/images/salt-after.png)

A second number is a repeat of the whole round.

| Agent | Right orders | Extra units ordered | Tokens per order | Median time |
| --- | --- | --- | --- | --- |
| **Typed without accents** | | | | |
| Before | 24/30, 22/30 | 53 | 1,628 | 30 s |
| Better search only | 16/30 | 104 | 1,635 | 28 s |
| One call at a time only | 23/30 | 0 | 1,575 | 25 s |
| All four fixes | **28/30, 29/30** | **0** | **1,383** | **21 s** |
| **Typed with accents** | | | | |
| Before | 22/30 | 55 | 1,514 | 25 s |
| All four fixes | **30/30** | **0** | **1,118** | **14 s** |

I tuned on those 30 orders, so I then froze the code, wrote 10 new ones and ran them once each way. Right orders went from 18 of 20 to 19 of 20, which is too close to call. The expensive failure did show up again: before the fixes, a customer who wanted 5 pineapples got 30. After them there were no extra units.

The line I keep coming back to is "typed with accents, before: 22/30". With perfect spelling the agent was no better. The accents were never the main problem.

**What is still broken.** All four remaining misses, new orders included, are the same mistake: the customer asks for 2, there is a question in between, and the agent orders 1. My next check would compare the quantity with the customer's own message before `place_order` accepts it.

**What this doesn't prove.** It is one small model, 20 products and scripted customers who always answer with the full product name. The rounds also differ a little even at temperature 0, which is why I repeated the main comparison.

## Bonus

- **Conversations:** the question comes in one agent run and the repeated order in the next. Only the conversation view puts them side by side. That is how I noticed the repeats follow the customer's answer.
- **Broken tool calls:** the cut-off JSON shows up as a red `place_order` span with `{ "` as its arguments. That one red span led me to the four "successful" ones above it, which did the damage.
- **Wasted tokens:** in the salt order, about 190 of the 220 output tokens were copies of a call that was already complete. After the fixes, output per order fell from about 126 tokens to 70.

If you trace an agent, try this today: look for model calls whose output tokens equal your `max_tokens`. On my shop, every one of them was a bug.
