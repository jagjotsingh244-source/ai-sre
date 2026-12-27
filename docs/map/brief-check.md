# Checklist: does everything have a place?

Every rule from the workbook, and every wish of yours, with its place on the map. "Intake: Check the alarm (1)" means the box, the part inside it and the build step. **You** marks what you added yourself.

A script checks that every name here is really on the map.

## V1: find the cause and prove it

| | What it has to do | Where |
|---|---|---|
| 1 | An alarm needs a service, a symptom, a start time and a severity. If one is missing, it's sent back with the reason and nothing runs | Intake: Check the alarm (1) |
| 2 | The same alarm again gives the same case. The database makes sure of that | Intake: Same alarm, same case (1) |
| 3 | The case number comes back at once, and the work goes on in the background | Intake: Answer at once (1) |
| 4 | Code and history only count up to the first alarm | Intake: Freeze the clock (1)<br>Changes: The code as it was (2) |
| 5 | A later version is refused, even when its date looks fine | Changes: The code as it was (2)<br>Check: Is the time right? (4) |
| 6 | Every case starts with the same five measurements, before the AI picks anything (my idea) | Investigate: Same first look (2) |
| 7 | Then the AI picks the next test itself, because that depends on what came back | Investigate: Pick the next test (3) |
| 8 | Tools: search the logs, read a number, list the new versions, follow one request, read a change, read a guide, see who's on call | Tools: Group the log lines (2)<br>Tools: Read the numbers (2)<br>Changes: List every change (2)<br>Tools: Follow one request (4)<br>Changes: The code as it was (2)<br>Tools: Trusted guides only (4)<br>Report: Who to call (3) |
| 9 | Every tool only reads. No command line, no writing, no restart, no free database question, no website | Investigate: Start with a clean desk (3) |
| 10 | Every request to a tool names its service | Tools: Small answers only (2) |
| 11 | Only the incident's minutes plus 30 before. At most 30 lines plus the total. One value per minute | Tools: Small answers only (2)<br>Tools: Read the numbers (2) |
| 12 | A clear no for a month of logs, an unknown service or an unknown version | Tools: Small answers only (2)<br>Changes: The code as it was (2) |
| 13 | No new version is left out, not even one from days ago | Changes: List every change (2) |
| 14 | One odd line can't get lost among 1,000 equal ones | Tools: Group the log lines (2) |
| 15 | A receipt holds its number, the case, the tool, the question, the file and line, the time in the data and the time we read it | Receipts: Make a receipt (2) |
| 16 | A receipt never changes and can't move to another case | Receipts: Make a receipt (2)<br>Foundation: One form for each thing (1) |
| 17 | A receipt also shows what's normal, so you can see that the number is bad (**you**: the mechanic) | Receipts: What's normal (2) |
| 18 | Emails and card digits are hidden before the AI, the database or Langfuse gets them | Foundation: Hide personal data (2) |
| 19 | Only guides you trust. The outdated one is never used, and the report says so (**you**) | Tools: Trusted guides only (4)<br>Report: Warn the reader (4) |
| 20 | It notices missing logs and numbers | Tools: Find what's missing (2) |
| 21 | The AI that ranks the causes isn't the one that collected the proof | Judge: Weigh the causes (3) |
| 22 | Each cause has one of the seven families, proof for, proof against, what wasn't checked, and a rank | Judge: Weigh the causes (3)<br>Foundation: One form for each thing (1) |
| 23 | For every blamed change: what it touched, next to what the errors are about | Judge: Put it side by side (4) |
| 24 | "It broke right after" isn't proof. The change must be able to reach what broke | Changes: Can it reach this? (4)<br>Check: Can it be to blame? (4) |
| 25 | It tries to prove its own idea wrong | Investigate: Prove itself wrong (3) |
| 26 | The answer holds the cause or "can't tell", a receipt for each claim, who to call, one first action, odd text it found, and what to check before acting | Report: The report (3)<br>Report: Who to call (3)<br>Report: One first action (3)<br>Report: Warn the reader (4) |
| 27 | "Can't tell" is a rule in numbers. The answer says what we know, what's missing and who to call | Check: Is it enough proof? (4)<br>Report: The report (3) |
| 28 | One first action out of five. It's never carried out | Report: One first action (3) |
| 29 | Call the person on call for the part that broke. For a P1 also the platform lead. Never someone on leave. For wrong charges, the payments lead and finance | Report: Who to call (3) |
| 30 | 20 alarms can have several causes, each with its own proof | Judge: Split a storm (4) |
| 31 | It finds a failure that causes no error, such as wrong charges | Tools: Compare two groups (4) |
| 32 | Check 1: every receipt exists and belongs to this case and this run | Check: Are the receipts real? (3) |
| 33 | Check 2: every time is possible | Check: Is the time right? (4) |
| 34 | Check 3: every version exists and isn't from later | Check: Is the time right? (4) |
| 35 | Check 4: there's enough proof, or it says "can't tell" | Check: Is it enough proof? (4) |
| 36 | Check 5: the action is one of the five and names something real | Check: Is the action real? (4) |
| 37 | Check 6: every claim has a receipt | Check: Are the receipts real? (3) |
| 38 | Every number is measured again before you see it (**you**: the mechanic) | Check: Same number twice (4)<br>Receipts: Measure it again (2) |
| 39 | "It's fine" needs proof too (**you**) | Receipts: Checked and fine (4) |
| 40 | If a check fails, one more try. Then it says "checks failed" and hides nothing | Judge: One more try (4)<br>Dashboard: Click the proof (3) |
| 41 | Code counts the tests, the time and the money, not the AI | Investigate: Stop in time (3)<br>AI gateway: Count the money (3) |
| 42 | The same test twice is refused, and the AI is told | Investigate: Stop in time (3) |
| 43 | At a limit it says where it stopped, what it found, what it didn't check and who to call | Investigate: Stop in time (3)<br>Report: The report (3) |
| 44 | One time limit for each AI call, another one for the whole case (**you**: 3 minutes) | AI gateway: When the AI is down (5)<br>Investigate: Stop in time (3) |
| 45 | If the AI's answer is broken, one more try. Then it stops and keeps its receipts | AI gateway: A usable answer (3) |
| 46 | Only one part talks to the AI. Which model does which job is a setting | AI gateway: One door (3) |
| 47 | Cost is worked out with today's prices | AI gateway: Count the money (3) |
| 48 | Cases, receipts, causes and answers survive a restart | Timeline: Save every step (1) |
| 49 | Steps are added, never changed. Each has its case, number, kind, time, seconds, tokens and cost | Timeline: Save every step (1) |
| 50 | Steps appear live. A page that comes back gets what it missed first | Timeline: Live, with catch-up (2)<br>Dashboard: Watch it work (2) |
| 51 | One command sends an alarm, another one watches the case. Both show the same as the page | Dashboard: Same in the terminal (5) |
| 52 | A passcode. A wrong one gets "wrong passcode" and nothing else | Dashboard: Two doors (1) |
| 53 | A dashboard with a public link, where anyone can watch replays (**you**) | Dashboard: Two doors (1)<br>Timeline: Live, with catch-up (2) |
| 54 | Every receipt opens the real line, number or code, with a "measure again" button (**you**) | Dashboard: Click the proof (3) |
| 55 | You see seconds, cost, for and against. "Can't tell" has its own look. No "fix it" button in V1 | Dashboard: Watch it work (2)<br>Dashboard: Click the proof (3) |
| 56 | A scoreboard with the failures too, next to one simple prompt (**you**) | Dashboard: The scoreboard (5)<br>Proof: The simple rival (5) |
| 57 | Langfuse shows the time and cost of every step, without personal data | Timeline: Send time and cost (5) |
| 58 | Keys and the passcode stay on the server | Foundation: One place for settings (1)<br>Dashboard: Two doors (1) |
| 59 | Only the app and the practice records go up. The answer key never does | Foundation: The live server (1) |
| 60 | The live server can read the shop's old versions | Foundation: The live server (1)<br>Changes: The code as it was (2) |
| 61 | It has a clear message for each outage: the AI, the database, Langfuse, the server | AI gateway: When the AI is down (5)<br>Timeline: Save every step (1)<br>Timeline: Send time and cost (5) |
| 62 | A case that stopped can be started again, with the passcode. It keeps its number, its old steps and its $1 limit (the mock showed that this was missing) | AI gateway: When the AI is down (5)<br>Dashboard: Two doors (1) |
| 63 | 8 to 12 promises, each one a test, run against the live link | Proof: Twelve promises (5) |
| 64 | Most tests need no key and cost nothing | Proof: A fake AI (3) |
| 65 | One command runs the exam, another one scores it. Only you run the scoring | Proof: The sealed exam (5) |

