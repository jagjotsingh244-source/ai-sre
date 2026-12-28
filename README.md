# AI SRE

When an online shop breaks, this agent finds out why, and proves it. It works like a good car mechanic: not "your brakes are fine", but "I measured the pads, 7 mm, here's the photo."

**[Open the live page](https://ai-sre-736055374166.asia-south1.run.app)**: see the saved cases. Starting one needs a passcode.

**[Open the map](https://jagjotsingh244-source.github.io/ai-sre/)**: click through every part of the design and see how they fit together.

It's still being built. So far it takes an alarm, checks it, hides personal data and opens one case for it, even if the same alarm comes twice. In the terminal it also reads an incident's evidence: the numbers, the log lines, what's missing, what changed, and which change can reach what broke. It can't look for the cause by itself yet.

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

The tests need no key and cost nothing. They need Postgres installed, because they start a throwaway one of their own: `uv run pytest -q`

## The practice shop

Pinecart is a made-up shop with recorded incidents. It comes from a course, and everyone there builds on the same data. Nine incidents are here for practice.

The shop's code and its 63 versions are in one file, `shop.bundle`. After cloning, unpack it once:

```bash
git clone shop.bundle environment/shop
```
