# ClipHive Cost Model

**Planning date:** 24 October 2026  
**Currency:** USD  
**Purpose:** A simple, defensible cost model for the two-day free trial and paid
credit plans.

This document separates:

1. Provider usage costs (AI, transcription, storage, delivery).
2. Shared monthly infrastructure (the application and database).
3. Customer pricing and gross profit.

AWS and AI providers do not charge a universal fixed amount per ClipHive video.
The actual bill depends on source-video duration, whether a source is processed
again, output resolution, AI provider, retries, storage, and downloads. The
numbers below are planning allowances, not invoices or provider guarantees.

## Executive answer

### ClipHive credits

| Finished output | Credits |
| ---: | ---: |
| 15 seconds | 1 |
| 30 seconds | 2 |
| 60 seconds | 4 |

The formula is:

```text
credits = ceiling(final video seconds / 15)
```

The proposed customer price is:

```text
1 credit = $0.20
```

For internal planning, reserve **$0.10 per credit** for usage and retain
approximately **$0.10 per credit as gross margin** before shared infrastructure,
payment fees, tax, support, and refunds.

### Two-day trial

Each day, one user can create:

- 1 x 15-second video = 1 credit
- 1 x 30-second video = 2 credits
- 1 x 60-second video = 4 credits

That is **7 credits per day**, **14 credits over two days**, and a maximum
internal usage allowance of **$1.40 per fully used trial**.

The trial must be capped at 14 credits, must not roll over, and should require
email verification and one trial per account.

## What is actually wired into the repository

| Provider or component | Current status | What it does |
| --- | --- | --- |
| `faster-whisper` | Default fallback; local | Transcribes audio on the ClipHive worker. No per-minute vendor bill, but uses CPU, RAM, disk, and worker time. |
| Groq | Optional and currently supported | Hosted Whisper transcription; candidate ranking; agent/tool-calling models; AI packaging fallback. |
| OpenAI | Optional and currently supported | Transcript proofreading when uncertain words exist; agent provider; AI packaging fallback. |
| AssemblyAI | Optional and currently supported in code | Transcription when explicitly selected and an AssemblyAI key is configured. |
| Claude / Anthropic | **Not wired** | No Anthropic SDK, key, or client is present in the current application. |
| xAI Grok | **Not wired** | The code uses **Groq**, not xAI Grok. These are different companies and different APIs. |
| AWS Transcribe | **Not wired** | ClipHive does not currently call AWS Transcribe. |
| AWS MediaConvert | **Not wired** | ClipHive currently renders with local FFmpeg/HyperFrames, not MediaConvert. |
| YouTube Data API | Optional | Trends/discovery quota; this is separate from transcription and rendering. |

The application therefore does **not** automatically pay OpenAI, Claude, Groq,
and AWS transcription for every video. Provider selection is conditional.
When no hosted transcription key is available, the code falls back to local
`faster-whisper`.

## Current AI call paths

### Transcription

The current default path is:

```text
GROQ_API_KEY present -> Groq Whisper
otherwise            -> local faster-whisper
```

AssemblyAI is used only when the caller explicitly requests the AssemblyAI
provider and an AssemblyAI key exists. A cloud failure falls back to local
`faster-whisper`.

### Candidate ranking

When `AI_HIGHLIGHTS_ENABLED=true` and a Groq key exists:

1. Groq Whisper transcribes the source once.
2. Groq chat rates up to 15 candidate moments.

Without Groq, ClipHive uses loudness and local processing instead.

### Agent and packaging calls

Depending on configuration:

- OpenAI is selected first in `agent_provider=auto` when `OPENAI_API_KEY` exists.
- Groq is selected otherwise when `GROQ_API_KEY` exists.
- The producer agent can make several tool-calling model turns, up to
  `AGENT_MAX_STEPS` (currently 25) and `AGENT_MAX_SECONDS` (currently 240).
