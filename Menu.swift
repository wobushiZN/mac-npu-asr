import AppKit
import SwiftUI

struct Preferences: Codable, Equatable {
  var mode = "ane"
  var idle = 300
  var lan = false
  var tail = false
}
struct Snapshot: Decodable {
  struct TaskInfo: Decodable {
    var stage: String?
    var duration, processed, elapsed: Double?
    var model, fmt: String?
  }
  var active: TaskInfo?
  var model: [AnyValue]?
  var default_mode: String
  var loaded: Bool
  var today, queue, rss, idle: Int
  var power: [String: Double]
  var remote: [String: String]
  enum AnyValue: Decodable {
    case name(String)
    case flag(Bool)
    init(from decoder: Decoder) throws {
      let c = try decoder.singleValueContainer()
      if let s = try? c.decode(String.self) {
        self = .name(s)
      } else {
        self = .flag(try c.decode(Bool.self))
      }
    }
  }
  var engine: String {
    if let m = active?.model { return m }
    if case .name(let m) = model?.first { return m }
    return default_mode
  }
  var stage: String {
    [
      "diarizing": "说话人分析", "transcribing": "转写中", "loading": "加载模型", "decoding": "解码音频",
      "done": "整理结果",
    ][active?.stage ?? ""] ?? "空闲"
  }
  var progress: Double { min(1, (active?.processed ?? 0) / max(0.01, active?.duration ?? 1)) }
  var state: String {
    if loaded { return "已加载" }
    if active?.stage == "diarizing" { return "分人后加载" }
    if active?.stage == "decoding" { return "解码后加载" }
    if active?.stage == "loading" || active?.stage == "transcribing" { return "加载中" }
    return "已释放"
  }
}
final class Monitor: ObservableObject {
  var root = URL(fileURLWithPath: "/", isDirectory: true)
  var ready = false
  private var preparing = false
  var config: URL { root.appendingPathComponent(".state/settings.json") }
  var key: String? {
    try? String(contentsOf: root.appendingPathComponent(".state/key"), encoding: .utf8)
      .trimmingCharacters(in: .whitespacesAndNewlines)
  }
  @Published var prefs = Preferences()
  @Published var status: Snapshot?
  @Published var notice = ""
  @Published var busy = false
  var waiting = false
  var onTick: ((Snapshot?) -> Void)?
  private let session: URLSession = {
    let c = URLSessionConfiguration.ephemeral
    c.connectionProxyDictionary = [:]
    return URLSession(configuration: c)
  }()
  func prepare() {
    guard !ready, !preparing else { return }
    preparing = true
    DispatchQueue.global().async {
      defer { DispatchQueue.main.async { self.preparing = false } }
      var path = FileManager.default.currentDirectoryPath
      if Bundle.main.bundleIdentifier == "local.fanear.listen" {
        let helper = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/Launcher")
        let process = Process()
        process.executableURL = helper
        process.arguments = ["--check-runtime"]
        let pipe = Pipe()
        process.standardOutput = pipe
        do { try process.run() } catch { return }
        process.waitUntilExit()
        path = String(decoding: pipe.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
          .trimmingCharacters(in: .whitespacesAndNewlines)
        guard !path.isEmpty else { return }
        let start = Process()
        start.executableURL = helper
        do { try start.run() } catch { return }
        start.waitUntilExit()
      }
      let directory = URL(fileURLWithPath: path, isDirectory: true)
      let data = try? Data(contentsOf: directory.appendingPathComponent(".state/settings.json"))
      DispatchQueue.main.async {
        self.root = directory
        self.ready = true
        self.modelPath = (try? String(contentsOf: self.locationFile, encoding: .utf8)) ?? directory.appendingPathComponent(".models").path
        self.scanModels()
        if let data, let p = try? JSONDecoder().decode(Preferences.self, from: data) {
          self.prefs = p
        }
        self.notice = ""
        self.tick()
      }
    }
  }
  func save(_ p: Preferences) {
    do {
      try JSONEncoder().encode(p).write(to: config, options: .atomic)
      prefs = p
      notice = "已保存，进行中的任务不受影响"
    } catch { notice = "保存失败，请检查磁盘权限" }
  }
  func field<T>(_ path: WritableKeyPath<Preferences, T>) -> Binding<T> {
    Binding(
      get: { self.prefs[keyPath: path] },
      set: { v in
        var p = self.prefs
        p[keyPath: path] = v
        self.save(p)
      })
  }
  func copy(_ value: String, _ label: String) {
    NSPasteboard.general.clearContents()
    NSPasteboard.general.setString(value, forType: .string)
    notice = label + "已复制"
  }
  var menuOpen = false
  func tick() {
    guard ready, !waiting, let k = key else { return }
    waiting = true
    var r = URLRequest(
      url: URL(string: "http://127.0.0.1:8765/status" + (menuOpen ? "?sampling=on" : ""))!, cachePolicy: .reloadIgnoringLocalCacheData,
      timeoutInterval: 2)
    r.setValue(k, forHTTPHeaderField: "api-key")
    session.dataTask(with: r) { data, _, _ in
      let value = data.flatMap { try? JSONDecoder().decode(Snapshot.self, from: $0) }
      DispatchQueue.main.async {
        self.waiting = false
        self.status = value
        self.onTick?(value)
      }
    }.resume()
  }
  func stopSampling() {
    menuOpen = false
    guard let k = key else { return }
    var request = URLRequest(url: URL(string: "http://127.0.0.1:8765/status?sampling=off")!,
                             timeoutInterval: 2)
    request.setValue(k, forHTTPHeaderField: "api-key")
    session.dataTask(with: request).resume()
  }
  @Published var modelPath = ""
  @Published var installed = Set<String>()
  var locationFile: URL { root.appendingPathComponent(".state/model-path") }

  func chooseModels() {
    let panel = NSOpenPanel()
    panel.canChooseDirectories = true
    panel.canChooseFiles = false
    panel.canCreateDirectories = true
    panel.showsHiddenFiles = true
    panel.prompt = "选择模型目录"
    guard panel.runModal() == .OK, let folder = panel.url else { return }
    do {
      try folder.path.write(to: locationFile, atomically: true, encoding: .utf8)
      modelPath = folder.path
      notice = "新目录从下次转写开始使用"
      scanModels()
    } catch { notice = "无法保存模型位置" }
  }

  func scanModels() {
    guard ready else { return }
    let base = URL(fileURLWithPath: modelPath, isDirectory: true)
    installed.removeAll()
    DispatchQueue.global().async {
      func present(_ relative: String, _ minimum: Int = 1) -> Bool {
        let values = try? base.appendingPathComponent(relative).resourceValues(forKeys: [.fileSizeKey])
        return (values?.fileSize ?? 0) >= minimum
      }
      let standard = "standard/std-qwen3asr-ane"
      let ane = standard + "/qwen3-asr-1.7b/"
      var found = Set<String>()
      if ["manifest.json", "mel_filters.npy", "tokenizer.json", "embedding.npy"].allSatisfy({ present(ane + $0) }),
         ["encoder", "decoder_00", "decoder_14", "frontend", "lm_head"].allSatisfy({
           present(ane + $0 + ".mlmodelc/weights/weight.bin", 1000000)
         }), present("speakers/3dspeaker-eres2net-base-16k.onnx"),
         present("speakers/pyannote-segmentation-3.0.onnx") { found.insert("models") }
      if present("mlx/model.safetensors", 2000000000),
         ["config.json", "merges.txt", "vocab.json", "tokenizer_config.json", "preprocessor_config.json"].allSatisfy({ present("mlx/" + $0) }) {
        found.insert("mlx")
      }
      let alignment = standard + "/auxiliary/alignment/"
      let dirs = (try? FileManager.default.contentsOfDirectory(atPath: base.appendingPathComponent(alignment).path)) ?? []
      if dirs.contains(where: { $0.hasPrefix("model-") && present(alignment + $0 + "/model.safetensors", 1500000000) && present(alignment + $0 + "/alignment-model.json") }),
         dirs.contains(where: { $0.hasPrefix("runtime-") && present(alignment + $0 + "/pyvenv.cfg") }) {
        found.insert("align")
      }
      let result = found
      DispatchQueue.main.async {
        if self.modelPath == base.path { self.installed = result }
      }
    }
  }
  @Published var downloading = false
  func downloadModels(_ command: String) {
    guard !downloading else { return }
    let task = Process()
    task.currentDirectoryURL = root
    task.executableURL = URL(fileURLWithPath: "/bin/bash")
    task.arguments = [root.appendingPathComponent("run").path, command]
    let log = root.appendingPathComponent(".state/model-download.log")
    do {
      try FileManager.default.createDirectory(at: log.deletingLastPathComponent(), withIntermediateDirectories: true)
      try Data().write(to: log)
      let output = try FileHandle(forWritingTo: log)
      task.standardOutput = output
      task.standardError = output
      task.terminationHandler = { process in
        try? output.close()
        DispatchQueue.main.async {
          self.downloading = false
          self.scanModels()
          self.notice = process.terminationStatus == 0 ? "模型下载完成" : "下载失败，请查看日志"
        }
      }
      try task.run()
      downloading = true
      notice = "正在下载模型…"
    } catch {
      notice = "无法启动模型下载"
    }
  }
  func service(_ start: Bool, quit: Bool = false) {
    guard !busy else { return }
    if !start && (status?.active != nil || (status?.queue ?? 0) > 0) {
      let a = NSAlert()
      a.messageText = "停止转写服务？"
      a.informativeText = "当前任务会中断，下次启动从头处理。尚未领取的结果将丢失。"
      a.addButton(withTitle: "取消")
      a.addButton(withTitle: "停止")
      if a.runModal() != .alertSecondButtonReturn { return }
    }
    busy = true
    let p = Process()
    p.currentDirectoryURL = root
    p.executableURL = URL(fileURLWithPath: "/bin/bash")
    p.arguments = [root.appendingPathComponent("run").path, start ? "start" : "stop"]
    p.standardOutput = FileHandle.nullDevice
    p.standardError = FileHandle.nullDevice
    p.terminationHandler = { task in
      DispatchQueue.main.async {
        self.busy = false
        self.notice = task.terminationStatus == 0 ? (start ? "服务已启动" : "服务已停止") : "操作失败，请检查服务日志"
        if quit && task.terminationStatus == 0 { NSApp.terminate(nil) }
        self.tick()
      }
    }
    do { try p.run() } catch {
      busy = false
      notice = "无法运行服务脚本"
    }
  }
}
func clock(_ seconds: Double?) -> String {
  let n = Int(max(0, seconds ?? 0))
  return String(format: "%02d:%02d", n / 60, n % 60)
}
struct Summary: View {
  @ObservedObject var m: Monitor
  func metric(_ label: String, _ value: String) -> some View {
    VStack(alignment: .leading, spacing: 1) {
      Text(label).font(.caption).foregroundStyle(.secondary)
      Text(value).font(.system(size: 13, weight: .medium)).monospacedDigit()
    }.frame(maxWidth: .infinity, alignment: .leading)
  }
  var body: some View {
    let s = m.status
    let mode = s?.engine ?? m.prefs.mode
    VStack(alignment: .leading, spacing: 6) {
      HStack(spacing: 5) {
        Text("Qwen3-ASR-1.7B").font(.system(size: 13, weight: .semibold))
        Spacer()
        Circle().fill(s == nil ? Color.secondary : Color.green).frame(width: 6, height: 6)
        Text(s == nil ? "服务未连接" : "API 在线")
      }
      HStack {
        Text(mode == "ane" ? "低功耗 · ANE" : "高速 · MLX GPU")
        Spacer()
        Text(s?.state ?? "—")
      }.foregroundStyle(.secondary)
      Divider()
      HStack {
        metric("今日字符", s.map { $0.today.formatted() } ?? "—")
        metric("排队任务", s.map { String($0.queue) } ?? "—")
        metric("当前任务", s?.stage ?? "—")
      }
      if let a = s?.active {
        ProgressView(value: s?.progress ?? 0).controlSize(.small)
        HStack {
          Text(clock(a.processed) + " / " + clock(a.duration))
          Spacer()
          Text("耗时 " + clock(a.elapsed))
        }.font(.caption).monospacedDigit()
      }
      HStack {
        metric("推理内存", s.map { String($0.rss / 1_048_576) + " MiB" } ?? "—")
        metric("ANE 功率", s?.power["ane_power"].map { String(format: "%.2f W", $0) } ?? "—")
        metric("GPU 功率", s?.power["gpu_power"].map { String(format: "%.2f W", $0) } ?? "—")
      }
      Divider()
      HStack {
        Label("局域网", systemImage: "network").foregroundStyle(
          s?.remote["lan"] == nil ? Color.secondary : Color.teal)
        Spacer()
        Label("Tailscale", systemImage: "lock.shield").foregroundStyle(
          s?.remote["tail"] == nil ? Color.secondary : Color.teal)
      }.font(.callout)
    }.font(.system(size: 12)).padding(.horizontal, 13).padding(.vertical, 5).frame(width: 284)
  }
}
struct SettingsPanel: View {
  @ObservedObject var m: Monitor
  func network(_ name: String, _ id: String, _ path: WritableKeyPath<Preferences, Bool>)
    -> some View
  {
    let ip = m.status?.remote[id]
    return VStack(alignment: .leading, spacing: 6) {
      Toggle(name, isOn: m.field(path)).toggleStyle(.switch)
      if m.prefs[keyPath: path] {
        HStack {
          Text(ip.map { "http://" + $0 + ":8765/v1" } ?? (m.status == nil ? "服务未连接" : "等待网络地址…"))
            .font(.system(.callout, design: .monospaced)).textSelection(.enabled)
          Spacer()
          Button("复制地址") { if let ip = ip { m.copy("http://" + ip + ":8765/v1", name + "地址") } }
            .disabled(ip == nil)
        }
      }
    }
  }
  var body: some View {
    VStack(spacing: 0) {
      Form {
        Section("转写服务") {
          HStack {
            Label(m.status == nil ? "服务未连接" : "API 在线", systemImage: "waveform.circle.fill")
              .foregroundStyle(m.status == nil ? Color.secondary : Color.teal)
            Spacer()
            Button(m.status == nil ? "启动服务" : "停止服务") { m.service(m.status == nil) }.disabled(
              m.busy)
          }
          Picker("默认模式", selection: m.field(\.mode)) {
            Text("低功耗 · ANE").tag("ane")
            Text("高速 · MLX GPU").tag("mlx")
          }
          Picker("空闲释放模型", selection: m.field(\.idle)) {
            ForEach([0, 60, 180, 300, 600, 900, 1800, 3600], id: \.self) { n in
              Text(n == 0 ? "立即" : "\(n/60) 分钟").tag(n)
            }
          }
        }
        Section("模型下载") {
          VStack(alignment: .leading, spacing: 6) {
            HStack(spacing: 6) {
              Text(m.modelPath).font(.caption).foregroundStyle(.secondary)
                .lineLimit(1).truncationMode(.middle).textSelection(.enabled)
                .help(m.modelPath)
              Spacer(minLength: 2)
              Button("更改…") { m.chooseModels() }.disabled(m.downloading)
              Button("重新检测") { m.scanModels() }.disabled(m.downloading)
            }
            ForEach(["models", "mlx", "align"], id: \.self) { key in
              HStack {
                Text(["models": "ANE 和说话人区分", "mlx": "MLX GPU", "align": "字词对齐"][key]!)
                Text(["models": "约 4.5 GB", "mlx": "约 2.5 GB", "align": "约 1.8 GB"][key]!)
                  .font(.caption).foregroundStyle(.secondary)
                Spacer()
                Button(m.installed.contains(key) ? "模型已下载" : "下载模型") { m.downloadModels(key) }
                  .disabled(m.downloading || m.installed.contains(key))
              }
            }
            HStack {
              Text("下载量为估算，转换与运行依赖需额外空间。字词对齐支持逐字回听。").font(.caption).foregroundStyle(.secondary)
              Spacer()
              let log = m.root.appendingPathComponent(".state/model-download.log")
              if FileManager.default.fileExists(atPath: log.path) {
                Button("下载日志") { NSWorkspace.shared.open(log) }.controlSize(.small)
              }
            }
          }.controlSize(.small)
        }
        Section("手机连接") {
          network("局域网", "lan", \.lan)
          network("Tailscale 直连", "tail", \.tail)
          HStack {
            Text("小耳模型名")
            Spacer()
            Text("qwen3-asr-1.7b").textSelection(.enabled).foregroundStyle(.secondary)
            Button("复制密钥") { if let key = m.key { m.copy(key, "API 密钥") } }
          }
          Text("外出时建议使用 Tailscale 地址。局域网 HTTP 仅用于可信网络。两个入口共用密钥，关闭入口即时停止接收新请求。").font(.callout)
            .foregroundStyle(.secondary)
        }
        Section("隐私") {
          Text("只统计今日非空白字符。转写正文不写入数据库。异步结果在内存等待领取 10 分钟，领取后最多保留 60 秒供重试。停止服务会清空结果。")
            .foregroundStyle(.secondary)
        }
      }.formStyle(.grouped).disabled(!m.ready)
      Divider()
      HStack {
        Text(m.notice.isEmpty ? "更改自动保存" : m.notice).foregroundStyle(.secondary)
        Spacer()
        Button("完成") { NSApp.keyWindow?.close() }.keyboardShortcut(.defaultAction)
      }.padding(16)
    }.frame(width: 500, height: 626)
  }
}
final class MenuController: NSObject, NSApplicationDelegate, NSMenuDelegate {
  let m = Monitor()
  let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
  let menu = NSMenu()
  let card = NSMenuItem()
  lazy var summary = NSHostingView(rootView: Summary(m: m))
  var timer: Timer?
  var window: NSWindow?
  func applicationDidFinishLaunching(_ notification: Notification) {
    menu.delegate = self
    item.button?.title = "听录"
    if let icon = NSImage(contentsOf: (Bundle.main.bundleIdentifier == "local.fanear.listen" ? Bundle.main.resourceURL!.appendingPathComponent("runtime/status-icon.png") : URL(fileURLWithPath: "status-icon.png"))),
      icon.size.height > 0
    {
      icon.size = NSSize(width: 18 * icon.size.width / icon.size.height, height: 18)
      icon.lockFocus()
      NSColor.white.set()
      NSRect(origin: .zero, size: icon.size).fill(using: .sourceIn)
      icon.unlockFocus()
      icon.isTemplate = false
      item.button?.image = icon
      item.button?.imagePosition = .imageLeading
      item.button?.title = ""
      item.button?.setAccessibilityLabel("听录")
    }
    item.menu = menu
    summary.setFrameSize(summary.fittingSize)
    card.view = summary
    menu.addItem(card)
    menu.addItem(.separator())
    for (title, symbol, action) in [
      ("设置…", "gearshape", #selector(settings)),
      ("退出听录并停止服务", "power", #selector(quit)),
    ] {
      let command = NSMenuItem(title: title, action: action, keyEquivalent: "")
      command.image = NSImage(systemSymbolName: symbol, accessibilityDescription: nil)
      command.target = self
      menu.addItem(command)
    }
    m.onTick = { [weak self] s in
      guard let self = self else { return }
      if self.timer != nil, let button = self.item.button {
        let status = s?.active != nil ? (s?.stage ?? "") : (s == nil ? "离线" : "API 在线")
        button.toolTip = "听录 · " + status
        button.title = button.image == nil ? "听录 · " + status : ""
      }
      self.summary.setFrameSize(self.summary.fittingSize)
    }
    m.notice = "正在连接本机服务…"
    m.prepare()
    if Bundle.main.bundleIdentifier == "local.fanear.listen" || CommandLine.arguments.contains("--settings") { settings() }
  }
  func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
    m.prepare()
    settings()
    return true
  }
  func menuWillOpen(_ menu: NSMenu) {
    m.menuOpen = true
    let t = Timer(timeInterval: 3, repeats: true) { [weak self] _ in self?.m.tick() }
    timer = t
    t.tolerance = 0.4
    RunLoop.main.add(t, forMode: .eventTracking)
    m.tick()
  }
  func menuDidClose(_ menu: NSMenu) {
    m.stopSampling()
    timer?.invalidate()
    timer = nil
    item.button?.toolTip = "听录"
    item.button?.title = item.button?.image == nil ? "听录" : ""
  }
  @objc func settings() {
    m.scanModels()
    m.tick()
    if window == nil {
      let w = NSWindow(
        contentRect: NSRect(x: 0, y: 0, width: 500, height: 626),
        styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
      w.collectionBehavior = [.moveToActiveSpace]
      w.title = "听录设置"
      w.contentView = NSHostingView(rootView: SettingsPanel(m: m))
      w.isReleasedWhenClosed = false
      w.center()
      window = w
    }
    NSApp.activate(ignoringOtherApps: true)
    window?.makeKeyAndOrderFront(nil)
  }
  @objc func quit() { m.service(false, quit: true) }
}
let app = NSApplication.shared
let delegate = MenuController()
app.setActivationPolicy(.accessory)
app.delegate = delegate
app.run()
