import SvaaraKit

/// Patient-facing text in English and Hindi (same wording as the web voice check).
struct Strings {
    enum Language: String, CaseIterable, Identifiable {
        case en, hi
        var id: String { rawValue }
        var label: String { self == .en ? "EN" : "हिं" }
    }

    let language: Language
    private func t(_ en: String, _ hi: String) -> String { language == .en ? en : hi }

    // welcome
    var welcomeTitle: String { t("A 2-minute voice check", "2 मिनट की आवाज़ जांच") }
    var welcomeIntro: String {
        t("Svaara helps your clinic notice early signs of anaemia, breathing problems, voice changes and low mood from two short recordings.",
          "Svaara दो छोटी रिकॉर्डिंग से आपके क्लिनिक को एनीमिया, सांस की तकलीफ़, आवाज़ में बदलाव और उदासी के शुरुआती संकेत पहचानने में मदद करता है।")
    }
    var stepRecordTitle: String { t("Record two short sounds", "दो छोटी आवाज़ें रिकॉर्ड करें") }
    var stepRecordDetail: String { t("Say \"aaa\", then read a short passage.", "\"आ\" बोलें, फिर एक छोटा अंश पढ़ें।") }
    var stepCheckTitle: String { t("Checked on your phone", "आपके फ़ोन पर जांच") }
    var stepCheckDetail: String { t("We tell you straight away if a recording needs to be redone.", "रिकॉर्डिंग दोबारा करनी हो तो हम तुरंत बता देते हैं।") }
    var stepDoctorTitle: String { t("Your doctor reviews it", "आपके डॉक्टर देखेंगे") }
    var stepDoctorDetail: String { t("Results go to your clinic. This is not a diagnosis.", "नतीजे आपके क्लिनिक को जाते हैं। यह निदान नहीं है।") }
    var codeLabel: String { t("Your patient code", "आपका मरीज़ कोड") }
    var codeHelp: String { t("Your clinic gives you this code. It looks like SV-7K3P9Q.", "यह कोड आपका क्लिनिक देता है। यह SV-7K3P9Q जैसा दिखता है।") }
    var codeError: String { t("Codes look like SV- followed by 6 letters or numbers.", "कोड SV- और उसके बाद 6 अक्षर या अंक होता है।") }
    var rememberCode: String { t("Remember my code on this phone", "इस फ़ोन पर मेरा कोड याद रखें") }
    var continueLabel: String { t("Continue", "आगे बढ़ें") }

    // consent
    var consentTitle: String { t("Before we start", "शुरू करने से पहले") }
    var consentVoice: String { t("Your voice is analysed for features like pitch steadiness, breathiness and speaking pace.", "आपकी आवाज़ में स्थिरता, सांस और बोलने की गति जैसी बातें मापी जाती हैं।") }
    var consentPrivacy: String { t("Results go to your doctor. Recordings are not kept unless your clinic has turned storage on.", "नतीजे आपके डॉक्टर को जाते हैं। क्लिनिक ने स्टोरेज चालू न किया हो तो रिकॉर्डिंग नहीं रखी जाती।") }
    var consentNotDiagnosis: String { t("This is a screening aid, not a diagnosis. Your doctor decides what, if anything, is needed.", "यह जांच में मदद है, निदान नहीं। आगे क्या करना है, यह आपके डॉक्टर तय करेंगे।") }
    var consentQuiet: String { t("Find a quiet place and hold the phone 20 to 30 cm from your mouth.", "शांत जगह चुनें और फ़ोन को मुंह से 20-30 सेमी दूर रखें।") }
    var consentAgree: String { t("I agree to take part in this voice screening", "मैं इस आवाज़ जांच में भाग लेने के लिए सहमत हूँ") }
    var start: String { t("Start", "शुरू करें") }

