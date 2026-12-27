# AI SRE: the brief

Two pages. Read this first, then open [the map](map/README.md) and click through [the mock](v1/ui.md). The lists at the end are only for looking things up.

## What it is

A shop's checkout breaks and an alarm goes off. An engineer opens the logs, the charts, the list of new versions and the code, and needs about 20 minutes to find out why. Our agent does that part in under 3 minutes.

It works like a good car mechanic. A bad one glances at your brakes and says "they're fine". A good one says "they're fine: I measured the pads, 7 mm, here's the photo."

Our photo is called a **receipt**: what was measured, the number, what's normal, when, and how to measure it again. **No receipt, no claim.**

One practice incident, INC-010, as it should go:

| | |
|---|---|
| The alarm | 14:09. 45% of checkout requests fail |
| Receipt 1 | Before 14:02, 0 of 3,375 requests failed. After it, 978 of 2,418 |
| Receipt 2 | All 978 say the same: "timed out waiting for a database connection" |
| Receipt 3 | At 14:02:13 a new version cut checkout's connections from 50 to 5. It normally needs about 10 |
| Trying to prove itself wrong | Is the database just too busy? No, only 23% |
| The answer | The new version is to blame. Go back to the old one. Call Daniel Okafor and Wei Chen |

## What counts as success

- For every alarm: the right cause with receipts, or an honest "can't tell", in under 3 minutes.
- On the 4 exam incidents: at least 3 exactly right, and **no confident wrong cause**.

"Can't tell" is a good answer. A confident wrong cause is the worst one, because the engineer then undoes an innocent change while the shop stays broken. The exam incidents stay sealed, and only you run and score them.

## How one case goes

1. **Intake** turns the alarm into a case and freezes the clock. Newer code can't be read.
2. **Investigate** takes the same five measurements every time. Then the AI picks what to measure next, until it's done or hits a limit. This is the only place where the AI chooses its own steps.
3. **Receipts** turns every result into a receipt.
4. **Judge** is a second AI that sees only the receipts. It ranks the causes, with proof for and against each one.
5. **Check** is plain code. Are the receipts real? Is the number the same when measured again? Can the blamed change even reach the part that broke?
6. **Report** gives the cause or "can't tell", who to call and one first action. The **Dashboard** shows it all live, and every receipt can be clicked.

That's **V1**. It only reads.

**V2** can also fix. It tries the fix on a throwaway copy of the shop first. You say yes twice. Then one single part may change our practice shop, and a different part checks whether the shop really got better. V2 also carries on after a crash.

**V3** learns from past cases.

## The big decisions

| Decision | Why | What we give up |
|---|---|---|
| No claim without a receipt, and code measures it again | It's your mechanic | A good hunch without proof is shown as "can't tell" |
| The AI picks tests and weighs causes. Code does everything that has a clear rule | A rule can be tested, a guess can't | More code to write |
| One AI investigates, another one judges | Whoever collects the proof starts to believe their own idea | One more AI call per case |
| Code clears innocent changes, by following the code from the change to what broke | Blaming the newest change is right in only 4 of the 9 practice incidents | It works for Python code only |
| V1 only reads. Fixes wait for V2 | One wrong automatic fix, and nobody trusts it again | V1 can't fix anything |
| We write the loop ourselves, instead of using a ready-made agent service | Limits, receipts and approvals have to be ours | We also have to host it |

**Built with:** Python and FastAPI, a React dashboard, hosted Postgres, Claude, Langfuse for the time and cost of every step, and Railway to run it. V2 adds Temporal, which carries on after a crash, and a sandbox. It's one app, with one folder per box on the map.

## The build steps

Before step 1: a pretend run on one incident, then a small test of whether we need an agent at all (one big prompt, fixed steps, or our agent). Then you approve the spec and the plan.

| | Step | It's done when |
|---|---|---|
| V1 | 1. The front door | The same alarm, sent twice to the live link, gives the same case number |
| V1 | 2. Measure, with receipts | The first five receipts for INC-010 appear live. No AI yet |
| V1 | 3. The AI finds the cause | INC-010 ends with the right cause, and every claim can be clicked |
| V1 | 4. Never blames wrongly | All 9 practice incidents end right or with an honest "can't tell" |
| V1 | 5. Show it and prove it | Anyone can watch a replay, and the exam score is on the scoreboard |
| V2 | 6. Survives trouble | Killed halfway, it goes on at the next step. Planted text never reaches the AI |
| V2 | 7. Fixes it, with two yeses | You break the practice shop, say yes twice and watch it recover |
| V3 | 8. Learns | A storm of 20 alarms opens 3 cases, and a similar case needs fewer tests |

After V1 we update the map with what we learned, before V2 starts. The same again before V3.

## The traps

| Trap | What stops it |
|---|---|
| An innocent change went live just before the failure | Code checks whether that change can reach what broke |
| The logs for the bad minutes are gone | A "can't tell" rule in numbers, not feelings |
| A log line tries to give the AI orders | It's only data, and the AI has no tool that changes anything. V2 also hides such lines |
| The alarm links to an outdated guide | Its advice is never used, and the report says so |
| Nothing fails, but customers pay the wrong amount | It compares orders with each other, such as with and without a coupon |
| Emails and card digits are in the logs | Hidden before anything is saved, sent or shown |
| The shop's own tests pass even while it's broken | A fix only counts if the copy first failed in the same way |

