# The map

A picture of the whole project: every part, what it hands to the next one, and the step that builds it. Read [the brief](../brief.md) first.

## Open it

Double-click `private/map.html` in the project folder. It works without internet.

That file is big, so it isn't on GitHub. To make it yourself, run this in the project folder:

```bash
npx -y likec4@1.62.0 build docs/map -o tmp/map --output-single-file --no-build-webcomponent --use-hash-history --theme light -t "AI SRE" && mkdir -p private && cp tmp/map/index.html private/map.html
```

To see your changes while you edit, run this in the project folder:

```bash
npx -y likec4@1.62.0 start docs/map
```

## Read these three first

About 15 minutes. The rest is for looking things up.

1. **1. The whole journey.** All boxes on one screen. Click a box, then the small card in its corner: what goes in, what comes out, its main rule and how it can fail.
2. **4. Stories → INC-010: a normal run.** One real incident from alarm to answer. Pick **Sequence** at the top, then read down.
3. **2. Inside each box → Investigate.** The place where the AI chooses its own steps.

Every picture is in the list behind the title, at the top left.

## What the signs mean

| Sign | Meaning |
|---|---|
| Blue, purple, light blue box | V1, V2, V3 |
| Dark grey box | Not ours, or used by every other box |
| Light grey part | You haven't explained it yet. All of them start like this |
| Amber part | You explained it in your own words |
| Green part | Built and tested |
| Purple star | The AI does this, so it can be wrong. Everything else is plain code |
| Solid arrow | Hands something over, and gets an answer back |
| Dotted arrow | Two parts that must fit together. They get tested as a pair |
| Small coloured line on a part | Which step builds it |

## The five groups of pictures

| Group | Use it for |
|---|---|
| 1. The whole journey, 1a, 1b | How it all fits together |
| 2. Inside each box | The parts of one box, in order |
| 3. Rules that cross boxes | Rules that break if only one box follows them |
| 4. Stories, step by step | Four incidents, from alarm to answer |
| 5. What each step builds | What you'll have after each build step |

## The steps

| | Step | Parts |
|---|---|---|
| V1 | 1. The front door | 9 |
| V1 | 2. Measure, with receipts | 13 |
| V1 | 3. The AI finds the cause | 14 |
| V1 | 4. Never blames wrongly | 14 |
| V1 | 5. Show it and prove it | 7 |
| V2 | 6. Survives trouble | 9 |
| V2 | 7. Fixes it, with two yeses | 12 |
| V3 | 8. Learns | 4 |

V2 and V3 are simple on purpose. They get their detail once V1 works, because V1 will teach us things.

## Changing it

- **You:** say it in plain words, such as "I don't want the terminal" or "the Judge should also see the alarm".
- **Me:** I change the map first, then the brief and [the checklist](brief-check.md), and only then any code.

After every change this must say `ALL FINE`:

```bash
mkdir -p tmp && npx -y likec4@1.62.0 export json docs/map -o tmp/map.json && python3 docs/map/check_map.py tmp/map.json
```

| File | What's in it |
|---|---|
| `boxes.c4` | The boxes and their cards |
| `boxes/` | The parts inside each box |
| `handovers.c4` | What one box gives another |
| `links.c4` | The pairs that must fit together |
| `views.c4` | The pictures |
| `look.c4` | Colours and signs |
| `brief-check.md` | Every rule and wish, and its place |