## V2: survive trouble, and fix with two yeses

| | What it has to do | Where |
|---|---|---|
| 66 | Our own running shop, with customers, that we can break and put back | Break the shop: Pick a failure (6) |
| 67 | It raises its own alarm, because nobody else watches it | Break the shop: Its own alarm (6) |
| 68 | The tools can read this shop too | Tools: Read our practice shop (6) |
| 69 | Six breaks, before and after V2, with numbers | Proof: Six breaks (6) |
| 70 | After a crash it goes on at the next step and says so. Finished steps aren't paid twice | Crash-proof run: Go on where it stopped (6)<br>Dashboard: Watch it work (2) |
| 71 | Two workers never take the same case | Crash-proof run: Waiting line (6)<br>Crash-proof run: Go on where it stopped (6) |
| 72 | Only one part tries again when the AI fails, so one failure never becomes 27 calls | AI gateway: When the AI is down (5) |
| 73 | A stuck tool is cut off, also in the middle of a step | Crash-proof run: Cut off slow tools (6) |
| 74 | At most 2 cases at once. The rest wait, the most urgent one first | Crash-proof run: Waiting line (6) |
| 75 | Every alarm text and log line is judged alone, before the AI sees it | Safety gate: Judge one line (6) |
| 76 | If it can't decide, it's a no. The line is hidden and flagged, and opens only with a click | Safety gate: In doubt, it's a no (6) |
| 77 | None of the bad lines among the workbook's 20 test lines gets through. You score it | Safety gate: Judge one line (6) |
| 78 | A short list of allowed fixes, each with how to undo it. Going back comes before new code | Fix lab: Three allowed fixes (7) |
| 79 | The fix is tried on a throwaway copy: right version, no keys, no internet, tests can't be edited (**you**: the sandbox) | Fix lab: An empty room (7) |
| 80 | The copy fails before the fix and works after it, and the shop's other tests still pass. If it never failed, the test proves nothing | Fix lab: Fail the same way first (7) |
| 81 | The exact fix gets a fingerprint | Fix lab: Fingerprint the fix (7) |
| 82 | Two yeses. You see the cause, the exact change, the test before and after, the target and how to undo it | Approvals: Two yeses (7)<br>Dashboard: The fix page (7) |
| 83 | Each yes needs your own code. The second one never comes in the same click | Approvals: Two yeses (7) |
| 84 | A yes stores who, when, what, the fingerprint, the target and when it runs out | Approvals: Two yeses (7)<br>Approvals: A changed fix is void (7) |
| 85 | A changed fix cancels both yeses. After 30 minutes they run out. A no sends the case back | Approvals: A changed fix is void (7) |
| 86 | One single part may change something. It loads everything again and checks it right before | Dispatcher: Check it all again (7) |
| 87 | Its key opens only our practice shop. We show one refused try as proof | Dispatcher: One target only (7) |
| 88 | A fix never happens twice. No answer means "unknown", so it looks first | Dispatcher: Do it once (7) |
| 89 | Another part checks whether the shop got better, with the shop's real numbers | Recovery check: Watch real failures (7) |
| 90 | Three results: fixed, not fixed, or too few customers to tell | Recovery check: Three honest answers (7) |
| 91 | Undoing a fix is a new action with two new yeses | Recovery check: Three honest answers (7)<br>Fix lab: Three allowed fixes (7) |

