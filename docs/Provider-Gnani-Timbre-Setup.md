# Gnani Timbre speech synthesis

In **Providers → Modular providers**, add a **Text-to-Speech** provider and choose **Gnani Timbre**. Save it as `gnani_tts`. Upload a per-instance API key in the credential card or set `GNANI_API_KEY` in the installation’s private `.env`. Recreate the engine if its environment changed. Keep the key out of YAML.

Select `timbre-v3.0` or `timbre-v2.5`, then a voice from that model and a language such as `en-IN`. The default voices are Shivani on v3.0 and Kaveri on v2.5. **Test connection** synthesizes a short sample and consumes some quota.

In **Pipelines**, select the instance as the TTS stage. The adapter streams speech as it arrives. It requests raw G.711 at 8 kHz for narrowband calls and linear PCM at 16 kHz for wideband calls. An interrupted synthesis closes its response without retrying an audible fragment.

Assign the pipeline to a test Agent, apply the configuration and start a new call. Listen to the greeting and a reply, then interrupt playback. Existing pipelines keep their previous providers.

See [Gnani’s streaming synthesis documentation](https://docs.gnani.ai/api/TTS/tts-sse.md).
