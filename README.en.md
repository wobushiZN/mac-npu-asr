# 听录 · Local Transcription for Apple Silicon Mac

[中文](README.md) | **English**

听录 (Tinglu) primarily provides local speech-to-text for the 小耳 (Xiaoer) app. Xiaoer sends recordings from your phone to your Mac, where audio decoding and model inference run locally.

## Install

Use v0.3 or later. The current installer requires macOS 27.2 or later. FFmpeg and FFprobe are included, so you do not need Homebrew or the Xcode Command Line Tools.

1. Download the Apple Silicon DMG from [GitHub Releases](https://github.com/wobushiZN/mac-npu-asr/releases). Open it and drag 听录 to Applications.
2. Open 听录 from Applications. On first launch, Terminal opens to install the runtime dependencies. Stay connected to the internet until setup finishes. Then open Settings from the 听录 menu bar icon.
3. Under Model Downloads, find ANE and Speaker Diarization, click Download Model, and wait until the status reads Model Downloaded. Allow at least 25 GiB of free disk space for the initial setup and model conversion.

Before connecting Xiaoer, make sure the Transcription Service status says API Online. If the service is stopped, click Start Service in Settings.

## Connect Xiaoer

1. Open 听录 Settings and go to Phone Connection. On a trusted network shared with your Mac, enable LAN. When away, make sure your phone and Mac are on the same Tailscale network, then enable Tailscale Direct.
2. Click Copy Address for the connection you enabled and paste it into Xiaoer's self-hosted transcription base URL. If Xiaoer asks for the full endpoint URL, append `/audio/transcriptions`.
3. Click Copy API Key and paste it into Xiaoer's API key field. Set the model to `qwen3-asr-1.7b` and temperature to `0`.
4. Test the connection in Xiaoer, then transcribe a short recording. Keep your Mac awake with 听录 running while transcribing.

## Modes and Quit

- The default mode is Low Power · ANE. To use High Speed · MLX GPU, first download the MLX GPU model under Model Downloads, then change the default mode.
- For word-by-word playback, download Word Alignment and use ANE mode.
- To pause incoming transcription requests, click Stop Service in Settings. To close 听录, choose Quit 听录 and Stop Service from the menu bar.

## Model and License

听录 uses [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) for speech recognition. The model and Qwen3-ASR project are released under the Apache-2.0 license. Copyright belongs to the Qwen team and relevant contributors. Model weights are downloaded from Hugging Face on first use and are not included in the 听录 installer. [Qwen3-ASR project and license](https://github.com/QwenLM/Qwen3-ASR)
