# ClipHive Technical Architecture and System Reference

**Repository:** ClipHive  
**Document purpose:** Explain the current application architecture, technology
stack, runtime behavior, media and AI pipelines, user interface, animations,
data model, deployment, and important acronyms.

This document describes the code that exists in the repository. It distinguishes
implemented behavior from optional configuration and future production work.

## 1. Product overview

ClipHive is an AI-assisted livestream clipping and short-form video production
application.

The main journey is:

```text
Creator signs in
    -> adds a livestream/channel or provides a video link/upload
    -> ClipHive imports or records the media
    -> audio is analysed and candidate moments are found
    -> optional AI agents rank and explain moments
    -> selected moments become vertical clips
    -> transcripts and captions can be generated
    -> the creator edits layout, audio, speed, effects, emojis and captions
    -> the clip is approved, scheduled, downloaded or exported
```

The product also includes:

- Caption-style creation and exact video previews.
- Streamer monitoring and VOD discovery.
- AI agent activity feeds and creator-preference learning.
- Trends and hashtag research.
- A browser-based editor project model with versions and rendering.
- Inbox review and a publishing schedule.

Direct automatic posting to social platforms is not generally implemented; the
current hub primarily schedules, downloads, and prepares content.

## 2. High-level architecture

ClipHive is a **modular monolith**:

- One Python/FastAPI application process exposes the HTTP API.
- The same process owns background threads and asynchronous loops for jobs.
- One relational database stores users, jobs, clips, projects, schedules, agent
  events, and trend data.
- Local disk is the working media cache.
- S3-compatible object storage is optional for durable media.
- A separate Next.js application renders the web UI.

```mermaid
flowchart LR
    Browser[Web browser]
    Next[Next.js frontend]
    API[FastAPI API]
    DB[(SQLite or PostgreSQL)]
    Work[Worker pools and async loops]
    Media[Local media working directory]
    S3[(Optional S3-compatible object store)]
    FFmpeg[FFmpeg and HyperFrames]
    Sources[YouTube/Twitch/other media sources]
    AI[Optional OpenAI/Groq/AssemblyAI]
    Trends[YouTube API/manual trend data]

    Browser --> Next
    Next -->|JSON, multipart, bearer JWT| API
    API --> DB
    API --> Work
    Work --> Media
    Media --> FFmpeg
    Work --> Sources
    Work --> AI
    Work --> Trends
    Media <--> S3
    API -->|metadata and statuses| Next
```

### Architectural style

The backend is a stateful application service with:

1. **HTTP/API layer**: FastAPI routers, authentication dependencies, request
   validation, and response schemas.
2. **Domain/data layer**: SQLAlchemy models and database sessions.
3. **Service layer**: media ingestion, clipping, captions, AI, agents, trends,
   editor operations, publishing, and storage.
4. **Execution layer**: thread pools, daemon pools, background asyncio loops,
   and recovery routines.
5. **Infrastructure layer**: FFmpeg, yt-dlp, streamlink, local filesystem,
   optional S3, and external APIs.

This is not currently a Kubernetes, microservice, or event-bus architecture.
Jobs are persisted in the database, but execution is in-process. A production
scale-out design would need a shared queue, distributed locks, and separate
worker processes.

## 3. Backend stack

### Core backend technologies

| Technology | Role |
| --- | --- |
| Python 3.11+ | Backend programming language |
| FastAPI | ASGI web framework and API router system |
| Uvicorn | ASGI server used to run FastAPI |
| Pydantic v2 | Request, response, and settings validation |
| `pydantic-settings` | Environment-variable and `.env` configuration |
| SQLAlchemy 2 | ORM and database access |
| SQLite | Local/default relational database |
| PostgreSQL | Supported hosted relational database target |
| PyJWT | JWT token creation/verification |
| bcrypt | Password hashing |
| `requests` | Synchronous HTTP calls to provider APIs |
| `python-multipart` | Multipart file-upload parsing |
| `pytest` | Backend tests |

### Media and processing technologies

| Technology | Role |
| --- | --- |
| FFmpeg | Audio extraction, probing, cutting, scaling, filtering, encoding, caption burning |
| imageio-ffmpeg | Bundled FFmpeg fallback when a system binary is unavailable |
| yt-dlp | Downloading/listing media from supported platforms |
| streamlink | Live stream capture support |
| faster-whisper | Local speech-to-text fallback |
| Pillow | Raster/image processing, including emoji preparation |
| NumPy | Audio/feature arrays and numerical processing |
| FontTools | Font inspection and font metadata work |
| HyperFrames CLI | Browser/editor composition rendering path |

### Optional AI and external providers

| Provider | Current use |
| --- | --- |
| OpenAI | Optional transcript proofreading, agent provider, AI packaging provider |
| Groq | Optional hosted Whisper, candidate ranking, agent provider, packaging fallback |
| AssemblyAI | Optional explicit transcription provider |
| YouTube Data API | Optional trends/discovery and statistics |
| Twitch APIs/yt-dlp | Streamer discovery and live monitoring, depending on configuration |
| Google Identity Services | Optional Google sign-in exchange |

Claude/Anthropic, xAI Grok, AWS Transcribe, and AWS MediaConvert are not current
runtime dependencies in the repository.

## 4. Backend directory structure