## If time runs out

**Drop first:** V3, then the public replays, then the terminal view.
**Never drop:** receipts, measuring again, "can't tell", the sealed exam, the two yeses.

## Waiting for you

1. **Changes.** What on the map or the mock should be different? The 15 things I guessed for the mock are [listed here](v1/ui.md).
2. **Money.** Is about $30 for all of V1 fine? See list B. I'd start with Claude Opus 5.6, try the cheaper Sonnet 5.6 on the same incidents, and switch if it's just as right.
3. **Explaining.** Do you want to explain every part before its code is written, as in the NDR project, or only the hardest ones? I'd pick the hardest 15. V1 alone has more than 50 parts.

---

# Look-up lists

## A. What I already tried

All of this ran in throwaway copies. No agent code exists yet.

| Question | What I saw | What it doesn't prove |
|---|---|---|
| Can a copy of the shop show the failure? | Yes, for all 6 incidents with a guilty change. Undoing that change fixed all 6 | INC-010 only fails with heavy traffic: 0 failures at 10 checkouts a second, 39 of 300 at 25 |
| Does the copy catch a wrong fix? | Yes. INC-007 had two changes. Undoing the innocent one left 20 of 20 failing | Only tried on two innocent changes |
| Can plain code clear an innocent change? | All 6 guilty changes could reach the failure. All 3 innocent ones couldn't | I knew these incidents when I wrote the rule, so it's not a fair exam |
| Do the shop's own tests catch the failures? | No. They pass at every broken version | |
| Do the logs fit into the AI? | Not whole: up to 381,000 tokens (a token is a piece of a word). Grouped by kind, 90 to 833 warning and error lines shrink to about 640 to 1,010 tokens | |

**Not tried yet:** the AI itself, its speed, its real cost, the live server, Temporal and the hosted sandbox.

## B. What one case costs

A guess until we measure it. Prices are from Claude's price page on 28 December 2026.

| Model | A normal case | A long case, judged twice |
|---|---|---|
| Opus 5.6 | $0.32 | $0.81 |
| Sonnet 5.6 | $0.16 | $0.41 |
| Haiku 5.5 | $0.01 | $0.02 |

**How I got there:**

| In tokens | A normal case | A long case |
|---|---|---|
| Rounds with the AI | 6 | 10 |
| New text it reads | 6,000 in the first round, 3,000 in each later one | The same |
| What it writes in a round | 900 | 1,500 |
| The judge | Reads 9,000, writes 3,000 | Reads 14,000, writes 5,000, and does it twice |

Text the AI has already read is saved, so reading it again is almost free. On Opus 5.6, a million tokens cost $4 to read, $5 to read and save, $0.20 to read again, and $20 to write.

**About $30 for V1** is roughly 90 normal cases on Opus 5.6. Most tests use a fake AI, which costs nothing.

**The hard limits:** $1 per case and $5 per day. Then it stops and says so.

**Good to know:** Opus 5.6 only works if Anthropic may keep the texts for 30 days. That's fine here, because the shop and its customers are made up. And if you have a Claude Max, Ultra or Team plan, it includes some API credits every month. You have to claim them.

## C. The limits, in one place

| What | Limit |
|---|---|
| One case | 3 minutes. Investigating stops after 2, so there's time to judge and check |
| One AI call | 40 seconds |
| Tests the AI may pick | 10, after the 5 fixed ones. The same test twice is refused |
| One answer from a tool | 30 lines, plus the total count |
| "Can't tell" | Fewer than 2 receipts from 2 different sources, or more than half of the bad minutes have no logs or numbers, or two causes are equally likely, or something speaks against the cause and nothing explains it |
| V2: cases at once | 2. The others wait, the most urgent one first |
| V2: a tool | 10 seconds |
| V2: a yes | Lasts 30 minutes. The second one comes at least 60 seconds after the first |
| V2: "fixed" | Under 1% of requests fail and the speed is normal, for 5 minutes in a row. After 10 minutes without that, it's "not fixed" |

The 3 minutes are your choice. The others are my drafts, and we'll change them once we've measured.

## D. V3: what we might build

The workbook asks us to build at least one and to skip at least one, with a written reason. We choose with V2's real numbers.

| Idea | For now |
|---|---|
| Learning from past cases | Build. You asked for it |
| Grouping a storm of alarms | Build |
| A locked test set that every change must pass | Build |
| The agent watches its own health | Decide after V2 |
| A strong AI writes a guide that a cheaper AI follows | Decide after V2 |
| A small AI for the small jobs | Probably skip, because the big jobs cost far more |

## E. Who decided what

**You:** receipts for every claim, the sandbox, the dashboard, learning, Temporal, 3 minutes, at least 3 of 4, never blaming wrongly comes first, never use the outdated guide, name the setting change for INC-005.

**Where you and the workbook differ, you win:** it wants only a terminal and one plain page instead of a dashboard, and a simple waiting list instead of Temporal.

**The workbook:** Python, one app, reading only in V1, a separate judge, checks in plain code, the sealed exam, two approvals, one part that may change things, proof of recovery. Where each of its rules lives is in [the checklist](map/brief-check.md).

**Me, as a draft:** the boxes, the five first measurements, clearing innocent changes with code, and every limit in list C except the 3 minutes.
