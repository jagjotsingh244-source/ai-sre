# The screens

**To open the mock, double-click `mock/index.html`.** It's only a drawing you can click. There's no server and no AI behind it. `node mock/check.js` opens all 138 screens and says if one is broken.

The yellow bar at the bottom is only in the mock. There you pick a screen and see it in another state, such as "Working" or "Checks failed". "My guesses" shows what I made up without asking you.

**Look at these three first:**

1. Start page, then "Watch it find a cause". It plays a whole case in about 12 seconds.
2. In the finished case, click any small box such as R4. That's a receipt with the real log line.
3. The case INC-003. It can't know the cause, and says so.

## What you do, and what you must see

| Screen | You do | You must see |
|---|---|---|
| Start page | Open the link, no passcode | What it does in one sentence, and three finished cases |
| Passcode | Type one code | If it's wrong: "Wrong passcode", and nothing else |
| All cases | Pick a case, or send an alarm | The answer, the time and the cost of each case |
| A case, working | Watch | Each step with its tool, result, seconds and cost |
| A case, finished | Read it, click the receipts | The cause or "can't tell", proof for and against, one first action, who to call |
| A receipt | Click "Measure again" | The real line or number, what's normal, and the same result again |
| Scoreboard | Compare | The exam, what it got wrong, and one simple prompt next to our agent |
| Terminal | Use two commands | The same as on the page |
| Break the shop (V2) | Pick one of three failures | The shop failing, and its own alarm |
| The fix (V2) | Say yes twice | The exact change, the test before and after, and if the shop got better |

There's no button that carries out the first action. V1 only reads.

## What's real in the mock

- **Real:** the numbers, log lines, versions and names of the three cases, and the code change on the fix page. They come from your practice records.
- **Real, from my tries on a copy of the shop:** "22 of 40 failed" before the fix, and "0 of 40" after it.
- **Made up:** what the AI says, its seconds, tokens and cost, every score, and the charts of the practice shop. None of that has run yet.

## My guesses: keep, change or remove?

| | Where | I guessed | Your answer |
|---|---|---|---|
| 1 | Everywhere | The look: white paper on a dark green desk, with receipts like from a shop till. One look, no light or dark switch. | |
| 2 | Start page | The start page is public and opens with "No receipt, no claim." | |
| 3 | Start page | The three saved cases: a found cause, a cleared change and a "can't tell". | |
| 4 | All cases | Visitors can open every saved case. Sending an alarm and breaking the shop need the passcode. | |
| 5 | A case | The answer comes first. Then what to do and who to call, the charts, the other causes and the checks. | |
| 6 | A case | It never says "87% sure". It counts the receipts for and against. | |
| 7 | A case | The right side is one long till roll: every step with its seconds and cost, and the total at the end. | |
| 8 | A case | "Can't tell" is amber and calm, not red like an error. | |
| 9 | A case | If the checks fail, the answer stays visible, with the bad sentence crossed out. | |
| 10 | A case | A saved case plays about 7 times faster than it really ran. | |
| 11 | A case | A log line with orders for the AI stays hidden until you click it. | |
| 12 | Scoreboard | What it got wrong stands above what it got right. | |
| 13 | Break the shop | You pick one of three failures, one at a time. | |
| 14 | The fix | The two yeses look like two signatures on one slip. | |
| 15 | The fix | You type your own approval code for each yes. | |

## What the mock changed

The mock needed a "Try again" button for a case that stopped. The map had no answer to that, so I added it: a stopped case can be started again with the passcode, and it keeps its number and its old steps.