```text
backend/
  app/
    main.py              FastAPI construction, startup/shutdown, router mounting
    config.py            Environment-backed Settings object
    db.py                SQLAlchemy engine, sessions, additive schema repair
    api/                 HTTP routers and endpoint handlers
    core/                Authentication, media, storage, shared infrastructure
    models/              SQLAlchemy database entities and enums
    schemas/             Pydantic request/response models
    services/
      agents/            Scout, Producer, Planner, Publisher and agent events
      ai/                Packaging, proofreading, ranking, context, Groq client
      caption/           ASS subtitles, fonts, emoji layout, burning, previews
      clip/              Detection, cutting, scoring, taste and clip features
      editor/            Composition, effects, SFX, render/export operations
      ingest/            Downloads, recording, source inspection, pipelines
      transcribe/        Local and hosted speech-to-text
      trends/            Collection, scoring, radar, providers and suggestions
    workers/              Background ingestion worker
  tests/                   Backend unit/integration tests and fixtures
  assets/fonts/             Caption and editor fonts
  storage/                  Local media working tree
```

## 5. Application startup and lifecycle

`backend/app/main.py` creates the FastAPI application and registers routers
under `/api`.

At process startup, the lifespan handler:

1. Warns if the JWT secret is still the development default.
2. Initializes tables and additive columns.
3. Recovers interrupted imports, recordings, editor renders, agent runs, and
   storage uploads where supported.
4. Resolves the FFmpeg executable.
5. Seeds caption-style presets.
6. Optionally creates the locked demo account and fixture clip.
7. Starts the ingestion worker.
8. Starts the publisher loop.
9. Optionally starts the trend scheduler.
10. Optionally starts the Scout loop.
11. Optionally resumes pending S3 uploads and starts media eviction.

At shutdown, it stops the worker and cancels background tasks.

The API also mounts:

- `/storage`: local media files, with an S3 redirect fallback.
- `/editor-fonts`: editor font files with cache headers.

The root URL redirects to FastAPI's generated API documentation. `/radar`
redirects to the trends radar endpoint.

## 6. HTTP/API architecture

FastAPI routers are mounted below `/api`.

### Authentication and users

Implemented endpoints include:

```text
POST /api/auth/register
POST /api/auth/login
GET  /api/auth/config
POST /api/auth/google
GET  /api/auth/me
```

The backend returns a bearer JWT. The frontend stores the session locally and
sends the JWT in the `Authorization` header. Every protected route resolves the
current user through a dependency and filters owned records by `user_id`.

The frontend middleware only performs a cookie-presence gate. It is not the
security boundary. The backend JWT validation and ownership checks are the real
authorization boundary.

### Router responsibilities

| Router | Responsibility |
| --- | --- |
| `auth.py` | Registration, login, Google exchange, current user |
| `clips.py` | Clip list/detail, transcripts, thumbnails, captions, context, AI pack |
| `imports.py` | Link imports, uploads, status, retry, more clips, delete |
| `downloads.py` | Download/import helper flows |
| `streamers.py` | Saved channels, search, VOD selection, recording |
| `live.py` | Live status and avatars |
| `studio.py` | Studio preview, clip edits, layout, captions, starring |
| `editor.py` | Projects, assets, composition, chat, effects, SFX, emoji, versions, render |
| `styles.py` | Caption styles, fonts, preview render, ASS import |
| `agents.py` | Agent runs, events, command planning, notifications, profile |
| `inbox.py` | Review, approve/reject/restore, scheduled posts |
| `hub.py` | Ready clips and downloads |
| `trends.py` | Trends, radar, hashtags, collection jobs, apply-to-clip |

Pydantic schemas define the public API contract so internal SQLAlchemy objects
are not returned directly.

## 7. Database architecture

`db.py` creates a SQLAlchemy engine from `DATABASE_URL`.

- `sqlite:///...` is used locally.
- `postgres://` and `postgresql://` values are converted to the psycopg 3
  SQLAlchemy dialect for hosted PostgreSQL.
- SQLite enables `check_same_thread=False` because background work can use
  separate threads.
- Hosted PostgreSQL uses `pool_pre_ping` to detect idle-connection failures.
- `SessionLocal` creates a session per request or worker operation.
- `get_db()` is the FastAPI dependency that closes sessions after requests.

The current schema approach is additive:

```text
Base.metadata.create_all()
    + inspect existing columns
    + ALTER TABLE for known missing columns
```

This is suitable for the current prototype but is not a replacement for a
versioned migration system. Production should use Alembic migrations,
transaction-safe schema deployment, and a shared database with proper locking.

### Main entities

| Entity/table | Purpose |
| --- | --- |
| `users` | Account identity, password/Google identity, profile data |
| `streamers` | A user's monitored platform channel |
| `streams` | A recorded/live broadcast lifecycle |
| `import_jobs` | One link/upload/VOD processing job |
| `clips` | A selected or generated media moment |
| `caption_styles` | Reusable caption configuration and options |
| `posts` | Approval, schedule, and platform-post state |
| `editor_projects` | Saved browser/editor composition |
| `editor_versions` | Version snapshots for editor undo/restore |
| `agent_runs` | One agent execution |
| `agent_events` | Thoughts, tool calls, results, and decisions |
| `notifications` | User-facing activity reminders |
| `creator_feedback` | Rejections, edits, and preference signals |
| `creator_profiles` | Summarized creator taste used by Producer |
| `trends` | Legacy/simple trend records |
| `trend_videos` | Discovered trend videos |
| `video_metric_snapshots` | Time-based view/like/comment snapshots |
| `hashtags` | Normalized hashtag records |
| `video_hashtags` | Many-to-many video/hashtag relationship |
| `trend_scores` | Computed hashtag/trend scores |
| `collection_jobs` | Trend collector status, quota, and errors |