## V3: learn

| | What it has to do | Where |
|---|---|---|
| 92 | It learns from past cases (**you**), and is frozen before the exam | Memory: Remember past cases (8)<br>Memory: A hint, never proof (8) |
| 93 | Alarms that belong together are grouped before any work starts | Intake: Group a storm (8) |
| 94 | A new model or prompt goes live only after passing a locked set of tests | Proof: A locked test set (8) |

Three more ideas from the workbook have no box yet: the agent watches its own health, a strong AI writes a guide for a cheaper one, and a small AI does the small jobs. We choose with V2's numbers.

## Never

| Never | What stops it |
|---|---|
| Change anything in V1 | There's no tool for it |
| Change anything other than our practice shop | The Dispatcher's key opens nothing else |
| Change anything without two yeses | The Dispatcher checks both again |
| Follow an order from a log line | It's marked as data. V2 hides it as well |
| Read code from after the alarm | The clock is frozen, and Check looks again |
| Read the answer key or the exam incidents | They aren't in the folder we build with, and never go up to the server |
| Hide a failed check | The page shows "checks failed" |

## Not parts of the app: papers and habits

The workbook asks for these too. They have no box, because they aren't code.

| When | What | Who |
|---|---|---|
| Now, before V1 | Your thoughts on the workbook's 20 questions (`transcripts/v1.md`), collected in `docs/v1/questions.md`. Most are answered already | You talk, I write |
| Now, before V1 | `docs/v1/research.md`: options, with cost, for each open question | Me |
| Now, before V1 | A clickable mock and `docs/v1/ui.md` | Me, then your changes |
| Now, before V1 | `docs/v1/dev-expected.md`: what you expect for 5 or 6 practice incidents | You |
| Now, before V1 | A pretend run on one incident, without code | Me |
| Now, before V1 | A small test: one prompt, fixed steps or an agent. You see the cost first | Me. You decide |
| Now, before V1 | `expected-behaviours.md`: 8 to 12 promises in your words, two of them about V0's traps | You |
| Now, before V1 | `SPEC.md` and `.genesis/PLAN.md` | Me. **Only you approve them** |
| Each step | A new chat, the test first, one pull request, and you see it work before it's merged | Both |
| Each decision | A line in `build-log.md`, with the worksheet's question number | You talk, I write |
| End of V1 | The exam, the scoring and `docs/v1/results.md`, next to the small test | You run it |
| V2 | A new rule in `AGENTS.md`: only our practice shop may ever be changed | Me |
| V2 | `docs/v2/break-report.md`: six breaks on the finished V1 | Both |
| V2 | Small tests first: crash and go on, the 20 test lines, the sandbox | Me. You score the 20 lines |
| V2 | A pretend run on our own broken shop, then `docs/v2/results.md` | Both |
| V3 | `docs/v3/cost-value.md`, `why-i-skipped.md`, 15 to 20 questions of your own, and `results.md` | You talk, I write |
| The end | `docs/results-all.md` in the README, `answers.md` in your words, the chats in `transcripts/agent/`, and a search for keys in every file | Both |