- AI packaging can make one request and one retry.
- OpenAI proofreading is only attempted when there are low-confidence words and
  an OpenAI key exists.

These limits mean that an AI-enabled job can have more than one LLM request.
For financial safety, use a per-job credit cap and record provider, model,
input tokens, output tokens, audio minutes, retries, and final status.

## Provider price reference

Prices change. Re-check the linked provider price page before presenting a new
budget or signing a plan. The figures below are conservative planning rates
for the currently supported model families; they are not a claim that the
provider charges one fixed price per ClipHive video.

| Provider | Service | Planning rate |
| --- | --- | ---: |
| OpenAI | Whisper transcription | about $0.006 per audio minute |
| OpenAI | GPT-4o mini text | about $0.15 / 1M input tokens and $0.60 / 1M output tokens |
| OpenAI | GPT-4.1 mini text | use the current official rate; do not hard-code a judge-facing estimate without checking |
| Groq | Whisper large-v3-turbo | about $0.04 per audio hour |
| Groq | Whisper large-v3 | about $0.111 per audio hour |
| Groq | `openai/gpt-oss-20b` | about $0.075 / 1M input tokens and $0.30 / 1M output tokens |
| Groq | `openai/gpt-oss-120b` | about $0.15 / 1M input tokens and $0.60 / 1M output tokens |
| AssemblyAI | Universal transcription | use the current selected-model rate; budget about $0.15 per audio hour until confirmed in the account |
| Anthropic | Claude API | not a current ClipHive dependency; if added, budget model-specific input/output token prices, not a transcription price |
| xAI | Grok API | not a current ClipHive dependency; obtain a separate xAI API price before enabling it |

Official references:

