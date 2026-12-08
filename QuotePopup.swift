// 명언알림 — 화면 중앙에 명언 하나를 잠깐 띄웠다가 사라지는 프로그램
// 한 번 실행 = 한 번 표시. 주기적 실행은 launchd(LaunchAgent)가 맡는다.
import AppKit

// MARK: - 명언 읽기 (quotes.md 의 "- 문구 — 출처" 줄)
struct Quote { let text: String; let author: String }

func loadQuotes(_ path: String) -> [Quote] {
    guard let raw = try? String(contentsOfFile: path, encoding: .utf8) else { return [] }
    return loadQuotes(from: raw)
}

func loadQuotes(from raw: String) -> [Quote] {
    var quotes: [Quote] = []
    var inList = false
    for line in raw.components(separatedBy: .newlines) {
        let t = line.trimmingCharacters(in: .whitespaces)
        if t.hasPrefix("## ") { inList = t.contains("명언 목록"); continue }
        guard inList, t.hasPrefix("- ") else { continue }
        let body = String(t.dropFirst(2))
        if let r = body.range(of: " — ", options: .backwards) {
            quotes.append(Quote(text: String(body[..<r.lowerBound]).trimmingCharacters(in: .whitespaces),
                                author: String(body[r.upperBound...]).trimmingCharacters(in: .whitespaces)))
        } else {
            quotes.append(Quote(text: body, author: ""))
        }
    }
    return quotes
}

// 직전에 띄운 명언은 (2개 이상이면) 연속으로 나오지 않게
func pickQuote(_ quotes: [Quote], stateFile: String) -> Quote? {
    guard !quotes.isEmpty else { return nil }
    let last = (try? String(contentsOfFile: stateFile, encoding: .utf8)).flatMap { Int($0) } ?? -1
    let avoidLast = quotes.count > 1 && quotes.indices.contains(last)
    let draw = Int.random(in: 0..<(quotes.count - (avoidLast ? 1 : 0)))
    let i = avoidLast && draw >= last ? draw + 1 : draw
    try? String(i).write(toFile: stateFile, atomically: true, encoding: .utf8)
    return quotes[i]
}

// MARK: - 터미널 명령

enum QuoteCommandError: LocalizedError {
    case invalidEntry, missingSection, lockFailed, noQuotes, numberOutOfRange(Int), unsupportedLine

    var errorDescription: String? {
        switch self {
        case .invalidEntry: return "명언과 출처는 비어 있지 않은 한 줄로 입력하세요. 문구 안에 ‘ — ’는 사용할 수 없습니다."
        case .missingSection: return "명언 목록 제목을 찾지 못했습니다."
        case .lockFailed: return "명언 목록을 잠그지 못했습니다."
        case .noQuotes: return "등록된 명언이 없습니다."
        case .numberOutOfRange(let count): return "명언 번호는 1부터 \(count) 사이로 입력하세요. 번호는 qp list에서 확인할 수 있습니다."
        case .unsupportedLine: return "이 명언은 다른 줄과 붙어 있어 삭제할 수 없습니다. quotes.md를 직접 편집하세요."
        }
    }
}

func lockQuotes(_ path: String) throws -> Int32 {
    let fd = open(path + ".lock", O_CREAT | O_RDWR, 0o600)
    guard fd >= 0 else { throw QuoteCommandError.lockFailed }
    guard flock(fd, LOCK_EX) == 0 else { close(fd); throw QuoteCommandError.lockFailed }
    return fd
}

// qp list 의 번호(1부터)에 해당하는 명언 줄을 지우고, 지운 명언을 돌려준다.
func removeQuote(number: Int, from path: String) throws -> Quote {
    let fd = try lockQuotes(path)
    defer { close(fd) }

    let file = URL(fileURLWithPath: path)
    let contents = try String(contentsOf: file, encoding: .utf8)
    var lines = contents.components(separatedBy: "\n")
    // loadQuotes 와 같은 규칙으로 읽되, 각 명언이 몇 번째 "\n" 줄에 있는지 함께 기록한다.
    var found: [(line: Int, quote: Quote, shared: Bool)] = []
    var inList = false
    for (index, line) in lines.enumerated() {
        let segments = line.components(separatedBy: .newlines)
        let shared = segments.filter { !$0.trimmingCharacters(in: .whitespaces).isEmpty }.count > 1
        for segment in segments {
            let t = segment.trimmingCharacters(in: .whitespaces)
            if t.hasPrefix("## ") { inList = t.contains("명언 목록"); continue }
            guard inList, t.hasPrefix("- ") else { continue }
            found.append((index, loadQuotes(from: "## 명언 목록\n" + t)[0], shared))
        }
    }
    guard !found.isEmpty else { throw QuoteCommandError.noQuotes }
    guard (1...found.count).contains(number) else { throw QuoteCommandError.numberOutOfRange(found.count) }
    let target = found[number - 1]
    guard !target.shared else { throw QuoteCommandError.unsupportedLine }
    lines.remove(at: target.line)
    try lines.joined(separator: "\n").write(to: file, atomically: true, encoding: .utf8)
    return target.quote
}

