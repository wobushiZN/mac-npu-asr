# 听录开发文档

手机通过小耳调用本机 API，Mac 用原生菜单栏和设置窗口管理。录音经本机 FFmpeg 解码和模型推理。

## 从源码运行

点击菜单栏「听录」→「设置…」。可以启动或停止服务，切换默认模式、调整空闲释放时间、独立开关局域网和 Tailscale，复制手机所需的地址与密钥。更改自动保存，使用默认模式且尚未开跑的任务会跟随最新设置。明确指定引擎的任务保留其选择，字词强制对齐仍使用 ANE。菜单中的引擎优先显示当前加载或运行的模型，释放后显示默认模式。内存是推理进程及其子进程的 RSS 之和，可能重复统计共享页。功率来自 macmon 全机采样，展开菜单或运行基准测试时启动，首个样本返回前显示横线。菜单关闭时停止采样，异常断开后 8 秒自动停止。后台使用文件和网络地址变化通知，任务结果到期时自动清理。

从源码安装后，在项目根目录运行

```bash
./run app
```

- 「退出听录并停止服务」同时关闭菜单栏和后台 API。重新启动用上面的命令，或双击项目目录的「启动听录.command」。
- `./run menu` 单独打开菜单栏。原生界面使用默认端口 8765。
- `./run stop` 停止，`./run start` 重新启动。重复启动会重启服务，中断的任务从头重做。
- `IDLE_SECONDS=600 ./run start` 本次空闲十分钟后卸载，默认 300 秒。退出整个推理进程回收资源。Core ML 系统服务仍可能自行保留缓存。
- `./run login` 注册当前用户的登录启动项。外置盘必须已挂载并允许后台读取。用 `./run logout` 取消注册并停止，默认未启用。普通启动日志在 `.state/service.log`，登录启动日志在 `~/Library/Logs/local.fanear.m4asr.log`。
- `./run clear-models` 停止并仅删除本项目的 `.models`，包括转换运行环境、源权重、编译模型、分人和对齐文件。保留密钥、任务和其他应用的缓存。卸载时先 `./run logout`，再移除项目代码和隐藏的 .venv、.tools、.ane、.models、.fixtures。请保留自己的录音目录，确认无需密钥和未完成任务后再移除 .state。uv 管理的用户 Python 和共享下载缓存保留。
- 密钥和设置位于 .state。音频仅在排队和运行时短暂落盘，处理完成、失败或取消后清除。中途停止会保留未完成任务的音频供恢复。数据库只持久化待处理任务的元数据和今日字符总数，不保存已转写的正文、分段或字词。字符按本地自然日计数，含标点，不含空白。重复轮询与复用结果不重复计数。
- 同步请求完成后释放正文。异步结果只在内存保留，等待领取最多 10 分钟，第一次成功轮询后最多再留 60 秒供重试。超时或服务重启后返回 404，手机须重新提交。已完成任务也可用 DELETE 主动清除。请勿共享 .state 目录。

## 从源码安装

Apple Silicon，已测 macOS 27.2.1。需 git、Xcode 命令行工具、可执行的 ffmpeg 和 ffprobe。进入项目根目录执行

```bash
./run install
./run mlx     # 可选
./run align   # 可选，字词对齐
./run start
```

安装时需要能访问 GitHub、PyPI 和 Hugging Face，终端可按本机网络情况设置 HTTPS_PROXY。预留至少 25 GiB 临时空间。不要移动已建好的虚拟环境。安装器使用 uv 创建 Python 3.13 环境，不修改系统 Python。首次转换和首次 Core ML 编译可能持续数分钟。普通启动禁用模型自动下载。macmon 可选，缺少时功率显示为横线。