Typical ownership relationships are:

```text
User
 ├── Streamer ──< Stream
 ├── ImportJob ──< Clip
 ├── CaptionStyle
 ├── EditorProject ──< EditorVersion
 ├── AgentRun ──< AgentEvent
 ├── CreatorFeedback
 ├── CreatorProfile
 └── Clip ──< Post
```

## 8. Import and media pipeline

### Link import

Link imports are designed to avoid downloading an entire long VOD when only a
few moments are needed:

1. Normalize and validate the source URL.
2. Probe the media metadata.
3. Download audio for analysis, optionally limited by
   `MAX_IMPORT_MINUTES`.
4. Detect candidate moments from audio/loudness.
5. Optionally transcribe and rank the candidates.
6. Fetch only selected high-definition sections.
7. Cut vertical clips with FFmpeg.
8. Persist `Clip` rows and job progress.
9. Generate previews/thumbnails as requested.
10. Optionally upload finished media to S3.

#### Long VODs and unreliable connections

A 10-hour Twitch VOD's audio track is about 700 MB, split into roughly 3,500
small HLS pieces, so how it's downloaded decides whether an import takes
minutes or fails after hours (`services/ingest/downloader.py`):

- **The whole audio track always uses yt-dlp's native downloader.** It fetches 8
  pieces at a time on Twitch and Kick, retries each piece with backoff (1, 2, 4,
  8, then 15 seconds), and resumes from its `.ytdl` state file after a failure.
  Measured on a 9 h 48 m VOD, this ran at about 45 MB/min. The previous path, a
  single-connection ffmpeg range fetch with no retries and no resume, ran at
  about 1.5 MB/min and died on the first network blip.
- **A ranged ffmpeg fetch is used only to take the first `MAX_IMPORT_MINUTES` of
  a VOD longer than 4 hours.** HD sections of chosen moments also use it, since
  they're short.
- **A dropped connection raises `NetworkError`.** The pipeline then waits 30
  seconds and resumes, up to 3 times (`pipeline._resuming`), before the project
  fails. "Try again" keeps the partial files, so it resumes too.
- **YouTube keeps single-stream downloads and its polite request pacing**
  (`youtube_guard`).
- **Hours of audio aren't transcribed whole.** Groq transcription goes in 1-hour
  chunks (its upload cap is 25 MB), and sources longer than
  `FULL_TRANSCRIPT_MAX_MINUTES` are ranked by loudness plus per-moment
  transcripts.
- **Project folders can outlive their project.** SQLite reuses the ids of
  deleted rows. At the start of every run, files in the project folder older
  than the project itself are deleted (`pipeline.drop_stale_files`), so a new
  project can't inherit an old one's audio, sections or cached studio analysis.

Recording a live stream and importing a long VOD at the same time share one
connection. On a home connection the live recording, which is continuous HD
video, can starve the import.

### Upload import

Uploads already exist locally:

1. Validate multipart data and size limits.
2. Save the source under the job directory.
3. Probe duration and media tracks.
4. Analyse the source.
5. Select/cut clips.
6. Persist clip metadata and files.

### Recovery and idempotency

Import work is submitted to a daemon worker pool rather than being performed
inside the HTTP request. Job state is persisted so a restart can:

- Reuse downloaded audio.
- Reuse fetched sections.
- Reuse already-cut clips.
- Requeue unfinished jobs.
- Repair clips whose clean cut exists but whose caption step failed.

The worker has cancellation events. FFmpeg watchers terminate active work when a
job is cancelled.

### Live recording

The stream monitor:

- Polls active streamers at the configured interval.
- Checks whether each channel is live.
- Records broadcasts in fixed segments.
- Uses a recorder pool for concurrent broadcasts.
- Uses a single cutter executor for CPU-heavy segment processing.
- Creates clips as segments finish, so a live broadcast can produce clips before
  the stream ends.
- Stops on user request, stream end, or `MAX_STREAM_HOURS`.
- Marks interrupted recordings failed during recovery.

