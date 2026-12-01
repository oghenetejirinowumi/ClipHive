# ClipHive Feature Document

## 1. Product Overview

ClipHive is an AI-assisted stream clipping and caption studio for turning long-form
streamer and video content into short, vertical social clips.

The application supports:

- Importing videos from YouTube, Twitch, and Kick links.
- Uploading local video files.
- Detecting high-energy moments automatically.
- Cutting selected moments into vertical 9:16 clips.
- Applying layouts, captions, caption styles, and visual treatments.
- Generating titles, hooks, hashtags, and other viral packaging.
- Managing clips in a central hub.
- Downloading Instagram videos for use in the workflow.
- Monitoring configured streamer channels as a product surface.
- Viewing platform trend data and applying trends to clips.

The product is split into:

- **Frontend:** Next.js, React, TypeScript, Tailwind CSS.
- **Backend:** FastAPI, SQLAlchemy, SQLite, FFmpeg, yt-dlp, Whisper, and optional OpenAI integrations.
- **Storage:** Local files for imports, generated clips, subtitles, downloads, fonts, and previews.

---

## 2. User Journey

### 2.1 Sign in

Users can:

- Register with an email and password.
- Log in with an existing account.
- Use the configured demo account from the login page.
- Remain signed in through a browser cookie and local user metadata.
- Sign out from the application shell.

### 2.2 Import content

Users can:

- Paste a supported YouTube, Twitch, or Kick URL.
- Upload a local video file.
- Select the number of clips to generate.
- Select the target clip duration.
- Select the initial layout:
  - Fill
  - Blur

The import runs asynchronously and reports status and progress.

### 2.3 Analyze and generate clips

For link imports, ClipHive:

1. Reads source metadata.
2. Saves the title and thumbnail.
3. Downloads audio for analysis.
4. Detects energetic moments.
5. Downloads only the selected source sections in HD-compatible quality.
6. Converts each selected section into a vertical clip.

For uploaded videos, ClipHive:

1. Stores the uploaded file.
2. Probes the media.
3. Generates a thumbnail.
4. Analyzes the audio.
5. Detects energetic moments.
6. Cuts vertical clips from the uploaded source.

### 2.4 Edit in Studio

Users can open an import in Studio to:

- Inspect the source timeline.
- View the energy curve.
- Select detected moments.
- Preview the source.
- Choose a vertical layout.
- Create clips from selected ranges.
- Apply caption modes.
- Remove captions.
- Regenerate captions.
- Change the layout of an existing clip.

### 2.5 Package and manage clips

Users can:

- Review generated clips in the Hub.
- Inspect clip title, score, status, and hashtags.
- Apply trend hashtags.
- Generate AI packaging.
- Download completed clips.
- Navigate from a clip back to its Studio project.

---

## 3. Frontend Features

## 3.1 Application shell

The authenticated application uses a shared shell with:

- Desktop sidebar navigation.
- Mobile top navigation.
- Mobile bottom tab navigation.
- Current user display.
- Sign-out action.
- Light/dark theme switching.
- Shared page headers, panels, buttons, notices, badges, and status indicators.

Application navigation includes:

- Dashboard
- Create
- Studio
- Streamers
- Clip Hub
- Captions
- Trends
- Downloader

## 3.2 Landing page

The public landing page presents:

- ClipHive positioning and product value.
- Product feature sections.
- Marketing visuals.
- Motion and reveal effects.
- Calls to action into authentication or the application.

## 3.3 Authentication pages

### Login

Features:

- Email and password login.
- Demo login action.
- Error display from backend responses.
- Redirect back to the originally requested application route.

### Registration

Features:

- Email and password registration.
- Password validation.
- Backend validation feedback.
- Automatic session creation after successful registration.

## 3.4 Dashboard

The Dashboard provides:

- A personalized greeting.
- Workspace overview.
- Links into major product areas.
- Recent projects.
- Project status summaries.
- Navigation into project Studio pages.

## 3.5 Create / Import page

The Create page provides:

- URL import form.
- Local video upload form.
- Platform detection for:
  - YouTube
  - Twitch
  - Kick
  - Instagram guidance to the Downloader
- Clip count selection.
- Clip length: Auto (as long as each moment needs, 15-60 s, ending after the payoff), Up to 30s, or 30s-1min.
- Layout selection.
- Upload progress reporting.
- Active import polling.
- Import status display.
- Retry action for failed imports.
- Delete action for projects.
- Navigation into Studio after completion.

