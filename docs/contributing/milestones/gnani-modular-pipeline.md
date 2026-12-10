# Proposed milestone — Gnani speech and language models for AVA pipelines

**Status** Draft for maintainer feedback. **Author** @ANAMASGARD. **Date** December 10, 2026.

## Goal

Let an operator use Gnani Prisma for transcription, Evon for conversation and Timbre for speech in an AVA Agent call. Each component should work with other pipeline providers. Existing Agents, provider settings and golden profiles keep their current defaults.

## Background

[AVA feature request #999](https://github.com/hkjarral/AVA-AI-Voice-Agent-for-Asterisk/issues/999) asks for five models that developers can combine or use separately. The AVR service repositories it links are a different project. Here, AVA owns call media in its engine and selects modular adapters through the pipeline orchestrator.

AVA already has an OpenAI-compatible chat adapter. On upstream commit `311edd53`, configuring the official Gnani base URL and Evon model worked for a normal answer, streamed tokens and an in-call tool request. The Admin connection test returned HTTP 404 on model discovery. [Evon's compatibility guide](https://docs.gnani.ai/api/LLM/openai-compatibility.md) lists Chat Completions as its only endpoint. The speech services use different wire protocols and need their own adapters.

## Design

### Approach

Deliver three independently testable PRs from upstream main. Operators can adopt them in any order.

| Branch | Proposed PR title | Scope |
| --- | --- | --- |
| `feat/gnani-evon-chat` | [Fix Gnani Evon verification for OpenAI-compatible chat (draft PR #1000)](https://github.com/hkjarral/AVA-AI-Voice-Agent-for-Asterisk/pull/1000) | Reuse the existing OpenAI-Compatible subtype and tool permissions. Send a bounded chat request only for an operator-initiated connection test. |
| `feat/gnani-prisma-stt` | [Add Gnani Prisma streaming transcription (fork draft #1)](https://github.com/ANAMASGARD/AVA-AI-Voice-Agent-for-Asterisk/pull/1) | Use the [Prisma WebSocket](https://docs.gnani.ai/api/STT/stt-websocket.md) for live audio. Reframe AVA's mono PCM16LE at 16 kHz into 1,024-byte messages. Check the rate echoed on connection. Surface final text once, release resources on hangup and handle service limits explicitly. Use [REST](https://docs.gnani.ai/api/STT/speech-to-text.md) for buffered turns up to 30 seconds. |
| `feat/gnani-timbre-tts` | [Add Gnani Timbre streaming speech synthesis (fork draft #2)](https://github.com/ANAMASGARD/AVA-AI-Voice-Agent-for-Asterisk/pull/2) | Use [Timbre SSE](https://docs.gnani.ai/api/TTS/tts-sse.md) to yield audio as it arrives, for greetings and replies. Request the [encoding](https://docs.gnani.ai/api/TTS/audio-formats.md) required for the call. Distinguish completion, provider errors and premature disconnects. Cancel playback and close the response on interruption. |

No additional service is required on the operator's machine. The official Gnani MCP server is a research and smoke-test tool. The call path can reuse AVA's async HTTP and WebSocket dependencies. Batch file jobs, voice cloning, a full-agent provider and a new setup-wizard profile are outside this proposal.

### Operator settings and interfaces

Use the existing OpenAI-Compatible subtype for Evon and add Prisma and Timbre subtypes under **Providers → Modular**. Expose saved instances in the corresponding **Pipelines** picker. The Agent selects that pipeline. Use the existing per-instance credential control with the option to resolve `GNANI_API_KEY` from the engine environment. Never put a literal key in YAML. Keep existing instance credentials bound to their destination. Use the documented HTTPS/WSS origins and disable credential-bearing redirects.

| Role | Settings | Validation |
| --- | --- | --- |
| LLM | Set the existing chat model to `evon-v3.5`, base URL to `https://api.vachana.ai/v1` and reasoning effort to `none` for phone latency. | Preserve ordinary and streaming replies, usage when available, and tool calls even when the finish reason is `stop`. A sample reply verifies inference. |
| STT | Choose `prisma-v3.0` or `prisma-v2.5` and language. Default to v3.0. | v2.5 requires one supported language. v3.0 also supports automatic detection. Explain mode and limits in field help. Never silently discard audio beyond a REST limit. |
| TTS | Choose `timbre-v3.0` or `timbre-v2.5`, language and a voice from that model. Default to v3.0. | Reject mismatched model/voice pairs before saving. Use the existing pipeline audio format. Cover 8 kHz G.711 and 16 kHz linear PCM. Verify sample output before claiming synthesis works. |

Populate selectors from the existing provider catalog. Use the existing form help, credential masking, save/apply and service-recreation paths. Existing calls keep their captured configuration. Check explicitly that changing the selected provider clears incompatible options and that mixed-provider pipelines continue to work.

### Files to create or modify

| Owner | Change |
| --- | --- |
| `src/pipelines/`, `src/config.py` and `src/config/` | Register each component by its instance key, validate settings, and keep call state and credentials scoped to that instance. |
| `src/utils/provider_catalog.json` and its generated frontend projection | Record model IDs, voice catalogs, defaults and source links. |
| `admin_ui/frontend/src/config/modularProviderSubtypes.ts`, provider forms and `admin_ui/backend/services/provider_validation.py` | Expose supported settings and validate what the connection test actually exercises. |
| `tests/`, Admin tests, provider setup docs and `CHANGELOG.md` | Ship focused tests and setup instructions in each component PR. |

## Testing

Vendor protocol checks on December 10 used synthetic English speech and a Gnani account. The first five checks below established feasibility. The remaining checks used the three draft branches together.

| Path exercised | Observed result |
| --- | --- |
| Official `gnani-mcp` REST transcription | Both Prisma versions recognized the train announcement. |
| Official `gnani-mcp` synthesis | Both Timbre versions produced non-silent mono 16 kHz WAVs. Tested Shivani on v3.0 and Kaveri on v2.5. |
| Timbre SSE → Prisma WebSocket | At v3.0, a 16 kHz PCM stream transcribed correctly. At v2.5, 8 kHz µ-law output decoded and resampled to AVA's 16 kHz input also transcribed correctly. One v2.5 handshake requesting 8 kHz reported 16 kHz. |
| Existing AVA adapter → Evon | Normal and streamed arithmetic replies were correct. AVA parsed a requested `hangup_call` from the model. No telephony tool was executed. |
| Asterisk 20.20.1 synthetic Local calls | Played a synthetic question through the PBX, streamed Evon through the AVA adapter, then played the answer back to the caller. With each speech pair (v2.5 and v3.0), transcribing the caller leg confirmed “A ripe banana is yellow.” Zero channels remained. A research harness handled speech outside AVA. An initial eSpeak question was misrecognized. No handset or production route was used. |
| Chromium and the AVA Admin API | Created four modular speech instances. Saved and reopened both versions of each, verified the two voices and Evon inference, and saved and reopened two complete pipelines. Both Prisma connection tests authenticated without sending audio. |
| Packaged AVA engine and Asterisk 20.20.1 | Two isolated IAX2 calls entered the registered Stasis app and exchanged audio through AudioSocket. Each call history contained the recognized question and the answer. Transcribing each caller-leg recording independently confirmed “A ripe banana is yellow.” Both calls ended with zero active channels. |
| Model interoperability | A mixed AVA pipeline used Prisma v3.0, local Ollama `qwen3:1.7b`, and Timbre v2.5. The synthesized answer transcribed back with the expected word. Both matching speech pairs also round-tripped a Hindi sentence. |
| Wideband interruption and hangup | In synthetic G.722 call `1796879128.1`, the caller interrupted the v3 greeting and requested a hangup. AVA recorded one interruption and one successful tool execution. The caller recording includes the full farewell. Asterisk had zero active channels afterward and engine health returned HTTP 200. |

- [ ] Test registration, disabled instances, explicit credential precedence, model/voice validation, chunk boundaries, empty input, timeouts, failures, cancellation and concurrent calls with local fixtures.
- [ ] Run core and Admin suites, frontend lint/type-check/tests/build, provider catalog checks and CI for each exact head.
- [x] In Chromium, add each speech subtype, verify settings and credentials, reopen both pipelines, and confirm their use in the two call histories. The form tests also cover model-dependent voice selection.
- [x] Verified narrowband question-and-answer calls with both speech pairs, plus interruption, tool-driven hangup and the spoken farewell on the wideband v3 pipeline. The mixed-provider check used the AVA adapters with recorded caller audio. A physical SIP handset and a mixed-provider PBX call remain untested.

## Acceptance criteria

An operator can configure each component independently and complete the call scenarios above. No silent transcript or audio loss, duplicated tool execution, or credential exposure is introduced. A failed validation identifies the failed stage without including a key, prompt, transcript or raw response. Existing golden configurations continue to pass.

## Dependencies

An active Gnani API key and quota, upstream scope and spec approval, and a local or volunteer Asterisk lab for call acceptance. Official references include the [Gnani documentation index](https://docs.gnani.ai/llms.txt), [MCP tools](https://docs.gnani.ai/mcp/introduction.md), [model-specific voices](https://docs.gnani.ai/api/TTS/available-voices.md) and [Evon tool calls](https://docs.gnani.ai/api/LLM/tool-calling.md).

## Risks and open questions

Confirm how AVA should surface a live Prisma session expiring after 15 minutes. Reconnecting cannot replay previously transcribed audio. Bound request and queue sizes, and avoid automatic retries once a reply has become audible. Confirm which PBX transport and first language the maintainer wants for release qualification. Rollback is to select the previous pipeline for new calls and remove the unused provider instances after active calls finish.