func addQuote(_ text: String, author: String?, to path: String) throws {
    let fields = [text, author].compactMap { $0 }
    guard fields.allSatisfy({ !$0.isEmpty && $0.rangeOfCharacter(from: .newlines) == nil && !$0.contains(" — ") }) else {
        throw QuoteCommandError.invalidEntry
    }

    let fd = try lockQuotes(path)
    defer { close(fd) }

    let file = URL(fileURLWithPath: path)
    let contents = try String(contentsOf: file, encoding: .utf8)
    var lines = contents.components(separatedBy: "\n")
    func heading(_ line: String) -> String { line.trimmingCharacters(in: .whitespacesAndNewlines) }
    guard let section = lines.lastIndex(where: { heading($0).hasPrefix("## ") && heading($0).contains("명언 목록") }) else {
        throw QuoteCommandError.missingSection
    }
    let nextSection = lines.indices.dropFirst(section + 1).first { heading(lines[$0]).hasPrefix("## ") }
    var insertion = nextSection ?? lines.endIndex
    while insertion > section + 1 && heading(lines[insertion - 1]).isEmpty { insertion -= 1 }
    let entry = "- " + fields.joined(separator: " — ")
    if lines.last?.isEmpty != true { lines.append("") }
    lines.insert(entry, at: insertion)
    try lines.joined(separator: "\n").write(to: file, atomically: true, encoding: .utf8)
}

let arguments = Array(CommandLine.arguments.dropFirst())
if arguments.first == "--quotes", arguments.count >= 3 {
    let path = arguments[1] + "/quotes.md"
    do {
        switch arguments[2] {
        case "list" where arguments.count == 3:
            _ = try String(contentsOfFile: path, encoding: .utf8)
            let quotes = loadQuotes(path)
            if quotes.isEmpty { print("등록된 명언이 없습니다.") }
            for (offset, quote) in quotes.enumerated() {
                let credit = quote.author.isEmpty ? "" : " — " + quote.author
                print("\(offset + 1). \(quote.text)\(credit)")
            }
        case "add" where (4...5).contains(arguments.count):
            let text = arguments[3].trimmingCharacters(in: .whitespaces)
            let author = arguments.count == 5 ? arguments[4].trimmingCharacters(in: .whitespaces) : nil
            try addQuote(text, author: author, to: path)
            print("명언을 추가했습니다.")
        case "remove" where arguments.count == 4
            && !arguments[3].isEmpty && arguments[3].allSatisfy({ $0.isASCII && $0.isNumber }):
            let quote = try removeQuote(number: Int(arguments[3]) ?? Int.max, from: path)
            let credit = quote.author.isEmpty ? "" : " — " + quote.author
            print("명언을 삭제했습니다: \(quote.text)\(credit)")
        default:
            FileHandle.standardError.write(Data("사용법: qp list | qp add '문구' ['출처'] | qp remove 번호\n".utf8))
            exit(2)
        }
        exit(0)
    } catch {
        FileHandle.standardError.write(Data(("명언 목록 오류: \(error.localizedDescription)\n").utf8))
        exit(1)
    }
}

// MARK: - 팝업 시간 설정

struct PopupTiming: Codable {
    let interval: Double
    let duration: Double

    static func parse(_ interval: String, _ duration: String) -> PopupTiming? {
        guard let minutes = Double(interval), let seconds = Double(duration) else { return nil }
        let timing = PopupTiming(interval: minutes, duration: seconds)
        return timing.isValid ? timing : nil
    }

