# AI SRE

When an online shop breaks, this agent finds out why, and proves it. It works like a good car mechanic: not "your brakes are fine", but "I measured the pads, 7 mm, here's the photo."

**[Open the live page](https://ai-sre-736055374166.asia-south1.run.app)**: see the saved cases. Starting one needs a passcode.

**[Open the map](https://jagjotsingh244-source.github.io/ai-sre/)**: click through every part of the design and see how they fit together.

It's still being built. So far it takes an alarm, checks it, hides personal data and opens one case for it, even if the same alarm comes twice. Then it takes the same five measurements every time: when it started, how many requests fail, what the errors say, what changed and what's missing. Each one becomes a receipt with its number, what's normal and the exact lines, and is measured twice before anyone sees it. Then the AI (Gemini Hydrogen) picks what to measure next, up to ten more tests, and says before each one what it could show. It can't finish before one test could have proven its favourite cause wrong. Code counts its time, its calls and its money, and all its tools only read. You watch every step arrive live on the page, with its seconds and its real cost. A second AI call, the judge, sees only the receipts, never what the first one believes. It ranks up to three causes with proof for and against, or says "can't tell". Plain code refuses every claim without a receipt that was made in this case, and puts the report together: what customers noticed, what happened, one suggested first action and who to call that day. Every claim opens its receipt with the real lines and a "Measure again" button. Before you see an answer, plain code checks it. It measures every receipt again and compares each number and time in the text with it. It never blames a change that came too late, or that can't reach what fails through the code, unless the shared database itself is in trouble. It counts the receipts and says how sure each cause is: proven, not enough proof or ruled out. And the first action must name something that exists. If a check fails, the judge hears why and gets one more try. After that the page says "checks failed", with the bad sentence crossed out. It also handles the strange cases. Twenty alarms at once can be three separate problems, and each gets its own cause, proof and person to call. If nothing fails but customers pay a wrong amount, it compares two groups of orders. It can follow one customer's request through every service. It reads a team guide only if the guide is trusted and already existed that day, and it moves every "this was fine" without a measurement to "not checked". On 28 December 2026 all nine practice incidents ran twice with the real AI. Both times it found eight right causes, and said an honest "can't tell" for the one whose logs are gone. Every case took under 100 seconds and cost under $0.19. Both runs were in the same hour, so they don't show how it does on another day.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node. Copy `.env.example` to `.env` and fill it in first.

```bash
npm --prefix aisre/dashboard ci && npm --prefix aisre/dashboard run build
uv run uvicorn --factory aisre.foundation.app:create_app --port 8080
```

Look at one incident's evidence, without any AI:

```bash
uv run python -m aisre.foundation.evidence INC-010
uv run python -m aisre.foundation.evidence INC-010 read_number checkout errors --from 14:03 --to 14:24
uv run python -m aisre.foundation.evidence INC-007 can_reach 1b1b994
```

Its five receipts, and what happens when somebody changes a number on one:

```bash
uv run python -m aisre.foundation.evidence INC-010 receipts
uv run python -m aisre.foundation.evidence INC-010 receipts --change "2=900 of 2,418 requests failed"
```

See what happens when the AI breaks, never stops, takes too long or is down. The AI is fake, the database is thrown away afterwards, and it costs nothing:

```bash
uv run python -m aisre.proof.try_it down
```

Run a whole case with the real AI and read the answer in the terminal. It costs about $0.10, and its database is thrown away afterwards:

```bash
uv run python -m aisre.foundation.whole_case INC-010
```

Run all nine practice incidents in one go. Each result is kept in `aisre/proof/results.jsonl`, the bad ones too. Without `--real` it costs nothing, and plays back what the real AI said once:

```bash
uv run python -m aisre.proof.run_all
uv run python -m aisre.proof.run_all --real --only INC-008
```

The real AI needs no key. It uses your Google login (`gcloud auth login`) and the Google project in the settings.

The tests need no key and cost nothing. They need Postgres installed, because they start a throwaway one of their own: `uv run pytest -q`

## The practice shop

Pinecart is a made-up shop with recorded incidents. It comes from a course, and everyone there builds on the same data. Nine incidents are here for practice.

The shop's code and its 63 versions are in one file, `shop.bundle`. After cloning, unpack it once:

```bash
git clone shop.bundle environment/shop
```