Each finished segment goes through the Producer agent, the same as an import
(`ProducerJob` with `stream_id`, `offset_s` and `brief.origin = "live"`). The
segment is transcribed, moments are judged by what's said, each cut runs from
setup to payoff, and every clip is packaged and finished (see
[Finishing clips](#finishing-clips)). A quiet segment (break screen, menus) may
produce no clips: for live segments the agent may cut nothing, and then there is
no loudness fallback. Clips store broadcast times, so `start_s` is where the
moment happened in the stream. Before November 2026, segments were cut as fixed
30 s windows around the loudest second, with no transcript or packaging. The
Inbox's "Finish them" button (`POST /api/inbox/finish`) gives clips made that way
context, hooks and captions, one at a time.

### Clip length

`clip_seconds` on a project, or `SEGMENT_CLIP_SECONDS` for live recordings, is
read by `services/clip/lengths.py`:

| Value | Shown as | Range |
| --- | --- | --- |
| 0 (default) | Auto | 15-60 s, as long as the moment needs |
| up to 30 | Up to 30s | N/3 to N s |
| more than 30 | 30s-1min (60) | N/2 to N s |

The detectors scan with a window from the rule. With a model, the agent chooses
each cut inside the range, told to end only after the payoff and the reaction.
Without one, `complete_moment` stretches the detector's window to the whole
stretch of talk around it (stretches end at a silence of 1.2 s or more) plus a
1.5 s beat for the reaction. `refine_bounds` then lands both cuts on sentence
edges.

## 9. Highlight detection and AI agents

### Baseline detector

The baseline detector uses media/audio features to propose moments. It can run
without hosted AI and is the reliability fallback.

### Producer agent

The Producer receives a `ProducerJob` and uses a shared tool-calling loop:

1. List candidate moments.
2. Read candidate transcripts.
3. Read trend context.
4. Reject weak moments with reasons.
5. Select or adjust cut points.
6. Cut and package selected clips.
7. Finish with a summary.

The candidate pool is intentionally larger than the requested output count,
normally about three times as many candidates, up to a configured maximum.
Existing clip windows and creator taste can exclude already-used moments.

### Planner agent

The Planner converts natural language such as “make three funny clips from my
last stream for Shorts” into a validated command plan:

- Source
- URL or streamer
- Number of clips
- Duration
- Mood
- Platform
- Caption style
- Layout

If no model is available, a deterministic heuristic parser is used.

### Scout agent

Scout checks monitored channels for new VODs. It remembers the newest seen
video, avoids repeatedly importing the same item, and can enqueue imports.

### Publisher agent

Publisher reacts to approved clips by preparing captions and creating scheduled
post records according to the configured platform slots. The current product
supports schedule/export workflows; direct platform publishing requires
approved platform applications and is not generally complete.

### Learning loop

Creator feedback is recorded when the user:

- Rejects a clip.
- Changes caption styles.
- Edits titles or hashtags.
- Stars a clip.

The learning service summarizes those signals into a creator profile. Producer
reads that profile in later runs.

## 10. Transcription, AI, and fallback behavior

### Local transcription

`faster-whisper` loads lazily and caches a Whisper model in the process.
FFmpeg first decodes the source into mono 16 kHz PCM audio. The model returns
word timestamps and confidence estimates.

This has no per-minute vendor invoice, but it consumes worker CPU, memory,
storage, and time.

### Groq

When `GROQ_API_KEY` exists, the OpenAI-compatible client points at Groq's base
URL. Groq can provide:

- Hosted Whisper transcription.
- Candidate transcript ranking.
- Agent tool calls.
- AI-generated titles, descriptions, and hashtags.

### OpenAI

When `OPENAI_API_KEY` exists, OpenAI can provide:

- Agent tool calls.
- AI packaging.
- Low-confidence transcript proofreading.

Proofreading only runs when words are below the confidence threshold; it does
not rewrite every transcript.

### AssemblyAI

AssemblyAI is an explicit transcription option. It uploads audio, submits a
transcription job, polls for completion, and maps word timestamps back into
ClipHive's schema. On failure, the main transcription path can fall back to
local Whisper.

### Provider selection

```text
Transcription:
  explicit AssemblyAI + key -> AssemblyAI
  otherwise Groq + key     -> Groq Whisper
  otherwise                -> local faster-whisper

Agent:
  provider=openai + key     -> OpenAI
  provider=groq + key       -> Groq
  provider=auto             -> OpenAI first, then Groq
  no key                    -> deterministic pipeline/fallback
```

Claude and xAI Grok are not wired into the current application.

## 11. Caption system

The caption pipeline is designed to keep the preview and final burn close to
identical.

1. Transcript words contain text, start time, end time, and confidence.
2. A caption style contains font, size, color, outline, position, animation,
   casing, and style options.
3. `ASSGenerator` converts timed words into Advanced SubStation Alpha (ASS)
   subtitle events.
4. FFmpeg/libass burns ASS subtitles into the video.
5. Emoji are rendered separately because libass does not reliably render
   full-color emoji.
6. Emoji overlays are composed between the video and subtitle layers.
7. Preview output uses the same generator and burn path at a smaller resolution.

### Finishing clips

With `FINISH_CLIPS=true` (the default), the Producer finishes every clip before
it reaches the Inbox (`services/clip/finish.py`, applied in
`process_clip_captioning`). The clean cut stays as `raw_file_path`, so finishing
again never stacks effects or loses quality. Each part can be switched off per
clip in the Inbox; the choice is saved as `context_json.finish`.

- **Captions** are burned in the style packaging chose. The styles include Podcast
  Bold (yellow spoken word) and Red Box (the spoken word on a red box).
- **Text hook:** the context engine's `text_hook` is drawn for the first 3 s as
  black words on a white rounded box near the top. Emoji are left out on screen,
  because libass can't draw them; they stay in the post caption.
- **Sound effects** come from the built-in library (`services/editor/sfx.py`, made
  in code, no licensing). There is a whoosh as the hook lands, then one payoff
  sound on the loudest moment after the hook. The sound depends on the moment:
  a record scratch for a fail, a boom for a reaction, a bass drop for a clutch.
  At most two pops land on hype words. The plan is saved as `context_json.sfx_plan`.
- **Swear words** in the captions and hook are masked by default (`f**ck`,
  `sh**t`, `a**hole`) by `services/caption/censor.py`. Whole-word rules leave
  "class", "cockpit" and "Mississippi" alone. The audio is not changed. The Inbox
  shows the switch only for clips whose transcript has swearing (`InboxClip.swearing`).

### Hooks and context

The context engine (`services/ai/context_engine.py`) writes these fields for each
clip, alongside the title, hashtags and caption style:

- `why_clipped`: what happens, and why it's worth posting.
- `hook_type`: one of the formats in `services/ai/hooks.py` (story setup, wait for
  it, reaction, POV, quote, disbelief, fail, hot take, question, relatable, stakes,
  callout).
- `text_hook`: the words on screen for the first seconds.
- `caption_hook`: the post's caption line, which leads the caption when the
  publisher schedules a post.

The model reads the hook library with examples. When the trends collector has
data (from the official YouTube Data API; nothing is scraped), it also reads the
titles of the most-viewed recent Shorts, for tone only. Without a model,
`fallback_hooks` fills a template that suits the kind of moment. The Inbox filters
clips by kind of moment, mood, length and hook format.

### ASS

ASS means **Advanced SubStation Alpha**, a subtitle format with:

- Per-event timing.
- Font and style declarations.
- Positioning.
- Outline and shadow.
- Transform tags and animation effects.

### Caption animations

Caption animation types are represented by backend enums and style options.
The generator can create timed word events and apply effects such as pop,
slide, bounce, shake, and emphasis to configured words. The exact final visual
is encoded by FFmpeg/libass rather than by the browser.

The browser caption preview can also animate representative caption layers with
CSS. It is a user-interface preview; the final export is generated server-side.

### Emoji rendering

The backend emoji renderer:

- Identifies emoji in caption text.
- Resolves a compatible font/image representation.
- Renders transparent overlay assets with Pillow.
- Adds timed overlay inputs and FFmpeg filter chains.

## 12. Editor architecture

The editor has two related layers:

1. **Studio clip editing**: quick changes to an imported/generated clip.
2. **Editor projects**: persisted composition with assets, captions, effects,
   audio, SFX, versions, and render requests.

Supported editor operations include:

- Layout: fill/zoom or blur/full-frame.
- Speed changes.
- Volume/mute/amplification.
- Color filters.
- Caption style and vertical position.
- Timeline/moments.
- Text/caption layers.
- Visual effects.
- Automatic effects suggestions.
- Sound effects suggestions.
- Emoji suggestions.
- AI editor chat.
- Version snapshots and restore.
- Render/export.

The frontend uses `@hyperframes/player` and `mediabunny` for browser-side
media/editor functionality. The backend contains composition and render
services for durable export behavior.

How the two layers behave:

- **Studio cuts return as soon as the video is cut.** The transcript and AI
  title/hashtags are written in the background afterwards
  (`studio._finish_new_clip`). A caption burn requested at the same moment waits
  on the same per-clip lock (`services/clip/clip_locks.py`) and reuses that
  transcript, so a clip is never transcribed twice.
- **A clip's edit settings live in `clips.context_json`** (`speed`, `volume`,
  `color_filter`, `caption_position_y`, plus a chosen `thumbnail`), next to the
  AI context. Re-captioning merges new context in rather than replacing the
  object, and a layout switch re-cuts with the clip's speed, volume and filter.
- **Colour grades run at source size**, before the frame is scaled up to
  1080x1920 (`cutter.build_vf`). On a 1080p source this halves the cost of the
  RGB-based "cool" and "warm" grades.
- **Exports need Node.js 22+ and `ffprobe`.** HyperFrames (run via `npx`) probes
  media with `ffprobe`, which the bundled imageio-ffmpeg lacks. The renderer is
  pointed at the app's own binaries through `HYPERFRAMES_FFMPEG_PATH` and
  `HYPERFRAMES_FFPROBE_PATH`. `ffprobe` is found via `FFPROBE_PATH`, `PATH`,
  next to ffmpeg, or in `backend/bin/` (`scripts/get_ffprobe.py` on Windows).
  If either is missing, the API logs it at startup and exports fail in about a
  second instead of after building the render folder.

## 13. Frontend stack

### Core technologies

| Technology | Role |
| --- | --- |
| TypeScript | Static typing for UI, API models, and helpers |
| React 19 | Component model and client-side interactivity |
| Next.js 15 | App Router, routing, build, middleware, rewrites |
| Tailwind CSS 4 | Utility styling through the PostCSS plugin |
| ESLint 9 | Linting and design-rule enforcement |
| `@hyperframes/player` | Editor/player integration |
| `mediabunny` | Browser media primitives used by editor surfaces |
| `next/font` | Geist sans and mono font loading |

### Frontend directory structure

```text
frontend/
  app/
    layout.tsx              Root providers, metadata, fonts, theme injection
    page.tsx                Landing/dashboard entry
    (auth)/                 Login and registration routes
    dashboard/              Overview
    create/                 Import and natural-language creation flow
    studio/                 Studio project and clip editing
    editor/                 Full editor route
    captions/               Caption-style designer
    trends/                 Trend intelligence
    radar/                  Radar alias/route
    streamers/              Channel and live monitoring
    inbox/                  Review and approval
    hub/                    Ready clips and publishing hub
    agents/                 Agent activity and profile
    hive/                   Brand/visual experience
    globals.css             Global tokens, utilities, animations, responsive rules
  components/
    agents/                 Agent feed, planner, notifications
    auth/                   Login/register/Google sign-in
    captions/               Caption preview and style controls
    clips/                  Clip tiles, shelves, dialogs, detail sheets
    editor/                 Timeline, inspector, preview, tabs
    effects/                Decorative visual backgrounds and reveals
    hive/                   Bee and hive visual components
    shell/                  Auth gate, navigation shell, onboarding
    studio/                 Clip editor, scrubber, social research
    trends/                 Radar and hashtag research
    ui/                     Buttons, fields, panels, icons, notices, tokens
  lib/
    api.ts                  Fetch wrapper, errors, URL construction
    auth.tsx                Auth context and session restoration
    session.ts              Browser token/session persistence
    routes.ts               Navigation groups and route matching
    editor.ts                Editor API types/helpers
    imports.ts               Import and studio types/helpers
    captions.ts              Caption types/helpers
    theme-mode.tsx           Light/dark preference provider
    tour.ts                  Onboarding state
    usePersistentState.ts    Local persistent UI state
  middleware.ts              Cookie-presence route gate
  next.config.ts             Rewrites, redirects, image remote patterns
```

## 14. Next.js request and rendering model

Next.js App Router uses the `app/` directory for route segments and layouts.
Pages that need browser state or event handlers use `"use client"`.

The root layout:

1. Loads Geist fonts with `next/font`.
2. Injects initial theme CSS before hydration.
3. Installs `ThemeModeProvider`.
4. Installs `AuthProvider`.
5. Wraps content in `ShellGate`.

`next.config.ts` rewrites:

```text
/api/*     -> backend /api/*
/storage/* -> backend /storage/*
/api/radar -> backend /api/trends/radar
```

This lets the browser use same-origin-style paths in development or deployment
while the frontend forwards requests to the backend.

The middleware:

- Redirects unauthenticated app routes to `/login`.
- Redirects signed-in users away from login/register.
- Does not validate the JWT itself.
- Excludes static assets and Next internals.

## 15. Frontend API and state management

`frontend/lib/api.ts` is the shared fetch wrapper.

It:

- Builds URLs from `NEXT_PUBLIC_API_URL`.
- Serializes plain objects and arrays as JSON.
- Sends `Authorization: Bearer <token>` when a session exists.
- Sends `FormData`, `Blob`, and strings without forcing JSON.
- Converts backend errors to `ApiError`.
- Clears the session and redirects on a 401.
- Hides technical error text from users and logs details to the console.

The frontend mostly uses React state primitives:

- `useState` for form and view state.
- `useEffect` for loading, subscriptions, keyboard events, and restoration.
- `useMemo` for derived values and context objects.
- `useCallback` for stable event handlers.
- `useRef` for cancellation, DOM references, and one-shot guards.
- Local storage helpers for user interface preferences.

There is no Redux, Zustand, or Apollo client in the current stack.

### Keeping users' data use low

Many users are on metered mobile data, so pages avoid downloading video nobody asked to watch:

- **Tiles show posters, not videos.** `MediaTile` and `VideoThumb` load a small JPEG from
  `GET /api/posters/storage/...` (about 20 KB, made once from the frame at 0.5 s and cached
  under `storage/posters/`). A `<video preload="metadata">` tile pulled about 4 MB: a 12-clip
  grid measured 51.5 MB, against 0.26 MB with posters. The clip itself only loads on a mouse
  hover (to play silently) or when it's opened. Touch devices never load it from the grid. If a
  poster can't be made (an outside URL, an unreadable file) the tile falls back to the video.
- **Polling stops in background tabs.** `useVisibleInterval` runs a page's refresh only while
  the tab is visible, and refreshes once when it comes back. It covers the notification bell
  (on every page), Hub, Create, Hive, Streamers and the studio preview.
- **The Hub polls a lean list.** `GET /api/clips?transcripts=false` leaves out word lists
  (about 87% of the response). The open clip's words are fetched once with `GET /api/clips/{id}`.
- API responses are gzipped by Caddy in production. Media is served with range requests and
  cache headers (`app/core/static_cache.py`), so replays and revisits aren't downloaded again.

## 16. Authentication flow

```text
Register/login form
    -> POST /api/auth/register or /api/auth/login
    -> backend verifies password or Google identity
    -> backend returns JWT + user
    -> AuthProvider writes browser session
    -> all API calls attach bearer token
    -> /api/auth/me confirms session after reload
```

Google sign-in is an identity-token exchange. The frontend receives a Google
credential, sends it to the backend, and the backend creates or finds the
ClipHive user.

The browser session is not a server-side session store. Logout clears local
session state. Token expiry/revocation is detected when the backend returns 401.

## 17. Design system and styling

The design system has a single source of truth in `frontend/theme.ts`.

### Design tokens

Tokens are emitted as CSS custom properties:

- Color roles: paper, surface, ink, line, brand, success, warning, danger.
- Radius roles: small, medium, large, extra-large, pill.
- Glow/shadow roles: soft, strong, focus ring.
- Motion roles: fast/base/slow durations, easing curves, lift and press scales.
- Typography roles: sans, display, mono, body, meta, fine.

`themeToCss()` writes light and dark variables to `:root` and
`:root[data-theme="dark"]`.

The UI uses semantic roles instead of arbitrary Tailwind palette values. The
design lint script checks that components do not introduce unapproved color
literals.

### Tailwind CSS

Tailwind 4 is connected through `@tailwindcss/postcss`.
`globals.css` maps semantic CSS variables to Tailwind utilities. The built-in
palette, radii, and shadows are intentionally reset so the application uses its
own design tokens.

Reusable UI primitives include:

- `Button`
- `Field`
- `Input`
- `Panel`
- `Notice`
- `Badge`
- `StatusBadge`
- `Segmented`
- `Select`
- `Icon`
- `PageHeader`
- `ThemeSwitch`
- `ResizeHandle`

## 18. Animation and motion architecture

There are no Framer Motion or GSAP dependencies in the current frontend.
Animations are mainly CSS keyframes, CSS transitions, transforms, opacity, and
small React effects.

### Global CSS keyframes

| Animation | Purpose |
| --- | --- |
| `fx-drift` | Moves decorative blobs with 3D translation and scale |
| `fx-float` | Floats decorative shapes vertically with a tilt |
| `fx-marquee` | Continuously translates a horizontal track |
| `fx-rise` | Fades and moves content upward into view |
| `fx-reveal` | Transition-based scroll/visibility reveal |
| Caption animation keyframes | Browser caption-preview pop, slide, bounce, shake, and related motion |

### Motion implementation details

- `transform` and `opacity` are preferred because they are compositor-friendly.
- `will-change: transform` is used for continuously moving decorative elements.
- `tactile` adds a hover lift and pressed scale to interactive controls.
- Hover rules are wrapped in `(hover: hover)` so touch devices do not receive
  fake hover behavior.
- `transition` durations come from motion tokens.
- Staggered entrances use `--i * --motion-stagger`.
- Blob positions, sizes, delays, durations, and directions use CSS variables.
- Decorative effects can be frozen with `data-fx-paused`.

### Reduced motion

The application checks `prefers-reduced-motion: reduce` in visual surfaces such
as the Hive experience. CSS also disables or simplifies motion in reduced-motion
media rules. This reduces vestibular and battery impact.

### JavaScript-driven animation

React is used only where the animation needs application state or browser
measurement, for example:

- `requestAnimationFrame` scheduling.
- Sidebar resizing.
- Scrubbing and timeline position.
- Onboarding-tour focus and step changes.
- Pausing effects when offscreen or low-budget.

The editor preview uses media timing rather than CSS alone.

## 19. Responsive behavior and accessibility

The shell has separate desktop and mobile navigation behavior:

- Desktop: sticky resizable/collapsible sidebar.
- Mobile: top bar and bottom/tab navigation.
- Full-bleed editor pages hide the ordinary mobile shell.

Accessibility practices in the current UI include:

- `aria-label` and `title` text on icon-only controls.
- `aria-current` for active navigation.
- Visible `:focus-visible` rings.
- Keyboard shortcut `Ctrl+B`/`Cmd+B` for sidebar collapse.
- Safe-area padding for mobile devices.
- Minimum control heights and typography floors.
- Reduced-motion handling.
- Semantic headings, forms, labels, and buttons.

## 20. Trends and research subsystem

The trends subsystem supports:

- Hashtag pages and normalization.
- Trend radar.
- Video discovery.
- Metric snapshots.
- Pattern/suggestion calculations.
- Manual TikTok CSV import.
- Optional YouTube Data API collection.

YouTube collection is guarded by an explicit approval flag because aggregating
cross-channel metrics and deriving trend scores can create policy issues. A key
alone does not enable collection.

The social-search studio panel uses yt-dlp to inspect public YouTube pages for
research. It is a prototype and is not the same thing as an official TikTok
trends API.

## 21. Storage architecture

### Local filesystem

The local storage tree contains:

```text
storage/
  imports/<job-id>/
  streams/<stream-id>/
  clips/
  subtitles/
  caption_previews/
  editor/
  posters/        # tile thumbnails, mirroring the video's path (a cache: safe to delete)
```

FFmpeg, yt-dlp, and editor renderers require real local files, so local disk is
always the active working cache.

### S3-compatible object storage

When `S3_BUCKET` is configured:

- Finished files are queued for background upload.
- Marker files under `.s3-pending` survive a crash or redeploy.
- Unchanged files are not uploaded again.
- Missing local files are downloaded on first use.
- `/storage` can redirect to a public or presigned object URL.
- Old local copies can be evicted after `S3_KEEP_LOCAL_HOURS`.
- Deletes remove both local and remote copies.

The design works with AWS S3 and compatible services such as R2, B2, or MinIO
when the endpoint and credentials are configured.

## 22. Deployment

### Current documented deployment shape

The repository documents:

```text
Frontend: Vercel or Next.js hosting
Backend: AWS EC2 in the live plan, Render blueprint as an alternative
Database: SQLite for prototype, PostgreSQL for hosted production
Media: S3-compatible object storage
```

The checked-in `render.yaml` describes a Render alternative:

- Python web service.
- Uvicorn start command.
- Persistent disk for database/cache/work files.
- Optional S3 environment variables.
- One import worker on a small instance.

The deployment comments state that the live API target is AWS EC2 plus Vercel;
Render is kept as an alternative blueprint.

### Production deployment requirements

Before treating the system as a high-availability service, add:

- PostgreSQL rather than SQLite.
- Alembic migrations.
- Separate API and media-worker processes.
- A durable queue such as SQS, Redis/Celery, or an equivalent.
- Distributed job locks.
- Process supervision and automatic restart.
- Structured logs and metrics.
- Error tracking and alerts.
- Object-storage lifecycle policies.
- Rate limiting and abuse controls.
- Secret manager integration.
- Database backups and restore testing.
- Signed media URLs and least-privilege storage IAM.

## 23. Configuration concepts

Configuration is loaded from environment variables and `.env` files through
Pydantic Settings. Important groups include:

| Group | Examples |
| --- | --- |
| Database/auth | `DATABASE_URL`, `JWT_SECRET`, token expiry |
| CORS | `CORS_ORIGINS` |
| Media | `STORAGE_DIR`, `FFMPEG_PATH`, upload/import limits |
| Stream monitor | poll interval, segment size, recording workers |
| AI | OpenAI/Groq/AssemblyAI keys and model names |
| Agents | provider, model, steps, time limit |
| Trends | YouTube key, approval gate, regions, keywords |
| Social auth | Google, TikTok, YouTube, Instagram, X credentials |
| S3 | bucket, region, endpoint, credentials, local retention |
| Editor | HyperFrames version and render quality |

Secrets must stay in the backend environment and must never be committed to the
repository or sent to the frontend bundle.

## 24. Testing and quality checks

Backend tests live under `backend/tests` and include:

- Agents.
- Avatars.
- Captions.
- Cutter.
- Downloader formats.
- Editor effects and SFX.
- Emoji.
- Groq AI.
- Radar.
- Social search.
- Studio edit.
- Trends.

The frontend checks are:

```text
npm run typecheck
npm run lint
npm run build
```

`npm run lint` also runs `scripts/check-design.mjs`, which enforces design-system
rules such as color-token usage.

Backend checks are:

```text
python -m pytest
```

Provider tests use fixtures and fake/scripted model behavior where possible.
The default suite is not a guarantee that live provider credentials, rate
limits, platform terms, or production concurrency are correct.

## 25. Important limitations and technical debt

1. In-process worker pools do not scale safely across multiple backend
   instances.
2. SQLite is not an appropriate high-concurrency production database.
3. `create_all` plus additive columns is not a complete migration strategy.
4. Long FFmpeg jobs can compete with API work on the same instance.
5. Hosted AI retries can multiply spend without a per-user budget.
6. The final cost of a clip depends strongly on source analysis and download
   traffic, not just final duration.
7. The S3 layer improves durability but does not itself provide CDN access
   control or retention policy.
8. YouTube/other platform integrations are subject to terms, quotas, cookies,
   authentication, and bot checks.
9. Trend-derived metrics require policy approval and data retention controls.
10. Direct TikTok/YouTube/Instagram/X posting is not a complete universal
    publishing integration.
11. There is no visible billing/credit ledger implementation in the current
    source inventory; the credit model is a product/pricing plan, not yet a
    fully implemented payments subsystem.
12. No payment processor integration, subscription lifecycle, tax calculation,
    or entitlement service is documented as implemented here.

## 26. Acronym glossary

| Acronym | Meaning |
| --- | --- |
| AI | Artificial Intelligence |
| API | Application Programming Interface |
| ASGI | Asynchronous Server Gateway Interface |
| ASS | Advanced SubStation Alpha subtitle format |
| AWS | Amazon Web Services |
| CDN | Content Delivery Network |
| CORS | Cross-Origin Resource Sharing |
| CPU | Central Processing Unit |
| CSS | Cascading Style Sheets |
| CSV | Comma-Separated Values |
| DB | Database |
| EBS | Elastic Block Store, AWS attached disk |
| FFmpeg | Multimedia framework for decoding, filtering, and encoding media |
| FPS | Frames Per Second |
| GPU | Graphics Processing Unit |
| HLS | HTTP Live Streaming |
| HTTP | Hypertext Transfer Protocol |
| JWT | JSON Web Token |
| JSON | JavaScript Object Notation |
| ORM | Object-Relational Mapper |
| PCM | Pulse-Code Modulation, raw digital audio sample format |
| REST | Representational State Transfer style of HTTP API design |
| S3 | Simple Storage Service, commonly used object-storage API/model |
| SFX | Sound Effects |
| SQL | Structured Query Language |
| SQLite | Embedded file-based SQL database |
| SSR | Server-Side Rendering |
| ASR | Automatic Speech Recognition |
| UI | User Interface |
| URL | Uniform Resource Locator |
| VOD | Video On Demand |
| XSS | Cross-Site Scripting |

## 27. One-minute explanation

ClipHive is a Next.js and React web application backed by a Python FastAPI
service. The browser calls authenticated JSON endpoints. The API stores users,
jobs, clips, editor projects, posts, agent events, and trends in SQLAlchemy
models backed by SQLite locally or PostgreSQL in production. Media is processed
by background worker pools using FFmpeg, yt-dlp, streamlink, and local or hosted
speech-to-text. Optional OpenAI and Groq agents help select moments, proofread
captions, and generate social packaging. Captions are represented as timed ASS
subtitles and burned into video by FFmpeg, with separate Pillow emoji overlays.
The frontend uses Next.js App Router, React client components, Tailwind CSS 4,
semantic CSS variables, and CSS keyframes/transitions for responsive UI motion.
Local disk is the working cache; S3-compatible storage can provide durable
media. The current build is a modular monolith and needs a durable queue,
database migrations, separate workers, observability, and billing before it is
ready for high-scale production.