    var isValid: Bool {
        interval.isFinite && interval > 0 && interval <= 1440
            && duration.isFinite && duration > 0 && duration <= 3600
    }

    static func file(in directory: String) -> URL {
        URL(fileURLWithPath: directory).appendingPathComponent("timing.json")
    }

    static func read(in directory: String) -> PopupTiming? {
        guard let data = try? Data(contentsOf: file(in: directory)),
              let timing = try? JSONDecoder().decode(PopupTiming.self, from: data),
              timing.isValid else { return nil }
        return timing
    }

    var description: String { "화면 사용 시간 \(interval)분마다 \(duration)초 동안 표시" }
}

if arguments.first == "--validate-settings" {
    exit(arguments.count == 3 && PopupTiming.parse(arguments[1], arguments[2]) != nil ? 0 : 1)
}

if arguments.first == "--timing", arguments.count >= 4 {
    let directory = arguments[1]
    let operation = arguments[2]
    if operation == "show", arguments.count == 5,
       let fallback = PopupTiming.parse(arguments[3], arguments[4]) {
        print((PopupTiming.read(in: directory) ?? fallback).description)
        exit(0)
    }
    if operation == "set", arguments.count == 5,
       let timing = PopupTiming.parse(arguments[3], arguments[4]) {
        do {
            try JSONEncoder().encode(timing).write(to: PopupTiming.file(in: directory), options: .atomic)
            print(timing.description)
            exit(0)
        } catch {
            FileHandle.standardError.write(Data("설정을 저장하지 못했습니다: \(error.localizedDescription)\n".utf8))
            exit(1)
        }
    }
    FileHandle.standardError.write(Data("간격은 0 초과 1440 이하(분), 표시 시간은 0 초과 3600 이하(초)로 입력하세요.\n".utf8))
    exit(2)
}

// MARK: - 상주 모드 (launchd 가 실행): 화면이 켜져 있던 시간만 세어서 주기마다 명언 띄우기
// 사용법: QuotePopup --daemon <폴더> <간격(분)> <표시 시간(초)>
if CommandLine.arguments.count > 1 && CommandLine.arguments[1] == "--daemon" {
    let a = CommandLine.arguments
    let home = a.count > 2 ? a[2] : (a[0] as NSString).deletingLastPathComponent
    let fallback = PopupTiming.parse(a.count > 3 ? a[3] : "25", a.count > 4 ? a[4] : "7")
        ?? PopupTiming(interval: 25, duration: 7)
    let exe = Bundle.main.executablePath ?? a[0]
    let stamp = DateFormatter(); stamp.dateFormat = "yyyy-MM-dd HH:mm:ss"
    func log(_ m: String) { print("[\(stamp.string(from: Date()))] \(m)"); fflush(stdout) }

    // 화면이 켜져 있고, 잠금 화면이 아니고, 이 사용자가 지금 쓰고 있는 세션일 때만 true
    func screenActive() -> Bool {
        if CGDisplayIsAsleep(CGMainDisplayID()) != 0 { return false }
        if let d = CGSessionCopyCurrentDictionary() as? [String: Any] {
            if (d["CGSSessionScreenIsLocked"] as? Bool) == true { return false }
            if (d["kCGSSessionOnConsoleKey"] as? Bool) == false { return false }
        }
        return true
    }

    var onTime: Double = 0          // 화면이 켜져 있던 누적 시간(초)
    var lastTick = ProcessInfo.processInfo.systemUptime
    var popup: Process?
    var manualCycle = false

    func showQuote(duration: Double) -> Bool {
        guard !loadQuotes(home + "/quotes.md").isEmpty else {
            log("표시 실패: 명언 목록이 비어 있습니다")
            return false
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: exe)
        process.arguments = [home, String(duration)]
        do {
            try process.run()
            if let previous = popup, previous.isRunning { previous.terminate() }
            popup = process
            return true
        } catch {
            log("표시 실패: \(error)")
            return false
        }
    }

    signal(SIGUSR1, SIG_IGN)
    let showNow = DispatchSource.makeSignalSource(signal: SIGUSR1, queue: .main)
    showNow.setEventHandler {
        let timing = PopupTiming.read(in: home) ?? fallback
        guard screenActive(), showQuote(duration: timing.duration) else { return }
        onTime = 0
        lastTick = ProcessInfo.processInfo.systemUptime
        manualCycle = true
        log("명언 즉시 표시 (\(timing.duration)초), 25분 타이머 재시작")
    }
    showNow.resume()

    let timer = Timer(timeInterval: 1, repeats: true) { _ in
        let now = ProcessInfo.processInfo.systemUptime
        let dt = min(max(now - lastTick, 0), 2)   // 잠자기에서 깨어난 직후의 큰 간격은 세지 않음
        lastTick = now
        guard screenActive() else { return }
        if !manualCycle && popup?.isRunning == true { return }
        onTime += dt
        let timing = PopupTiming.read(in: home) ?? fallback
        let interval = manualCycle ? 25 : timing.interval
        if onTime >= interval * 60, showQuote(duration: timing.duration) {
            onTime = 0
            manualCycle = false
            log("명언 표시 (\(timing.duration)초)")
        }
    }
    RunLoop.main.add(timer, forMode: .common)
    log("시작: \((PopupTiming.read(in: home) ?? fallback).description)")
    withExtendedLifetime(showNow) { RunLoop.main.run() }
    exit(0)
}

