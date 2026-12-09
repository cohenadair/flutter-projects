// Prints "start end word" for an audio file, using the on-device speech model.
// Build: swiftc transcribe.swift -o <dir>/transcribe   Run: <dir>/transcribe a.wav
import Speech
import AVFoundation

let url = URL(fileURLWithPath: CommandLine.arguments[1])
let installed = await SpeechTranscriber.installedLocales
guard let locale = installed.first(where: { $0.identifier.hasPrefix("en") }) else {
    print("no English model installed:", installed.map(\.identifier)); exit(2)
}
let t = SpeechTranscriber(locale: locale, transcriptionOptions: [], reportingOptions: [], attributeOptions: [.audioTimeRange])
let analyzer = SpeechAnalyzer(modules: [t])
let reader = Task {
    for try await r in t.results {
        for run in r.text.runs {
            if let tr = run.audioTimeRange {
                print(String(format: "%6.2f %6.2f  ", tr.start.seconds, tr.end.seconds) + String(r.text[run.range].characters))
            }
        }
    }
}
let file = try AVAudioFile(forReading: url)
if let last = try await analyzer.analyzeSequence(from: file) { try await analyzer.finalizeAndFinish(through: last) }
try await reader.value