    // tasks
    func taskTitle(_ task: ScreeningTask) -> String {
        task == .vowel ? t("Task 1 of 2: Say \"aaa\"", "काम 1/2: \"आ\" बोलें") : t("Task 2 of 2: Read aloud", "काम 2/2: पढ़कर सुनाएं")
    }
    func taskHelp(_ task: ScreeningTask) -> String {
        task == .vowel
            ? t("Take a normal breath, then say \"aaaa\" in a steady, comfortable voice. Recording stops by itself after 6 seconds.",
                "सामान्य सांस लें, फिर आराम से एक जैसी आवाज़ में \"आआआ\" बोलें। 6 सेकंड बाद रिकॉर्डिंग अपने आप रुक जाएगी।")
            : t("Read this passage in your normal voice and pace. Tap stop when you finish.",
                "यह अंश अपनी सामान्य आवाज़ और गति में पढ़ें। पूरा होने पर रोकें दबाएं।")
    }
    var passage: String {
        t("Every morning, my grandmother walks to the market near the old banyan tree. She buys fresh vegetables, a little rice, and sweet mangoes when they are in season. On the way home she stops to talk with her neighbours about the weather, the children and the price of tea. In the evening the whole family sits together, shares a simple meal, and listens to the radio before going to sleep.",
          "हर सुबह मेरी दादी पुराने बरगद के पेड़ के पास वाले बाज़ार जाती हैं। वे ताज़ी सब्ज़ियाँ, थोड़ा चावल और मौसम में मीठे आम खरीदती हैं। घर लौटते समय वे पड़ोसियों से मौसम, बच्चों और चाय के दाम के बारे में बातें करती हैं। शाम को पूरा परिवार साथ बैठकर सादा खाना खाता है और सोने से पहले रेडियो सुनता है।")
    }
    var tapToStart: String { t("Tap the microphone to start", "शुरू करने के लिए माइक दबाएं") }
    var recording: String { t("Recording. Tap to stop.", "रिकॉर्डिंग हो रही है। रोकने के लिए दबाएं।") }
    var recordAgain: String { t("Record again", "फिर से रिकॉर्ड करें") }
    var useAnyway: String { t("Use this recording anyway", "फिर भी यही रिकॉर्डिंग भेजें") }
    var next: String { t("Next", "आगे") }
    var micDenied: String { t("Microphone access is off. Turn it on in Settings to continue.", "माइक्रोफ़ोन की अनुमति बंद है। आगे बढ़ने के लिए सेटिंग्स में चालू करें।") }
    var openSettings: String { t("Open Settings", "सेटिंग्स खोलें") }

    // on-device quality check
    var qualityGood: String { t("Sounds good", "आवाज़ ठीक है") }
    var qualityRetake: String { t("Let's try that again", "चलिए एक बार फिर करते हैं") }
    var adviceGeneric: String { t("Record again in a quiet place, in your normal voice.", "शांत जगह पर, अपनी सामान्य आवाज़ में फिर रिकॉर्ड करें।") }
    func advice(_ issue: QualityIssue) -> String {
        switch issue {
        case .tooShort: return t("The recording was too short. Keep going a little longer.", "रिकॉर्डिंग बहुत छोटी थी। थोड़ी देर और बोलें।")
        case .tooQuiet: return t("We could hardly hear you. Hold the phone 20 to 30 cm from your mouth.", "आवाज़ बहुत धीमी थी। फ़ोन को मुंह से 20-30 सेमी दूर रखें।")
        case .tooLoud: return t("The sound was distorted. Move the phone a little further away.", "आवाज़ फट रही थी। फ़ोन थोड़ा दूर रखें।")
        case .noisy: return t("There is a lot of background noise. Try a quieter room.", "पीछे बहुत शोर है। किसी शांत कमरे में करें।")
        case .noVoice: return t("We could not hear a steady voice. Try again in your normal voice.", "स्थिर आवाज़ सुनाई नहीं दी। अपनी सामान्य आवाज़ में फिर करें।")
        }
    }
    func checkedWithCoreML(_ percent: Int) -> String {
        t("Checked on this iPhone with Core ML: \(percent)% likely to be accepted", "इस iPhone पर Core ML से जांचा गया: \(percent)% संभावना कि स्वीकार होगा")
    }
    var checkedWithRules: String { t("Checked on this iPhone", "इस iPhone पर जांचा गया") }

