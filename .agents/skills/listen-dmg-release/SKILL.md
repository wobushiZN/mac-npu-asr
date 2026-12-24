---
name: listen-dmg-release
description: 构建和验收本项目「听录」的 Apple Silicon DMG。用于更新打包依赖、确认普通用户安装时无需 Xcode 命令行工具，或验收新的安装包。
---

# 听录 DMG 发版验收

- 从项目根目录运行 `bash packaging/build.sh`。比对 `packaging/build.sh` 中的版本、产物文件名和 `README.md` 的安装说明。用户指南写 DMG，源码和构建说明写 `DEVELOPMENT.md`。
- 检查 `packaging/build-dependencies.sh` 固定的上游版本和校验值。在生成的 App 中保留 FFmpeg 对应源码、许可证和构建参数。用 `file` 和 `otool -L` 核对两个音频二进制都是 arm64，链接路径只指向 macOS 自带的库和框架。
- 用只读挂载打开最终 DMG，验签并从包内复测。模拟首次安装时，临时运行目录应包含空格，并拦截 Git 和开发工具调用。安装验证要覆盖首次创建 ANE 转换环境。这个子环境也会解析 Standard ASR 的 Git URL，需要继承 `env.sh` 的本地 wheel 覆盖。`UV_OVERRIDE` 使用相对运行目录的路径，避免 uv 在 `Application Support` 的空格处拆分路径。Core ML 模型编译走系统框架，可用小模型独立验证。
- 用合成样本验证包内 FFmpeg 和 FFprobe 的 M4A、WAV、MP3 时长探测和解码。另用独立端口和任务目录跑一次 ANE HTTP 转写。复用现有模型可验证推理，完整模型下载和转换需另用空模型目录验收。
- 保持本机常用运行目录、密钥和录音独立于测试目录与打包目录。区分本机用隔离环境测试和无 Xcode 的干净设备验收。对外提供 DMG 前确认当前构建的签名与公证状态。

## GitHub 正式发布

- 工作区存在多个 DMG 时，依据打包脚本、包内版本以及图标和运行文件的实际内容选择附件。将标签指向对应的源码提交。用户只改文档时，将后续文档提交推到主分支。
- 在已获授权的仓库创建 Release 草稿并上传 DMG。验证 GitHub 返回的附件名、大小和 SHA-256，再发布正式版并设为最新版本。GitHub Release 的附件标题与实际下载文件名可以不同；需要让附件标题直接显示真实 DMG 文件名。草稿可从已认证的 Release 列表或 ID 查询，按标签查找可能返回 404。发布后确认 Release 链接、正式版状态、最新版本标记和仓库可见性。
- 用户文档和 Release 说明应列出实际使用的 ASR 模型、模型卡/上游许可信息，以及权重的获取和是否随安装包分发方式；中英文说明保持一致。