- [OpenAI API pricing](https://developers.openai.com/api/docs/pricing)
- [Groq pricing](https://groq.com/pricing/)
- [Anthropic API pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- [AssemblyAI pricing](https://www.assemblyai.com/pricing)
- [AWS EC2 pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- [Amazon S3 pricing](https://aws.amazon.com/s3/pricing/)
- [Amazon CloudFront pricing](https://aws.amazon.com/cloudfront/pricing/)
- [Amazon RDS for PostgreSQL pricing](https://aws.amazon.com/rds/postgresql/pricing/)

## Cost per final video

These are two different views and must not be mixed.

### A. Marginal usage-only estimate

Assumptions:

- The source video is already imported.
- The source transcript is reused for multiple clips.
- One final output is rendered with CPU FFmpeg.
- The final output is stored once and downloaded once.
- No large source re-download or full-source re-analysis is charged to the clip.
- The hosted AI path is either disabled or uses the low-cost Groq allowance.

| Finished output | Credits | Internal usage allowance (credit model) | Likely direct usage range |
| ---: | ---: | ---: | ---: |
| 15 seconds | 1 | $0.10 | approximately $0.001-$0.01 |
| 30 seconds | 2 | $0.20 | approximately $0.002-$0.015 |
| 60 seconds | 4 | $0.40 | approximately $0.003-$0.025 |

The **$0.10 per credit** allowance is intentionally higher than the direct
marginal estimate. It provides room for retries, AI calls, storage, delivery,
and imperfect workload estimates. It is not the direct AWS price.

### B. Fully loaded cost

Fully loaded cost includes the shared server, database, monitoring, backups,
idle capacity, and support. It cannot be accurately assigned to a single video
until the number of active users and videos is known:

```text
fully loaded cost/video =
shared monthly infrastructure / monthly successful videos
+ marginal usage cost/video
```

For example, a $150 monthly platform with 300 videos has $0.50 of shared
infrastructure per video. The same platform with 30,000 videos has only $0.005
per video. This is why one-user and 100-user cost-per-video figures are very
different.

## Two-day trial economics

One fully used trial:

| Trial output | Count | Credits each | Credits | Customer price | Internal allowance |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15 seconds | 2 | 1 | 2 | $0 | $0.20 |
| 30 seconds | 2 | 2 | 4 | $0 | $0.40 |
| 60 seconds | 2 | 4 | 8 | $0 | $0.80 |
| **Total** | **6 videos** |  | **14** | **$0** | **$1.40** |

Maximum trial budget:

| New trial users | Maximum credits | Internal usage allowance |
| ---: | ---: | ---: |
| 10 | 140 | $14 |
| 100 | 1,400 | $140 |
| 1,000 | 14,000 | $1,400 |

The business should budget for the **maximum** only if every user can consume
the full allowance. Actual cost will be lower when users do not finish all
exports.

## Paid credit economics

At $0.20 per credit and a $0.10 internal usage allowance:

| Product | Credits | Customer revenue | Usage allowance | Gross margin before fixed costs |
| --- | ---: | ---: | ---: | ---: |
| 15-second output | 1 | $0.20 | $0.10 | $0.10 |
| 30-second output | 2 | $0.40 | $0.20 | $0.20 |
| 60-second output | 4 | $0.80 | $0.40 | $0.40 |

Suggested low-cost packs:

| Pack | Price | Gross margin before fixed costs |
| ---: | ---: | ---: |
| 10 credits | $2 | $1 |
| 25 credits | $5 | $2.50 |
| 60 credits | $12 | $6 |
| 150 credits | $30 | $15 |
| 300 credits | $60 | $30 |

Payment processor fees, VAT/sales tax, refunds, and currency conversion are
not included. For a small low-price product, those fees can materially reduce
the $0.10-per-credit margin.

## Monthly scenarios

These scenarios assume each paid user makes **10 videos per day for 30 days**.
They show usage economics before shared platform overhead.

### One user

| Every video is | Videos/month | Credits/month | Revenue at $0.20/credit | Internal usage allowance | Gross margin before fixed costs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15 seconds | 300 | 300 | $60 | $30 | $30 |
| 30 seconds | 300 | 600 | $120 | $60 | $60 |
| 60 seconds | 300 | 1,200 | $240 | $120 | $120 |

### Ten users

| Every video is | Videos/month | Credits/month | Revenue | Usage allowance | Gross margin before fixed costs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15 seconds | 3,000 | 3,000 | $600 | $300 | $300 |
| 30 seconds | 3,000 | 6,000 | $1,200 | $600 | $600 |
| 60 seconds | 3,000 | 12,000 | $2,400 | $1,200 | $1,200 |

### One hundred users

| Every video is | Videos/month | Credits/month | Revenue | Usage allowance | Gross margin before fixed costs |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 15 seconds | 30,000 | 30,000 | $6,000 | $3,000 | $3,000 |
| 30 seconds | 30,000 | 60,000 | $12,000 | $6,000 | $6,000 |
| 60 seconds | 30,000 | 120,000 | $24,000 | $12,000 | $12,000 |

The table above is intentionally based on the proposed **$0.20 customer
price**. Earlier drafts used $0.10 as the customer price; that would leave no
$0.10 profit allowance.

## Shared AWS infrastructure budget

These are planning bands for an AWS production migration, not provider quotes:

| Scale | Recommended shape | Monthly AWS planning band |
| --- | --- | ---: |
| Pilot / 1 active user | One app/worker server, managed database or carefully managed database, S3, logs, backups | $100-$200 |
| 10 active users | Separate API and worker capacity, queue, managed database, S3, CDN | $200-$500 |
| 100 active users | Autoscaling workers, production database backups, queue, CDN, monitoring, storage lifecycle | $700-$2,000 |

Video delivery can exceed these bands if users repeatedly download large files.
Storage is usually cheaper than delivery. Keeping original source videos
forever is also unnecessary and expensive.

## Data use on the user's connection

Measured 30 November 2026 on real clips and pages. Video processing happens on the server,
so what costs users mobile data is what their browser downloads or uploads.

| What the user does | Data on their connection |
| --- | --- |
| Paste a link (any length of video) | Almost none: the server downloads it. Status refreshes are a few KB, gzipped, only while the tab is visible. |
| Upload a video | The file's size. 4K phone video is shrunk to 1080p in the browser first (about 1/6 of the size); files over 30 minutes go up as they are. |
| Browse a grid of clips (Hub, Inbox, projects, editor) | About 20 KB per tile (a poster image). Before posters, about 4 MB per tile: a 12-clip grid measured 51.5 MB, now 0.26 MB. |
| Watch a clip | The whole clip: median 11 MB per 30 s (3 Mbps), 90th percentile 20 MB, largest 29 MB. Clips are 1080×1920, CRF 22, 160 kbps audio. |
| Download a clip | The clip again (the download is a separate address, so it isn't served from what was watched). |
| Scrub a link project in the studio | About 2.6 MB per minute played (a 240p preview). |
| Keep the Hub open | About 2 KB per 15 s refresh with the lean list (was 28 KB for 58 clips), and nothing while the tab is hidden. |

Server-side downloads (ClipHive's bandwidth in production, the user's own when they run it
locally) are separate:

- Analysis audio: about 100 MB per hour of Twitch VOD (970 MB for a 9 h 48 m stream).
- Each clip: its HD section, about 14 MB on average.
- Live recording: the whole stream at its broadcast bitrate.

Not done yet, by size of saving:

1. A 540p review copy for watching in the app: a median clip would drop from 11 MB to 2.3 MB
   (79% less). The cost is a second short encode per clip and about 20% more storage. The 1080p
   file stays the download.
2. Resumable uploads: today a dropped connection restarts an upload from zero.
3. Downloading a clip that was just watched downloads it a second time.

## Source-analysis charge

Final duration alone does not represent the whole job. Finding a 15-second
moment inside a new two-hour source can be more expensive than rendering a
60-second clip from an already indexed source.

Use a separate charge:

```text
total credits =
final-output credits
+ new-source-analysis credits
+ optional premium-AI credits
```

Initial product rule:

| New source duration | Additional source-analysis credits |
| ---: | ---: |
| Up to 10 minutes | 2 |
| 10-30 minutes | 4 |
| 30-60 minutes | 6 |
| 60-120 minutes | 10 |

The source-analysis charge should be applied once per source and reused for
additional clips from that same source. Do not charge it again when the user
exports another duration from an already indexed source.

## Cost controls before launch

1. Keep local `faster-whisper` as the default while usage is small.
2. Enable Groq only behind a per-user and per-job budget.
3. Do not add Claude or xAI Grok until there is a measured quality reason.
4. Do not call multiple hosted transcription providers for one job.
5. Cache transcripts and candidate analysis by source-file hash.
6. Charge source analysis separately from final clip duration.
7. Cap free trial source duration, file size, and exports.
8. Delete unused trial source files and expire old originals.
9. Store usage events: provider, model, audio minutes, tokens, retries, render
   seconds, storage bytes, delivery bytes, and job outcome.
10. Alert when daily AI spend or delivery bandwidth exceeds the budget.

## Judge-safe explanation

> ClipHive uses a duration-based credit system. A 15-second video uses one
> credit, a 30-second video uses two credits, and a 60-second video uses four
> credits. We propose selling one credit for $0.20 and reserving $0.10 as an
> internal usage allowance, leaving about $0.10 gross margin before shared
> infrastructure. New users receive a two-day trial with one video of each
> length per day: six videos and 14 credits in total. ClipHive currently uses
> local faster-whisper by default, with optional Groq, OpenAI, and AssemblyAI
> integrations. Claude and xAI Grok are not currently part of the application,
> so we do not include imaginary Claude or Grok bills in the current forecast.
> Actual provider cost depends mainly on source-video analysis, AI selection,
> rendering, storage, and downloads, so we measure those separately rather than
> claiming AWS has one fixed price per video.