// MARK: - 설정
let dir = CommandLine.arguments.count > 1 ? CommandLine.arguments[1]
        : (CommandLine.arguments[0] as NSString).deletingLastPathComponent
let showSeconds: Double = CommandLine.arguments.count > 2 ? PopupTiming.parse("25", CommandLine.arguments[2])?.duration ?? 7 : 7

// 세 번째 인자로 번호(0부터)를 주면 그 명언을 띄움 (demo.sh 용). 없으면 무작위
let allQuotes = loadQuotes(dir + "/quotes.md")
let fixedIndex = CommandLine.arguments.count > 3 ? Int(CommandLine.arguments[3]) : nil
let chosen = fixedIndex.flatMap { allQuotes.indices.contains($0) ? allQuotes[$0] : nil }
guard let quote = chosen ?? pickQuote(allQuotes, stateFile: dir + "/.last") else {
    FileHandle.standardError.write("quotes.md 에서 명언을 찾지 못했습니다: \(dir)/quotes.md\n".data(using: .utf8)!)
    exit(1)
}

// MARK: - 창
final class ClickableWindow: NSWindow {
    var onClick: (() -> Void)?
    override var canBecomeKey: Bool { true }
    override func mouseDown(with event: NSEvent) { onClick?() }
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)   // Dock 아이콘 없음

guard let screen = NSScreen.screens.first(where: { NSMouseInRect(NSEvent.mouseLocation, $0.frame, false) }) ?? NSScreen.main else {
    exit(1)
}
let width = min(760, screen.visibleFrame.width - 80)

// 본문
let textLabel = NSTextField(wrappingLabelWithString: "“\(quote.text)”")
textLabel.font = NSFont(name: "NanumPen", size: 52) ?? .systemFont(ofSize: 28, weight: .medium)   // 나눔손글씨 펜
textLabel.textColor = .white
textLabel.alignment = .center
textLabel.preferredMaxLayoutWidth = width - 120

let authorLabel = NSTextField(labelWithString: quote.author.isEmpty ? "" : "— \(quote.author)")
authorLabel.font = NSFont(name: "NanumBrush", size: 34) ?? .systemFont(ofSize: 18)   // 나눔손글씨 붓
authorLabel.textColor = NSColor.white.withAlphaComponent(0.8)

// 배경이 더 투명해져도 글씨가 읽히도록 은은한 그림자
let textShadow = NSShadow()
textShadow.shadowColor = NSColor.black.withAlphaComponent(0.6); textShadow.shadowBlurRadius = 6
textShadow.shadowOffset = NSSize(width: 0, height: -1)

// 글자를 세로로 길쭉하게: expansion 이 음수면 가로 폭이 좁아짐 (-0.25 ≈ 78%)
let condense: CGFloat = -0.25
for label in [textLabel, authorLabel] {
    let para = NSMutableParagraphStyle(); para.alignment = .center
    label.attributedStringValue = NSAttributedString(string: label.stringValue, attributes: [
        .font: label.font!, .foregroundColor: label.textColor!, .shadow: textShadow,
        .expansion: condense, .paragraphStyle: para,
    ])
}
authorLabel.alignment = .center

