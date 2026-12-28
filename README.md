# AI SRE

When an online shop breaks, this agent finds out why, and proves it. It works like a good car mechanic: not "your brakes are fine", but "I measured the pads, 7 mm, here's the photo."

**[Open the live page](https://ai-sre-736055374166.asia-south1.run.app)**: watch it find a cause. Starting a live case needs a passcode.

**[Open the map](https://jagjotsingh244-source.github.io/ai-sre/)**: click through every part of the design and see how they fit together.

How it works on an alarm:

1. **Intake** checks the alarm, hides personal data and opens one case, even if the same alarm comes twice. The clock is frozen: nothing newer than the alarm exists for the case.
2. **Investigate** takes the same five measurements every time. Then an AI (Gemini Hydrogen) picks up to ten more, and has to try to prove its favourite cause wrong. All its tools only read.
3. **Receipts** keep every result with its number, what's normal and the exact lines.
4. **The judge**, a second AI call, sees only the receipts. It ranks up to three causes, or says "can't tell".
5. **Check** is plain code. It measures every receipt again, compares each number in the text, and clears changes that can't have done it. If a check fails, the page says so.
6. **Report** gives the cause, one suggested first action and who to call. A person decides.

Each case stops at 3 minutes, 10 picked tests, 15 AI calls or $0.25. Watching a saved case plays it again without asking the AI.

## Results

<!-- the scores: written by aisre.proof.scores -->
**The exam: 4 sealed incidents.** Run on 2026-12-28, but not scored yet: nobody knows how many are right. Expected before: 4 of 4 right. This is the second run. In the first one the agent answered 0 of 4: the shop code with the exam versions was missing. With 4 incidents, one more or less right moves the score by 25 points.

| | Named a cause | Middle time | Middle cost |
|---|---|---|---|
| Our agent | 3 of 4 | 66 s | $0.12 |
| One simple prompt | 3 of 4 | 22 s | $0.18 |

**The 9 practice incidents, every real run.** They helped to build the agent, so they prove less than the exam.

| | Right | Wrong, but sure | Middle time | Middle cost |
|---|---|---|---|---|
| Our agent | 20 of 21 | 0 | 66 s | $0.12 |
| One simple prompt | 8 of 9 | 0 | 20 s | $0.16 |

**What went wrong**

- Our agent, Exam 4, no answer: It's sealed, so what it said isn't shown.
- Our agent, INC-008, no answer: The AI gave two answers that can't be used, so there's no cause. What's measured is saved
- One simple prompt, INC-008, can't tell: There are three separate issues visible in the alarms and logs, but the underlying root causes cannot be determined from the available evidence. First, notifications email sending slowed down ~45x starting at 08:52:00Z (median 9705 ms, queue growing to 468 ...

| Incident | What makes it hard | One simple prompt | Our agent |
|---|---|---|---|
| INC-001 | Only guests are hit | right | right 2× |
| INC-002 | One wrong number in the settings | right | right 2× |
| INC-003 | The logs are gone | right | right 2× |
| INC-004 | An innocent change just before | right | right 2× |
| INC-005 | A new switch and an old bug | right | right 2× |
| INC-007 | Two changes in one version | right | right 2× |
| INC-008 | 20 alarms, 3 problems | can't tell | no answer, right 3× |
| INC-010 | Fails only with many customers | right | right 2× |
| INC-013 | No error, but a wrong price | right | right 3× |

**The ten promises on the live link.** 10 of 10 kept on 2026-12-28.
<!-- the end of the scores -->

Marked by one set of rules for both. The simple prompt isn't asked what kind of cause it is. So where it blames no change, its words decide. 8 of its 9 answers come from a first small test on the same day.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node. Copy `.env.example` to `.env` and fill it in first.

```bash
npm --prefix aisre/dashboard ci && npm --prefix aisre/dashboard run build
uv run uvicorn --factory aisre.foundation.app:create_app --port 8080
```

Use it from the terminal. It shows the same as the page:

```bash
uv run aisre watch INC-010
uv run aisre send environment/incidents/INC-010/alert.json
```

`--at http://localhost:8080` asks your own server instead of the live one. Sending needs the passcode.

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

One big prompt instead of the agent, the ten promises on a running server, and the numbers above written again:

```bash
uv run python -m aisre.proof.run_all --rival
uv run python -m aisre.proof.promises --at http://localhost:8080
uv run python -m aisre.proof.scores
```

The sealed exam runs once, by hand, with folders and code that are not in this project: `aisre/proof/exam.py`

The real AI needs no key. It uses your Google login (`gcloud auth login`) and the Google project in the settings.

The tests need no key and cost nothing. They need Postgres installed, because they start a throwaway one of their own: `uv run pytest -q`

## The practice shop

Pinecart is a made-up shop with recorded incidents. It comes from a course, and everyone there builds on the same data. Nine incidents are here for practice.

The shop's code and its 63 versions are in one file, `shop.bundle`. After cloning, unpack it once:

```bash
git clone shop.bundle environment/shop
```
