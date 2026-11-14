# iOS integration

A patient app needs exactly one network call: `POST /api/v1/screenings`. There are two ways to integrate.

## Option A: native (recommended for an App Store app)

1. Copy [`ios/SvaaraClient.swift`](../ios/SvaaraClient.swift) into your Xcode project (iOS 15+, no dependencies).
2. Add `NSMicrophoneUsageDescription` to Info.plist.
3. Record the two tasks and submit:

```swift
let rec = SvaaraRecorder()
guard await SvaaraRecorder.requestPermission() else { return }

try rec.start(task: .vowel)          // UI: "Say 'aaa' steadily". Stops itself after 6 s
// ...wait for the user / timer...
let vowelURL = rec.stop()

try rec.start(task: .speech)         // UI: show the reading passage
// ...user taps Stop (10–40 s)...
let speechURL = rec.stop()

let client = SvaaraClient(baseURL: URL(string: "https://svaara.yourclinic.in")!, patientCode: "SV-7K3P9Q")
let result = try await client.submit(vowel: vowelURL, speech: speechURL,
                                     questionnaire: .init(phq1: 0, phq2: 1, gad1: 0, gad2: 0, symptoms: ["fatigue"]))
if result.retryNeeded {
    // show result.recordingQuality["vowel"]?.issues etc. and record again
} else {
    showMessage(result.message.en)            // or .hi
    if let help = result.supportLine { showMessage(help.en) }
}
```

### Why these recording settings matter
- **16 kHz, mono, 16-bit linear PCM (WAV)**: lossless, about 32 KB/s, so a whole check is under 1.5 MB. Compressed AAC/M4A is also accepted, but lossless gives the most reliable jitter, shimmer and HNR.
- **`AVAudioSession.Mode.measurement`**: turns off iOS automatic gain control and voice processing, which otherwise smooth out exactly the voice instabilities Svaara measures.
- **Built-in microphone**: Bluetooth headset microphones are narrow-band and distort the measures.
- Ask users to hold the phone 20–30 cm from the mouth in a quiet room. The server's quality gate rejects unusable recordings and returns plain-language reasons.

### Other details
- The `consent` field is sent as `true`. Show your own consent screen first (wording in `svaara/static/screen.html`).
- Questionnaire text in English and Hindi is served at `/static/questionnaire.json`, so you can render it from the server instead of hard-coding it.
- Error handling: `401` means an unknown code, `429` means too many checks in an hour, `422` means the audio couldn't be decoded, and `413` means the file is too large.
- Native apps are not subject to CORS, so no server configuration is needed.

## Option B: no native code

Open `https://svaara.yourclinic.in/screen?code=SV-7K3P9Q&lang=hi` in:
- **Safari**: users can tap Share → Add to Home Screen to get an app icon (PWA).
- **`WKWebView`** inside your app (iOS 15+ recommended for microphone capture). Set `NSMicrophoneUsageDescription`, use `configuration.allowsInlineMediaPlayback = true`, and implement `WKUIDelegate.webView(_:requestMediaCapturePermissionFor:initiatedByFrame:type:decisionHandler:)` to grant the microphone for your own domain.

The web app records 16 kHz WAV in the browser with the Web Audio API, so the audio is identical to the native path.

## Android
Use the same endpoint. With `AudioRecord` (16 kHz, mono, PCM-16, `VOICE_RECOGNITION` source to avoid AGC), write a WAV header and send it as multipart `vowel` / `speech`, or use the web app in Chrome or a WebView.
