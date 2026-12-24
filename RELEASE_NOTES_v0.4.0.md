# 听录 v0.4.0

[中文](#中文) | [English](#english)

## 中文

听录为小耳 App 提供本地语音转文字服务。适用于搭载 Apple Silicon 的 Mac，要求 macOS 27.2 或更新版本。

### 本版更新

- 更新应用图标和菜单栏图标。
- 内置 FFmpeg 和 FFprobe，首次安装无需安装 Homebrew 或 Xcode 命令行工具。
- 应用包内包含对应的 FFmpeg 源码、LGPL 许可证和构建参数。

### 安装

下载 `Listen-arm64-v0.4.0.dmg`，打开后将「听录」拖到「应用程序」。首次打开时请保持联网，等待运行依赖安装完成，再到设置中下载所需模型。首次安装和模型转换建议预留至少 25 GiB 可用空间。

此版本使用临时签名，尚未完成 Apple 公证。

### 模型与许可

听录使用 [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) 进行语音识别。该模型及 Qwen3-ASR 项目以 Apache-2.0 许可发布。首次使用时从 Hugging Face 下载模型权重，安装包不包含模型权重。[Qwen3-ASR 项目与许可](https://github.com/QwenLM/Qwen3-ASR)

### 验证情况

已在隔离环境验证首次安装、M4A、WAV 和 MP3 解码、Core ML 模型编译及 ANE 转写。首次安装测试拦截了 Git 和开发工具的调用，转写测试复用了已有模型。

`Listen-arm64-v0.4.0.dmg` 的 SHA-256：

`9ffac4c876a2a0edb9972ca9e7f031f19d9141a4a0f418a1ba8f172bbd60fed3`

## English

A macOS app for local transcription with the 小耳 (Xiaoer) app. Designed for Apple Silicon Mac and requires macOS 27.2 or later.

### What's new

- Updated the app icon and menu bar icon.
- Bundled FFmpeg and FFprobe. Users no longer need to install Homebrew or the Xcode Command Line Tools for first-time setup.
- Includes the corresponding FFmpeg source archive, LGPL license, and build configuration in the app bundle.

### Install

Download `Listen-arm64-v0.4.0.dmg`, open it, and drag 听录 to Applications. On first launch, stay online while the runtime dependencies are installed. Then download the models you want in Settings. Allow at least 25 GiB of free disk space for initial setup and model conversion.

The app has an ad hoc signature. Apple notarization has not been completed.

### Model and license

听录 uses [Qwen3-ASR-1.7B](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) for speech recognition. The model and Qwen3-ASR project are released under the Apache-2.0 license. Model weights are downloaded from Hugging Face on first use and are not included in the installer. [Qwen3-ASR project and license](https://github.com/QwenLM/Qwen3-ASR)

### Verification

The package was checked for its bundled FFmpeg and FFprobe. Fresh-install setup was exercised with Git and developer-tool calls blocked. M4A, WAV, and MP3 decoding, Core ML model compilation, and ANE transcription were verified in isolated local environments. The transcription check reused an already available model.

SHA-256 for `Listen-arm64-v0.4.0.dmg`:

`9ffac4c876a2a0edb9972ca9e7f031f19d9141a4a0f418a1ba8f172bbd60fed3`