    // questions
    var questionsTitle: String { t("A few quick questions", "कुछ छोटे सवाल") }
    var questionsHelp: String { t("Optional, but they make the check more accurate. Over the last 2 weeks, how often have you been bothered by:", "ज़रूरी नहीं, पर इनसे जांच बेहतर होती है। पिछले 2 हफ़्तों में कितनी बार आपको परेशानी हुई:") }
    var symptomsTitle: String { t("Do you currently have any of these?", "क्या अभी आपको इनमें से कुछ है?") }
    var skip: String { t("Skip", "छोड़ें") }
    var submit: String { t("Submit", "भेजें") }
    var questions: [(id: String, text: String)] {
        [("phq1", t("Little interest or pleasure in doing things", "कामों में रुचि या आनंद की कमी")),
         ("phq2", t("Feeling down, depressed, or hopeless", "उदास, निराश या हताश महसूस करना")),
         ("gad1", t("Feeling nervous, anxious, or on edge", "घबराहट, चिंता या बेचैनी महसूस करना")),
         ("gad2", t("Not being able to stop or control worrying", "चिंता को रोक या नियंत्रित न कर पाना"))]
    }
    var answers: [String] {
        [t("Not at all", "बिल्कुल नहीं"), t("Several days", "कुछ दिन"),
         t("More than half the days", "आधे से ज़्यादा दिन"), t("Nearly every day", "लगभग हर दिन")]
    }
    var symptoms: [(id: String, text: String)] {
        [("fatigue", t("Unusual tiredness or weakness", "असामान्य थकान या कमज़ोरी")),
         ("dizziness", t("Dizziness or light-headedness", "चक्कर आना")),
         ("pallor", t("Pale skin, lips or nails", "त्वचा, होंठ या नाखून पीले पड़ना")),
         ("breathless", t("Short of breath on light activity", "हल्के काम में सांस फूलना")),
         ("cough", t("Cough lasting more than 2 weeks", "2 हफ़्ते से ज़्यादा खांसी")),
         ("wheeze", t("Wheezing or chest tightness", "सीने में जकड़न या सीटी जैसी आवाज़")),
         ("hoarse", t("Hoarse voice for more than 2 weeks", "2 हफ़्ते से ज़्यादा आवाज़ बैठना")),
         ("sleep", t("Trouble sleeping", "नींद की समस्या"))]
    }

    // upload & result
    var analysing: String { t("Analysing your voice…", "आपकी आवाज़ का विश्लेषण हो रहा है…") }
    var analysingHelp: String { t("This takes a few seconds.", "इसमें कुछ सेकंड लगते हैं।") }
    func resultTitle(_ level: ScreeningResult.Level) -> String {
        switch level {
        case .low: return t("All clear today", "आज सब ठीक है")
        case .moderate: return t("Worth a follow-up", "डॉक्टर से बात करना अच्छा रहेगा")
        case .high: return t("Please talk to your doctor", "कृपया अपने डॉक्टर से बात करें")
        case .insufficientData: return t("We need a clearer recording", "हमें साफ़ रिकॉर्डिंग चाहिए")
        }
    }
    var qualityTitle: String { t("About your recording", "आपकी रिकॉर्डिंग के बारे में") }
    var done: String { t("Done", "पूरा हुआ") }
    var tryAgain: String { t("Try again", "फिर कोशिश करें") }
    var emergency: String { t("Svaara is a screening aid and does not diagnose disease. In an emergency, call 112.", "Svaara जांच में मदद करता है, बीमारी का निदान नहीं करता। आपात स्थिति में 112 पर कॉल करें।") }
}
