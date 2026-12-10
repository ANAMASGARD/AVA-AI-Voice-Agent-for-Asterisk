# Gnani Prisma transcription

In **Providers → Modular providers**, add a **Speech-to-Text** provider and choose **Gnani Prisma**. Save it as `gnani_stt`. Upload a per-instance API key in the credential card or set `GNANI_API_KEY` in the installation’s private `.env`. Recreate the engine if its environment changed. Keep the key out of YAML.

Select `prisma-v3.0` or `prisma-v2.5` and the language of the call. Both support a single language such as `en-IN`. Use `indic-auto` with v3.0 for automatic detection. **Test connection** opens and closes an authenticated 16 kHz stream without sending caller audio.

In **Pipelines**, select the instance as the STT stage. Streaming sends mono PCM16 at 16 kHz and emits final utterances after a pause. The service closes a stream after 15 minutes. AVA surfaces that disconnect without replaying caller audio. With streaming off, each turn uses the REST endpoint and must fit within 30 seconds.

Assign the pipeline to a test Agent, apply the configuration and start a new call. Ask a short question and check that the last word is recognized. Existing pipelines keep their previous providers.

See [Gnani’s realtime transcription documentation](https://docs.gnani.ai/api/STT/stt-websocket.md).