Supported import statuses include:

- Queued
- Downloading
- Analyzing
- Cutting
- Done
- Failed

## 3.6 Studio

Studio is the primary editing workspace.

Features:

- Project loading by import ID.
- Clip loading by clip ID.
- Timeline scrubber.
- Energy waveform.
- Detected highlight markers.
- Range selection with pointer input.
- Keyboard-assisted timeline interaction.
- 9:16 layout preview.
- Fill layout.
- Blur layout.
- Captioned output.
- Platform-native caption mode.
- Caption removal.
- Caption regeneration.
- Clip creation from a selected range.
- Link-project preview generation.
- Preview polling while media is being prepared.

## 3.7 Clip Hub

The Hub provides:

- A list of generated clips.
- Vertical video previews.
- Clip status.
- Hook or highlight score.
- Clip title.
- Hashtags.
- Studio navigation.
- Download links.
- Trend and packaging actions where available.

The current post action is a frontend simulation and does not yet publish to a social
platform through a backend posting service.

### Approval Inbox

Clips the agents make wait here for approval. Each one arrives finished: captions
burned in, a text hook on screen for the first seconds, a few sound effects, and
swear words masked (f**k). Each tile shows its hook; the popup shows:

- Why it was clipped: what happens, in one sentence.
- The kind of moment, mood and topic.
- The hook on screen and its format (story setup, wait for it, reaction, POV, quote,
  disbelief, fail, hot take, question, relatable, stakes, callout).
- The post caption with hashtags, and a Copy button.
- Caption style, and switches for the hook, sound effects and masking (shown when
  the clip has swearing). A change re-finishes the clip from its clean cut.

Filters narrow the grid by kind of moment, mood, length and hook format. Clips
that arrived plain (made before clips were finished automatically) can all be
finished with one button.

## 3.8 Caption Styles

The Captions page provides:

- Preset style browsing.
- Caption style selection.
- Caption preview.
- Phone-frame preview.
- Font upload.
- Custom style creation.
- Caption regeneration for clips.
- Caption animation preview.
- Caption color preview.

Bundled preset fonts include:

- Bangers
- Luckiest Guy
- Poppins

Supported caption animation concepts include:

- Line captions.
- Karaoke captions.
- Word-pop captions.

## 3.9 Streamers

The Streamers page provides:

- Streamer/channel list.
- Platform selection.
- Channel addition.
- Channel deletion.
- Twitch support.
- Kick support.
- YouTube support.
- Live-status presentation.
- Live recording: each broadcast is recorded in 10-minute segments, and each
  segment is clipped by the Producer agent as soon as it's done (transcribed,
  judged by what's said, cut from setup to payoff, packaged and finished). A
  quiet segment can give no clips.

## 3.10 Trends

The Trends page provides:

- TikTok trend retrieval.
- YouTube trend retrieval.
- Trend hashtag display.
- Applying trend hashtags to clips.
- AI packaging generation.
- Title generation.
- Hook-score generation.
- Hashtag generation.
- Suggested caption styles.
- Hype-word suggestions.

## 3.11 Instagram Downloader

The Downloader page provides:

- Instagram URL submission.
- Instagram post/reel download.
- Download progress/status handling.
- Downloaded file retrieval.

The downloader is intended for importing Instagram media into the local workflow;
Instagram publishing is separate and not currently implemented.

## 3.12 Styleguide

The public Styleguide documents and demonstrates:

- Brand colors and semantic tokens.
- Typography.
- Buttons.
- Panels.
- Badges.
- Notices.
- Inputs and fields.
- Navigation elements.
- Editorial components.
- Motion and background effects.
- Dark mode behavior.

---

## 4. Backend Features

## 4.1 API application

The FastAPI backend provides:

- JSON APIs under `/api`.
- Interactive API documentation at `/docs`.
- Health endpoint at `/health`.
- Local storage serving at `/storage`.
- CORS support for the frontend.
- Startup database initialization.
- Startup seed data.
- Import recovery handling.
- FFmpeg resolution at startup.

## 4.2 Authentication and sessions

Authentication features:

- User registration.
- User login.
- Password hashing with bcrypt.
- SHA-256 prehashing before bcrypt to support long passwords.
- JWT access tokens.
- JWT expiration.
- Current-user lookup.
- Demo account provisioning.
- Bearer-token authentication for protected operations.

Relevant endpoints:

```text
POST /api/auth/register
POST /api/auth/login
GET  /api/auth/me
```

## 4.3 Import API

The import API supports:

```text
POST   /api/imports/link
POST   /api/imports/upload
GET    /api/imports
GET    /api/imports/{id}
DELETE /api/imports/{id}
```

Import capabilities:

- Supported link sources:
  - YouTube
  - Twitch
  - Kick
- Source URL normalization.
- Playlist rejection.
- Live-stream rejection.
- Upload MIME/type validation.
- Upload extension validation.
- Configurable upload size limit.
- Configurable maximum analyzed duration.
- Asynchronous processing.
- Progress persistence.
- Project deletion.
- Clip deletion when requested.
- Failed-job retry support through the frontend workflow.

## 4.4 YouTube, Twitch, and Kick ingestion

The yt-dlp integration supports:

- URL probing.
- Metadata extraction.
- Title extraction.
- Duration extraction.
- Thumbnail extraction.
- Format discovery.
- Audio-only fetching.
- Low-resolution preview fetching.
- Section/range fetching.
- FFmpeg merging.
- Download progress hooks.
- Cancellation.
- Stall detection.
- Optional cookies file support.
- Optional Deno JavaScript runtime support.

The link pipeline avoids downloading an entire long VOD when possible:

- Audio is fetched first for analysis.
- Only selected moments are fetched in video quality.
- Very long VODs use ranged audio fetching.

## 4.5 Upload processing

Upload processing supports:

- MP4
- MOV
- WebM
- MKV
- M4V

Upload processing includes:

- Streaming writes to disk.
- Maximum size enforcement.
- Missing-file detection.
- Video-track validation.
- Duration probing.
- Thumbnail creation.
- Audio analysis.
- Highlight detection.
- Vertical cutting.

## 4.6 Highlight detection

Highlight detection:

- Decodes audio to mono 8 kHz.
- Calculates half-second RMS loudness.
- Uses median and MAD-based scoring.
- Avoids overlapping windows.
- Applies center weighting.
- Produces normalized energy curves.
- Falls back to evenly spaced moments when audio is unavailable or silent.

## 4.7 Video cutting and layouts

The media pipeline generates 9:16 output.

### Fill layout

- Crops and scales the source to fill the vertical canvas.
- Prioritizes a full-frame vertical presentation.

### Blur layout

- Keeps more of the original frame visible.
- Uses a blurred/darkened background to fill the vertical canvas.

Generated clips are encoded as:

- 1080 x 1920 target dimensions where supported.
- H.264 video.
- AAC audio.
- MP4 container.

## 4.8 Transcription

Transcription supports:

- Local faster-whisper.
- Word-level timestamps.
- Voice activity detection.
- Gaming vocabulary prompting.
- Lazy model loading.
- Cached local model usage.
- Optional AssemblyAI integration.
- Fallback from AssemblyAI to local faster-whisper.

## 4.9 AI proofreader

The proofreader:

- Detects low-confidence words.
- Optionally sends only uncertain words to OpenAI.
- Preserves timing information.
- Supports multi-token replacements.
- Splits timing across replacement tokens.
- Falls back to the original transcript when no API key is configured or an AI request fails.

## 4.10 Viral packaging

The viral-studio service generates:

- Clip title.
- Hook score.
- Suggested hashtags.
- Platform-specific hashtags.
- Suggested caption style.
- Hype words.

It supports:

- OpenAI JSON output when configured.
- Deterministic heuristic generation when OpenAI is unavailable.
- TikTok-oriented packaging.
- YouTube-oriented packaging.

## 4.11 Caption generation and burning

Caption functionality includes:

- ASS subtitle generation.
- Word timestamp rendering.
- Line animation.
- Karaoke animation.
- Word-pop animation.
- Pause-aware grouping.
- Group-size grouping.
- Caption color conversion.
- Caption font inspection.
- Font-family extraction.
- FFmpeg subtitle burning.
- Platform-native caption mode.

## 4.12 Caption styles

The styles API supports:

```text
GET  /api/styles
GET  /api/styles/{id}
POST /api/styles
POST /api/styles/upload-font
```

Style features:

- Preset styles.
- Custom style creation.
- Font uploads.
- TTF support.
- OTF support.
- Internal font-family inspection.
- Caption color and animation configuration.

Preset styles are seeded on backend startup.

## 4.13 Clip API

The clip API supports:

```text
GET   /api/clips
GET   /api/clips/{id}
PATCH /api/clips/{id}
POST  /api/clips/{id}/ai-pack
POST  /api/clips/{id}/caption
POST  /api/clips/{id}/regenerate-captions
```

Clip capabilities:

- List clips.
- Read clip details.
- Update clip metadata.
- Generate AI packaging.
- Burn captions synchronously or asynchronously.
- Regenerate captions.
- Track processing status.
- Store transcript data.
- Store raw and final media paths.
- Store title, score, and hashtags.

## 4.14 Studio API

The Studio API supports:

```text
GET  /api/studio/imports/{id}
POST /api/studio/imports/{id}/preview
POST /api/studio/imports/{id}/clips
POST /api/studio/clips/{id}/layout
POST /api/studio/clips/{id}/remove-captions
GET  /api/studio/clips/{id}/project
```

Studio capabilities:

- Load completed import projects.
- Return detected moments.
- Return energy data.
- Generate low-resolution previews.
- Create clips from selected ranges.
- Recut clips with a different layout.
- Remove burned captions.
- Resolve the parent project for a clip.

## 4.15 Trend API

The Trends API supports:

```text
GET  /api/trends?platform={platform}
POST /api/trends/apply
```

Trend capabilities:

- Platform-specific trend retrieval.
- Cached trend rows.
- Hashtag normalization.
- Applying hashtags to clips.
- Optional YouTube trend API integration.
- Heuristic/offline fallback behavior.

## 4.16 Streamer API

The Streamer API supports:

```text
GET    /api/streamers
POST   /api/streamers
DELETE /api/streamers/{id}
```

Streamer capabilities:

- Add channels.
- List channels.
- Delete channels.
- Associate channels with platforms.
- Store stream lifecycle fields.
- Seed demo channels when the list is empty.

The data model supports stream records, but automated channel monitoring and
recording are not currently implemented.

## 4.17 Download API

The Download API supports:

```text
POST /api/downloads/instagram
GET  /api/downloads/{id}/file
```

Download capabilities:

- Instagram post/reel retrieval through yt-dlp.
- Download metadata persistence.
- Per-download storage directories.
- File attachment responses.
- Download ID validation.
- Maximum download-size enforcement.

## 4.18 Local media storage

The backend uses local storage for:

- Import source files.
- Import thumbnails.
- Audio analysis files.
- Preview videos.
- Generated clips.
- Subtitle files.
- Instagram downloads.
- Uploaded fonts.

Storage paths are exposed through controlled public paths and the `/storage` mount.

## 4.19 Background processing

Background processing uses a thread pool.

Features:

- Configurable worker count.
- Separate workers for imports and media operations.
- Persisted progress.
- Human-readable processing details.
- Cancellation events.
- FFmpeg process cancellation attempts.
- Stall detection.
- Failed-job persistence.
- Startup recovery of interrupted jobs.

---

## 5. Data Model

### User

Stores:

- Email.
- Password hash.
- Creation time.

### Streamer

Stores:

- User ownership.
- Platform.
- Username/channel.
- Display metadata.
- Monitoring-related state.

### Stream

Stores:

- Streamer relationship.
- Stream status.
- Start/end information.
- Recording path.

### ImportJob

Stores:

- User ownership.
- Source type.
- Source URL.
- Original filename.
- Title.
- Thumbnail path.
- Duration.
- Clip count.
- Clip duration.
- Layout.
- Status.
- Progress.
- Detail message.
- Error message.
- Generated clip IDs.
- Completion timestamps.

### Clip

Stores:

- User ownership.
- Parent import relationship.
- Start and end times.
- Raw file path.
- Final file path.
- Transcript JSON.
- Caption style.
- Caption mode.
- Layout-related output.
- Highlight score.
- Title.
- Hashtags.
- Processing status.
- Error state.

### CaptionStyle

Stores:

- Style name.
- Font.
- Font size.
- Colors.
- Animation.
- Positioning.
- Preset/custom state.

### Trend

Stores:

- Platform.
- Hashtag/topic.
- Score.
- Cached trend data.

### Post

Stores posting-history concepts, but the posting workflow is not currently connected
to a working API/service.

---

## 6. Configuration Features

Configuration is read from environment variables and `.env` files.

Important settings include:

- Database URL.
- JWT secret and algorithm.
- Token expiration.
- CORS origins.
- Media directory.
- Font directory.
- FFmpeg path.
- Storage directory.
- Maximum import duration.
- Maximum upload size.
- Import worker count.
- yt-dlp cookies file.
- Demo-login enablement.
- OpenAI credentials and models.
- AssemblyAI credentials.
- Whisper model size.
- YouTube API credentials.
- Twitch credentials.
- Platform posting credentials.

---

## 7. Current Limitations and Not-Yet-Implemented Features

The following are present as UI, models, documentation, or partial infrastructure but
are not complete end-to-end product features:

1. **Social publishing**
   - The Hub post action is simulated.
   - No complete TikTok, YouTube, Instagram, or X publishing service is wired.

2. **Automated streamer monitoring**
   - Streamer records exist.
   - No complete polling, recording, or automatic clip-generation service is active.

3. **Strict ownership consistency**
   - Some endpoints use authenticated ownership.
   - Other legacy/demo-oriented endpoints use global or fallback data behavior.
   - This should be tightened before public deployment.

4. **Hub contract alignment**
   - Some documented Hub endpoints are not implemented as separate backend routes.
   - The frontend currently uses the clips API directly for much of Hub behavior.

5. **Database migrations**
   - Tables are created with SQLAlchemy metadata.
   - Runtime column additions exist for selected import fields.
   - There is no complete migration system such as Alembic.

6. **Production storage**
   - Media is stored locally.
   - There is no object-storage abstraction or distributed job storage.

7. **Production deployment hardening**
   - Default development/demo settings must be replaced.
   - JWT secret must be changed.
   - CORS must be restricted to trusted origins.
   - Authentication fallback behavior must be removed.

---

## 8. Primary API Inventory

| Area | Endpoint | Purpose |
|---|---|---|
| Auth | `POST /api/auth/register` | Register a user |
| Auth | `POST /api/auth/login` | Log in |
| Auth | `GET /api/auth/me` | Read current user |
| Imports | `POST /api/imports/link` | Start link import |
| Imports | `POST /api/imports/upload` | Start file upload import |
| Imports | `GET /api/imports` | List projects |
| Imports | `GET /api/imports/{id}` | Read project |
| Imports | `DELETE /api/imports/{id}` | Delete project |
| Clips | `GET /api/clips` | List clips |
| Clips | `GET /api/clips/{id}` | Read clip |
| Clips | `PATCH /api/clips/{id}` | Update clip |
| Clips | `POST /api/clips/{id}/ai-pack` | Generate packaging |
| Clips | `POST /api/clips/{id}/caption` | Generate/burn captions |
| Clips | `POST /api/clips/{id}/regenerate-captions` | Recreate captions |
| Studio | `GET /api/studio/imports/{id}` | Load Studio project |
| Studio | `POST /api/studio/imports/{id}/preview` | Generate preview |
| Studio | `POST /api/studio/imports/{id}/clips` | Create selected clip |
| Studio | `POST /api/studio/clips/{id}/layout` | Change layout |
| Studio | `POST /api/studio/clips/{id}/remove-captions` | Remove captions |
| Studio | `GET /api/studio/clips/{id}/project` | Resolve parent project |
| Styles | `GET /api/styles` | List caption styles |
| Styles | `POST /api/styles` | Create caption style |
| Styles | `POST /api/styles/upload-font` | Upload font |
| Trends | `GET /api/trends` | Read trends |
| Trends | `POST /api/trends/apply` | Apply trends to clip |
| Streamers | `GET /api/streamers` | List channels |
| Streamers | `POST /api/streamers` | Add channel |
| Streamers | `DELETE /api/streamers/{id}` | Remove channel |
| Downloads | `POST /api/downloads/instagram` | Download Instagram media |
| Downloads | `GET /api/downloads/{id}/file` | Retrieve download |

---

## 9. Supported Platforms

### Ingestion

- YouTube
- Twitch
- Kick
- Local video files
- Instagram downloader

### Trends

- TikTok
- YouTube

### Planned or partially scaffolded publishing

- TikTok
- YouTube
- Instagram
- X

---

## 10. Product Summary

ClipHive is currently a local-first AI clipping workspace with four core product
capabilities:

1. **Import:** Bring in long-form streamer/video content.
2. **Detect:** Find energetic moments automatically.
3. **Edit:** Turn moments into vertical clips with layouts and captions.
4. **Package:** Prepare clips with titles, scores, hashtags, trends, and downloads.

The application has a working end-to-end local clipping pipeline. The largest remaining
product areas are production-grade ownership/security, automated streamer monitoring,
and real social publishing integrations.
