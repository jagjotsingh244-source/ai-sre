# AI SRE

When an online shop breaks, this agent finds out why, and proves it. It works like a good car mechanic: not "your brakes are fine", but "I measured the pads, 7 mm, here's the photo."

**[Open the live page](https://ai-sre-736055374166.asia-south1.run.app)**: there's no case to see yet.

**[Open the map](https://jagjotsingh244-source.github.io/ai-sre/)**: click through every part of the design and see how they fit together.

It's still being built. So far there's the server, its settings and the passcode door.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node. Copy `.env.example` to `.env` and fill it in first.

```bash
npm --prefix aisre/dashboard ci && npm --prefix aisre/dashboard run build
uv run uvicorn --factory aisre.foundation.app:create_app --port 8080
```

The tests need no key and cost nothing: `uv run pytest -q`

## The practice shop

Pinecart is a made-up shop with recorded incidents. It comes from a course, and everyone there builds on the same data. Nine incidents are here for practice.

The shop's code and its 63 versions are in one file, `shop.bundle`. After cloning, unpack it once:

```bash
git clone shop.bundle environment/shop
```