[Standard ASR 插件](https://github.com/standard-voice/std_qwen3asr_ane/tree/b7e39069e59e29745dfe97471ff0d035b276b8c6) 从 [Qwen 官方权重](https://huggingface.co/Qwen/Qwen3-ASR-1.7B) 构建，LUT8、FP16、CPU_AND_NE，关闭 GPU draft。可选 [MLX 8bit](https://huggingface.co/mlx-community/Qwen3-ASR-1.7B-8bit) 使用 mlx-audio 0.6.13 和 MLX 0.33.0。按任务切换子进程，同一时间只保留一个识别后端。扩展后端时更新 server.py 的模型列表、校验和 engine.py 的加载与推理分支。

## 构建 DMG

在装有 Xcode 命令行工具或 Xcode 的 Apple Silicon Mac 上执行 `bash packaging/build.sh`，产物在 `dist/`。构建脚本内置 FFmpeg 和 FFprobe，并把对应的上游源码、LGPL 许可证和构建参数放在 App 的 `Contents/Resources/FFmpeg/`。两个本地 Python wheel 固定了 Standard ASR 和 ANE 插件的版本，首次安装与 ANE 模型转换环境均使用包内的 Standard ASR wheel。

## 小耳设置

[小耳自建协议](https://fanear.fandao.dev/self-hosted-asr/) 使用 OpenAI 兼容路径。新安装默认只监听回环。根据手机的连接方式，在「设置」中启用对应的入口并复制基础地址。两项开关相互独立，关闭后不再接受对应入口的新请求。网络地址变化时会自动重新检查。

| 使用环境 | 小耳基础地址 |
|---|---|
| 外出，手机连接同一 Tailscale 私网 | `http://<Mac 的 Tailscale IP>:8765/v1` |
| 可信局域网，或通过现有 Tailscale 子网路由 | `http://<Mac 的局域网 IP>:8765/v1` |

若小耳要求完整接口地址，在基础地址后添加 `/audio/transcriptions`。密钥在设置中复制，模型名用 `qwen3-asr-1.7b` 跟随默认模式，显式 `ane` 或 `mlx` 可指定引擎。温度设为 0。Mac 需开机、保持唤醒并运行服务。私网连接仍受设备防火墙及 Tailscale 访问规则影响。局域网 HTTP 明文传输，只在可信网络启用。未开放公网端口，也未配置第三方转发。

### 接口

本机 `GET /health` 免认证。其余接口和远程健康检查使用 `Authorization: Bearer <密钥>` 或 `api-key: <密钥>`。模型列表为 `GET /v1/models`。状态监控 `GET /status` 仅允许回环访问。以下示例通过标准输入传递鉴权头。

```bash
url=http://127.0.0.1:8765/v1/audio/transcriptions
printf 'api-key: %s\n' "$(./run key)" | curl -sS -H @- -H 'Prefer: respond-async' \
  -F file=@.fixtures/short.m4a -F model=qwen3-asr-1.7b \
  -F response_format=diarized_json -F chunking_strategy=auto -F temperature=0 "$url"
# 将下行 ID 替换为返回值；取消时加 -X DELETE
printf 'api-key: %s\n' "$(./run key)" | curl -sS -H @- "$url/ID"
```

- 异步提交返回 202 和 id、queued。GET 轮询 queued / processing / completed / failed，完成后同层返回 text、segments、duration。DELETE 取消以 failed 和 Cancelled 表示。同步 json 仅返回 text，verbose_json 和 diarized_json 包含分段。支持小耳通过 prompt 发送最多 200 字的常用词。ANE 超过 128 token 时保留前部词汇作为提示。升级后在小耳中重新测试连接以刷新支持状态。
- M4A、WAV、MP3，上限 64 MiB、1800 秒，超限 413。队列上限 20，单任务运行。重复音频和相同参数复用未失败任务，已完成结果可用 Cache-Control: no-cache 重跑。未知 ID 返回 404。
- 分人先对整段执行 sherpa-onnx 1.13.8 CPU 聚类，使用 pyannote segmentation 3.0 和 ERes2Net Base 16k。speaker 仅在单个说话人覆盖至少 75% 且无其他人重叠时返回标签，其他情况为 null。标签仅在同一录音内有效。
- 普通时间范围来自 20 ms 帧能量检测，长停顿优先分段，连续语音在 24–30 秒寻找低能量切点。以整数采样位置换算秒，切点两边不重复送入。低音量、噪声和紧邻换人仍有漏识别或切词风险。普通范围是语音区段，不能解释成逐字时间。
- ANE 配合 verbose_json 或 diarized_json 添加 `-F 'timestamp_granularities[]=word'` 调用 Qwen Forced Aligner，返回 words。对齐失败会报错。未提供该选项时不生成词级时间。

## 本机复测

本次使用 macOS say 合成的新样本，4 种声线轮流读 4 种短句，79 段分散在 900 秒中，总体留白较多。短样本为开头 11.3 秒。数据不与原测速直接比较。完整统计在 [results.jsonl](results.jsonl)。

| 模式 | HTTP 秒 | CER | 进程峰值 GiB | ANE W | GPU W | 芯片 W | 整机 W | 估算 J |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ANE 短，首次加载 | 47.65 | 0% | 1.026 | 0.040 | 0.279 | 8.103 | 14.034 | 669 |
| MLX 短，切换后加载 | 9.18 | 0% | 1.771 | 0.007 | 0.457 | 4.684 | 10.490 | 96 |
| ANE 15 分钟 | 104.95 | 0.312% | 1.026 | 1.804 | 0.337 | 8.354 | 15.439 | 1620 |
| MLX 15 分钟 | 60.06 | 0.381% | 1.771 | 0 | 10.018 | 17.878 | 27.048 | 1624 |
| CPU 分人 + ANE 15 分钟 | 187.97 | 0.555% | 0.688 | 1.029 | 0.334 | 9.074 | 15.912 | 2991 |

每个后端先短后长，长录音复用加载状态。计时覆盖本地上传、排队和约 500 ms 轮询。CER 用去标点空白后的字符编辑距离除以参考长度。进程 RSS 取 macOS ru_maxrss，包含同一工作进程前一条任务的峰值，不计外部服务和完整统一内存。功率取 macmon 500 ms 采样，含其他应用，整机能耗为采样均值乘耗时，无空闲扣除。单次长样本能耗差在测量波动内。ANE 长任务 207 次采样与 GPU 对照表明确有 ANE 活动，不能据此断言全部算子落在 ANE。

两后端普通转写都返回 79 段，分人版返回 83 段，三次均覆盖 79 个参考语音区间，最后一句结束在 893.64 秒。原始聚类 94 区间、7 标签，含碎片和重叠。最终输出 4 个非空标签，15 个区段未归属。按已知片段与标签的重叠时长选择主要标签，再全局一对一匹配，4 种声线分别匹配 20/20、13/20、20/20、15/19，合计 68/79。该指标不等于 DER，不能推断真实会议精度。

短录音实际调用 Qwen 对齐，得到 37 个中文单元，首字 0.20–0.36 秒，尾字 5.96–6.20 秒。已查验时序和范围，未逐字人工标注误差。

```bash
.venv/bin/python fixtures.py
.venv/bin/python -m unittest
.venv/bin/python check.py
./measure.sh
.venv/bin/python verify_alignment.py
.venv/bin/python meeting_check.py '已授权的本地音频路径'
```

以上脚本使用默认回环服务。测试会创建合成音频和本地任务，完整测速需两个后端，字词测试需额外对齐模型。通过小耳协议的 HTTP 测试尚不能代替手机 App 真机验收。

## 补充验收

- `.venv/bin/python shift_check.py` 在合成短句的 2.88 秒处插入 300 ms 静音，前后都返回相同 37 个单元。前 8 字起点变化中位数 0 ms，后 8 字为 +320 ms。
- 空闲阈值设为 6 秒时，确认进程在空闲后释放，并在下次请求时重新加载。用 `.venv/bin/python restart_check.py` 在合成任务处理中重启，原 ID 恢复并完成，临时目录已清理。该脚本只应在没有其他任务的测试服务上运行。
- 两类密钥头、错误码、异步上传、同步字词结果、重复任务、取消、恢复和清理已测试。新版内存结果回收与每日计数另有隔离测试。
- 在一次外置盘测试中，launchd 启动退出 126。遇到此情况可用 `./run start` 手动启动。菜单栏已完成编译和进程启动测试，未逐项手工点击。