// 현재 시각 (24시간제 HH:mm:ss). 매초 '정각'에 맞춰 갱신
let clockLabel = NSTextField(labelWithString: "")
clockLabel.alignment = .center
let clockFormatter = DateFormatter()
clockFormatter.locale = Locale(identifier: "en_US_POSIX")
clockFormatter.dateFormat = "HH:mm:ss"
let clockFont = NSFont(name: "NanumPen", size: 36) ?? .monospacedDigitSystemFont(ofSize: 24, weight: .light)   // 본문과 같은 손글씨
func updateClock() {
    let para = NSMutableParagraphStyle(); para.alignment = .center
    clockLabel.attributedStringValue = NSAttributedString(string: clockFormatter.string(from: Date()), attributes: [
        .font: clockFont, .foregroundColor: NSColor.white.withAlphaComponent(0.75),
        .shadow: textShadow, .kern: 1.0, .expansion: condense, .paragraphStyle: para,
    ])
}
updateClock()
// 다음 초 경계까지 기다렸다가 갱신 → 매번 경계를 다시 계산해서 오차가 쌓이지 않음
func scheduleNextTick() {
    let now = Date().timeIntervalSince1970
    let delay = (floor(now) + 1) - now + 0.002
    let t = Timer(timeInterval: delay, repeats: false) { _ in updateClock(); scheduleNextTick() }
    t.tolerance = 0
    RunLoop.main.add(t, forMode: .common)
}
scheduleNextTick()

let stack = NSStackView(views: [textLabel, authorLabel, clockLabel])
stack.orientation = .vertical
stack.spacing = 18
stack.setCustomSpacing(22, after: authorLabel)
stack.edgeInsets = NSEdgeInsets(top: 52, left: 60, bottom: 36, right: 60)
stack.translatesAutoresizingMaskIntoConstraints = false

let bg = NSVisualEffectView()
bg.material = .hudWindow
bg.appearance = NSAppearance(named: .vibrantDark)
bg.blendingMode = .behindWindow
bg.state = .active
bg.wantsLayer = true
bg.layer?.cornerRadius = 28
bg.layer?.masksToBounds = true
bg.alphaValue = 0.9          // 배경 투명도 (1 = 불투명, 0 = 완전 투명). 글씨에는 영향 없음
bg.translatesAutoresizingMaskIntoConstraints = false

let container = NSView()
container.addSubview(bg)
container.addSubview(stack)
NSLayoutConstraint.activate([
    stack.leadingAnchor.constraint(equalTo: container.leadingAnchor),
    stack.trailingAnchor.constraint(equalTo: container.trailingAnchor),
    stack.topAnchor.constraint(equalTo: container.topAnchor),
    stack.bottomAnchor.constraint(equalTo: container.bottomAnchor),
    stack.widthAnchor.constraint(equalToConstant: width),
    bg.leadingAnchor.constraint(equalTo: container.leadingAnchor),
    bg.trailingAnchor.constraint(equalTo: container.trailingAnchor),
    bg.topAnchor.constraint(equalTo: container.topAnchor),
    bg.bottomAnchor.constraint(equalTo: container.bottomAnchor),
])
container.layoutSubtreeIfNeeded()
let size = stack.fittingSize

let frame = NSRect(x: screen.frame.midX - size.width / 2, y: screen.frame.midY - size.height / 2,
                   width: size.width, height: size.height)
let window = ClickableWindow(contentRect: frame, styleMask: .borderless, backing: .buffered, defer: false)
window.isOpaque = false
window.backgroundColor = .clear
window.hasShadow = false   // 반투명 카드에 창 그림자가 생기면 테두리가 탁해 보임
window.level = .floating
window.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .stationary]
window.contentView = container
window.alphaValue = 0

var closing = false
func dismiss() {
    if closing { return }
    closing = true
    NSAnimationContext.runAnimationGroup({ $0.duration = 0.6; window.animator().alphaValue = 0 },
                                         completionHandler: { app.terminate(nil) })
}
window.onClick = dismiss   // 클릭하면 바로 닫힘

window.orderFrontRegardless()
NSAnimationContext.runAnimationGroup { $0.duration = 0.6; window.animator().alphaValue = 1 }
DispatchQueue.main.asyncAfter(deadline: .now() + showSeconds) { dismiss() }

app.run()
