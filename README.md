# AI SRE

When an online shop breaks, this agent finds out why, and proves it. It works like a good car mechanic: not "your brakes are fine", but "I measured the pads, 7 mm, here's the photo."

**No receipt, no claim.** A receipt is the measured number, what's normal, the real log line, and how to measure it again.

> **Where it stands:** planning. The brief, the map and a clickable mock are ready. There's no agent code yet.

![One finished case in the mock](docs/v1/case.jpg)

*A mock, not a running product. The shop's numbers are from the practice records. The AI's part is made up until it really runs.*

## Look around

| | |
|---|---|
| [The brief](docs/brief.md) | What it does, how and why, in two pages |
| [The map](docs/map/README.md) | Every part, and how they fit together |
| [The mock](docs/v1/ui.md) | Every screen. Download the project and double-click `mock/index.html` |
| [The practice incidents](docs/v0/families.md) | Why blaming the newest change is right in only 4 of 9 |
| [The build log](build-log.md) | Every decision, and what was rejected |

## The plan

| | What it does | |
|---|---|---|
| V0 | The practice incidents, solved by hand | Done |
| V1 | Finds the cause with proof, or says "can't tell". It only reads | Next |
| V2 | Tries a fix on a copy, then changes the practice shop after two yeses | Later |
| V3 | Learns from past cases | Later |

## The practice shop

Pinecart is a made-up shop with 13 recorded incidents. It comes from a course, and everyone there builds on the same data. Nine incidents are here for practice. The other four are the exam, so they aren't in this repo.

The shop's code and its 63 versions are in one file, `shop.bundle`. After cloning, unpack it once:

```bash
git clone shop.bundle environment/shop
```
