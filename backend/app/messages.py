"""Multilingual message templates (English / Hindi / Odia).

Keys: "en", "hi", "or" (ISO 639-1 for Odia). Lineman.language "odia" -> "or",
"hindi" -> "hi".

# LLM-PLUG-IN POINT ----------------------------------------------------------
# `build_work_message()` is pure templating. To have an LLM write friendlier or
# context-aware instructions, call it here and fall back to the templates on error.
# ---------------------------------------------------------------------------
"""

LANG_CODE = {"odia": "or", "hindi": "hi", "english": "en"}
CODE_NAME = {"or": "odia", "hi": "hindi", "en": "english"}

# Buttons shown when a lineman links Telegram (or sends /language).
LANG_BUTTONS = {"ଓଡ଼ିଆ": "or", "हिन्दी": "hi", "English": "en"}
LANG_KEYBOARD = {"keyboard": [[{"text": t} for t in LANG_BUTTONS]], "resize_keyboard": True, "one_time_keyboard": True}
CHOOSE_LANGUAGE = ("ଦୟାକରି ଆପଣଙ୍କ ଭାଷା ବାଛନ୍ତୁ।\n"
                   "कृपया अपनी भाषा चुनें।\n"
                   "Please choose your language.\n\n"
                   "Work orders will come in this language, as text and voice.")


def lang_of(lineman: dict | None) -> str:
    """Language name for a lineman: the one he picked in Telegram, else his default."""
    if not lineman:
        return "english"
    return CODE_NAME.get(lineman.get("chat_lang") or "") or lineman.get("language") or "english"

VILLAGE_LOCAL = {
    "Khordha":  {"hi": "खोरधा",  "or": "ଖୋର୍ଦ୍ଧା"},
    "Balianta": {"hi": "बलियंता", "or": "ବାଲିଅନ୍ତା"},
    "Pipili":   {"hi": "पिपिली",  "or": "ପିପିଲି"},
    "Jatni":    {"hi": "जटनी",   "or": "ଜଟଣୀ"},
    "Tangi":    {"hi": "टांगी",   "or": "ଟାଙ୍ଗି"},
    "Begunia":  {"hi": "बेगुनिया", "or": "ବେଗୁନିଆ"},
    "Bolagarh": {"hi": "बोलगढ़",  "or": "ବୋଲଗଡ଼"},
    "Chandaka": {"hi": "चंदका",  "or": "ଚନ୍ଦକା"},
    # Bhubaneswar localities (local script so the text, and the voice reading it, sound natural)
    "Saheed Nagar": {"hi": "शहीद नगर", "or": "ଶହୀଦ ନଗର"},
    "Patia": {"hi": "पटिया", "or": "ପାଟିଆ"},
    "Chandrasekharpur": {"hi": "चंद्रशेखरपुर", "or": "ଚନ୍ଦ୍ରଶେଖରପୁର"},
    "Nayapalli": {"hi": "नयापल्ली", "or": "ନୟାପଲ୍ଲୀ"},
    "Old Town": {"hi": "ओल्ड टाउन", "or": "ପୁରୁଣା ସହର"},
    "Rasulgarh": {"hi": "रसूलगढ़", "or": "ରସୁଲଗଡ଼"},
    "Khandagiri": {"hi": "खंडगिरि", "or": "ଖଣ୍ଡଗିରି"},
    "Baramunda": {"hi": "बारामुंडा", "or": "ବରମୁଣ୍ଡା"},
    "Jaydev Vihar": {"hi": "जयदेव विहार", "or": "ଜୟଦେବ ବିହାର"},
    "Mancheswar": {"hi": "मंचेश्वर", "or": "ମଞ୍ଚେଶ୍ୱର"},
    "Ashok Nagar": {"hi": "अशोक नगर", "or": "ଅଶୋକ ନଗର"},
    "Ghatikia": {"hi": "घाटिकिया", "or": "ଘାଟିକିଆ"},
    "Sundarpada": {"hi": "सुंदरपदा", "or": "ସୁନ୍ଦରପଦା"},
    "Tamando": {"hi": "तमांडो", "or": "ତମାଣ୍ଡୋ"},
    "Dumduma": {"hi": "डुमडुमा", "or": "ଡୁମଡୁମା"},
    "Pokhariput": {"hi": "पोखरीपुट", "or": "ପୋଖରୀପୁଟ"},
    "Laxmisagar": {"hi": "लक्ष्मीसागर", "or": "ଲକ୍ଷ୍ମୀସାଗର"},
    "Bomikhal": {"hi": "बोमिखाल", "or": "ବୋମିଖାଲ"},
    "Palasuni": {"hi": "पलासुनी", "or": "ପଲାସୁଣି"},
    "VSS Nagar": {"hi": "वीएसएस नगर", "or": "ଭିଏସଏସ ନଗର"},
    "Acharya Vihar": {"hi": "आचार्य विहार", "or": "ଆଚାର୍ଯ୍ୟ ବିହାର"},
    "IRC Village": {"hi": "आईआरसी विलेज", "or": "ଆଇଆରସି ଭିଲେଜ"},
    "Bapuji Nagar": {"hi": "बापूजी नगर", "or": "ବାପୁଜୀ ନଗର"},
    "Kharavela Nagar": {"hi": "खारवेल नगर", "or": "ଖାରବେଳ ନଗର"},
    "Sailashree Vihar": {"hi": "शैलश्री विहार", "or": "ଶୈଳଶ୍ରୀ ବିହାର"},
    "Infocity": {"hi": "इन्फोसिटी", "or": "ଇନଫୋସିଟି"},
    "Nandankanan": {"hi": "नंदनकानन", "or": "ନନ୍ଦନକାନନ"},
    "Uttara": {"hi": "उत्तरा", "or": "ଉତ୍ତରା"},
    "Lingipur": {"hi": "लिंगीपुर", "or": "ଲିଙ୍ଗିପୁର"},
    "Gothapatna": {"hi": "गोठपटना", "or": "ଗୋଠପାଟଣା"},
    "Andharua": {"hi": "अंधारुआ", "or": "ଅନ୍ଧାରୁଆ"},
    "Damana": {"hi": "दमना", "or": "ଦମଣା"},
    "Raghunathpur": {"hi": "रघुनाथपुर", "or": "ରଘୁନାଥପୁର"},
    "Kalpana Square": {"hi": "कल्पना चौक", "or": "କଳ୍ପନା ଛକ"},
    "Sampur": {"hi": "सम्पुर", "or": "ସମ୍ପୁର"},
    "Jharpada": {"hi": "झारपड़ा", "or": "ଝାରପଡ଼ା"},
    "Satya Nagar": {"hi": "सत्य नगर", "or": "ସତ୍ୟ ନଗର"},
    "Bhimatangi": {"hi": "भीमटांगी", "or": "ଭୀମଟାଙ୍ଗି"},
    "Chintamaniswar": {"hi": "चिंतामणीश्वर", "or": "ଚିନ୍ତାମଣିଶ୍ୱର"},
    "Aiginia": {"hi": "आईगिनिया", "or": "ଆଇଗିଣିଆ"},
    "Jagamara": {"hi": "जगमारा", "or": "ଜଗମରା"},
    "Siripur": {"hi": "सिरीपुर", "or": "ସିରିପୁର"},
}

# What the lineman is told about the fault.
FAULT_TEXT = {
    "Moisture or low-energy discharge": {
        "en": "The oil seems to be absorbing moisture.",
        "hi": "तेल में नमी आ रही लगती है।",
        "or": "ତେଲରେ ଆର୍ଦ୍ରତା ପଶୁଥିବା ପରି ଲାଗୁଛି।"},
    "Overload": {
        "en": "It is overloaded and the oil is getting too hot.",
        "hi": "ट्रांसफॉर्मर ओवरलोड है और तेल बहुत गरम हो रहा है।",
        "or": "ଟ୍ରାନ୍ସଫର୍ମର ଓଭରଲୋଡ୍ ଅଛି ଏବଂ ତେଲ ବହୁତ ଗରମ ହେଉଛି।"},
    "Partial discharge": {
        "en": "There are signs of partial discharge (insulation breaking down).",
        "hi": "इन्सुलेशन खराब होने (पार्शियल डिस्चार्ज) के संकेत हैं।",
        "or": "ଇନସୁଲେସନ୍ ଖରାପ ହେବା (ପାର୍ସିଆଲ ଡିସଚାର୍ଜ) ର ସଙ୍କେତ ଅଛି।"},
    "Arcing": {
        "en": "There are signs of arcing inside the tank. Do not touch it while live.",
        "hi": "टैंक के अंदर आर्किंग के संकेत हैं। चालू हालत में न छुएँ।",
        "or": "ଟାଙ୍କି ଭିତରେ ଆର୍କିଂ ର ସଙ୍କେତ ଅଛି। ଚାଲୁ ଥିବା ବେଳେ ଛୁଅଁନ୍ତୁ ନାହିଁ।"},
    "Severe overheating": {
        "en": "There is a hot spot inside; the insulation is overheating.",
        "hi": "अंदर हॉट-स्पॉट है; इन्सुलेशन बहुत गरम हो रहा है।",
        "or": "ଭିତରେ ହଟ୍-ସ୍ପଟ୍ ଅଛି; ଇନସୁଲେସନ୍ ବହୁତ ଗରମ ହେଉଛି।"},
    "Moderate overheating": {
        "en": "The oil shows signs of overheating.",
        "hi": "तेल ज़्यादा गरम होने के संकेत दिखा रहा है।",
        "or": "ତେଲ ଅଧିକ ଗରମ ହେବାର ସଙ୍କେତ ଦେଖାଉଛି।"},
}
FAULT_TEXT["Under observation"] = {
    "en": "Some readings are abnormal; please inspect it.",
    "hi": "कुछ रीडिंग असामान्य हैं; कृपया जाँच करें।",
    "or": "କିଛି ରିଡିଂ ଅସ୍ୱାଭାବିକ ଅଛି; ଦୟାକରି ଯାଞ୍ଚ କରନ୍ତୁ।"}

# Tools / spares in three languages (English is also used on the work order).
TOOL_TEXT = {
    "New silica gel breather": {"hi": "नया सिलिका जेल ब्रीदर", "or": "ନୂଆ ସିଲିକା ଜେଲ ବ୍ରିଦର"},
    "Oil sample kit": {"hi": "तेल सैंपल किट", "or": "ତେଲ ନମୁନା କିଟ୍"},
    "Clamp meter": {"hi": "क्लैंप मीटर", "or": "କ୍ଲାମ୍ପ ମିଟର"},
    "Spare LT fuse set": {"hi": "अतिरिक्त LT फ्यूज़ सेट", "or": "ଅତିରିକ୍ତ LT ଫ୍ୟୁଜ୍ ସେଟ୍"},
    "IR thermometer": {"hi": "IR थर्मामीटर", "or": "IR ଥର୍ମୋମିଟର"},
    "Load balancing jumpers": {"hi": "लोड बैलेंसिंग जम्पर", "or": "ଲୋଡ୍ ବାଲାନ୍ସିଂ ଜମ୍ପର"},
    "Insulation resistance tester (Megger)": {"hi": "मेगर (इन्सुलेशन टेस्टर)", "or": "ମେଗର (ଇନସୁଲେସନ୍ ଟେଷ୍ଟର)"},
    "Spare HV bushing": {"hi": "अतिरिक्त HV बुशिंग", "or": "ଅତିରିକ୍ତ HV ବୁସିଂ"},
    "Cleaning cloth and solvent": {"hi": "सफाई कपड़ा और सॉल्वेंट", "or": "ସଫା କପଡ଼ା ଓ ସଲଭେଣ୍ଟ"},
    "Earthing / discharge rod": {"hi": "अर्थिंग रॉड", "or": "ଆର୍ଥିଂ ରଡ୍"},
    "Insulated gloves and PPE": {"hi": "इन्सुलेटेड दस्ताने और सुरक्षा उपकरण", "or": "ଇନସୁଲେଟେଡ୍ ଗ୍ଲୋଭସ୍ ଓ ସୁରକ୍ଷା ସାମଗ୍ରୀ"},
    "Spare tap-changer contacts": {"hi": "अतिरिक्त टैप-चेंजर कॉन्टैक्ट", "or": "ଅତିରିକ୍ତ ଟ୍ୟାପ୍-ଚେଞ୍ଜର କଣ୍ଟାକ୍ଟ"},
    "Transformer oil (top-up, 20 L)": {"hi": "ट्रांसफॉर्मर तेल (20 लीटर)", "or": "ଟ୍ରାନ୍ସଫର୍ମର ତେଲ (20 ଲିଟର)"},
    "Torque wrench and lugs": {"hi": "टॉर्क रिंच और लग", "or": "ଟର୍କ ରେଞ୍ଚ ଓ ଲଗ୍"},
}

WHEN = {
    "P1": {"en": "Today, as soon as possible,", "hi": "आज ही, जितनी जल्दी हो सके,", "or": "ଆଜି ହିଁ, ଯେତେ ଶୀଘ୍ର ସମ୍ଭବ,"},
    "P2": {"en": "Tomorrow morning", "hi": "कल सुबह", "or": "କାଲି ସକାଳେ"},
    "P3": {"en": "Within this week", "hi": "इसी हफ्ते", "or": "ଏହି ସପ୍ତାହ ଭିତରେ"},
}

# Bot replies.
REPLIES = {
    "welcome": {
        "en": "Namaskar {name}! You are linked to Bidyut Rakshak. Work orders will arrive here as text and voice. After a repair, send a photo of the work. Send /tickets to see your work orders, /language to change language, /stop to unlink.",
        "hi": "नमस्कार {name}! आप बिद्युत रक्षक से जुड़ गए हैं। काम के आदेश यहीं लिखकर और आवाज़ में आएँगे। मरम्मत के बाद काम की फोटो भेजें। अपने काम के आदेश देखने के लिए /tickets, भाषा बदलने के लिए /language, अनलिंक के लिए /stop भेजें।",
        "or": "ନମସ୍କାର {name}! ଆପଣ ବିଦ୍ୟୁତ ରକ୍ଷକ ସହ ଯୋଡ଼ି ହୋଇଗଲେ। କାମ ଆଦେଶ ଏଠାରେ ଲେଖା ଓ ସ୍ୱର ଆକାରରେ ଆସିବ। ମରାମତି ପରେ କାମର ଫଟୋ ପଠାନ୍ତୁ। ଆପଣଙ୍କ କାମ ଆଦେଶ ଦେଖିବାକୁ /tickets, ଭାଷା ବଦଳାଇବାକୁ /language, ଅନଲିଙ୍କ ପାଇଁ /stop ପଠାନ୍ତୁ।"},
    "photo_received": {
        "en": "Photo received. Waiting for review.",
        "hi": "फोटो मिल गई। समीक्षा का इंतज़ार है।",
        "or": "ଫଟୋ ମିଳିଗଲା। ସମୀକ୍ଷା ପାଇଁ ଅପେକ୍ଷା କରୁଛି।"},
    "no_ticket": {
        "en": "No open ticket found for you.",
        "hi": "आपके लिए कोई खुला टिकट नहीं मिला।",
        "or": "ଆପଣଙ୍କ ପାଇଁ କୌଣସି ଖୋଲା ଟିକେଟ୍ ମିଳିଲା ନାହିଁ।"},
    "send_photo": {
        "en": "Thank you. Please send a photo of the repair.",
        "hi": "धन्यवाद। कृपया मरम्मत की फोटो भेजें।",
        "or": "ଧନ୍ୟବାଦ। ଦୟାକରି ମରାମତିର ଫଟୋ ପଠାନ୍ତୁ।"},
    "closed": {
        "en": "Ticket {wo} closed, thank you.",
        "hi": "टिकट {wo} बंद हो गया, धन्यवाद।",
        "or": "ଟିକେଟ୍ {wo} ବନ୍ଦ ହେଲା, ଧନ୍ୟବାଦ।"},
    "retake": {
        "en": "Photo not accepted for {wo}, please retake and send again.",
        "hi": "{wo} की फोटो स्वीकार नहीं हुई, कृपया दोबारा फोटो लेकर भेजें।",
        "or": "{wo} ର ଫଟୋ ଗ୍ରହଣ ହେଲା ନାହିଁ, ଦୟାକରି ପୁଣି ଫଟୋ ଉଠାଇ ପଠାନ୍ତୁ।"},
    "escalated": {
        "en": "{wo}: Sent to an engineer for review.",
        "hi": "{wo}: समीक्षा के लिए इंजीनियर को भेजा गया।",
        "or": "{wo}: ସମୀକ୍ଷା ପାଇଁ ଇଞ୍ଜିନିୟରଙ୍କ ପାଖକୁ ପଠାଗଲା।"},
    "stop_confirm": {
        "en": "Do you want to unlink this phone? You will stop receiving work orders. Tap YES to confirm or NO to stay linked.",
        "hi": "क्या आप इस फोन को अनलिंक करना चाहते हैं? आपको काम के आदेश मिलना बंद हो जाएगा। पुष्टि के लिए YES दबाएँ, जुड़े रहने के लिए NO।",
        "or": "ଆପଣ ଏହି ଫୋନ୍ ଅନଲିଙ୍କ କରିବାକୁ ଚାହାଁନ୍ତି କି? ଆପଣଙ୍କୁ ଆଉ କାମ ଆଦେଶ ଆସିବ ନାହିଁ। ନିଶ୍ଚିତ କରିବାକୁ YES ଦବାନ୍ତୁ, ଯୋଡ଼ି ରହିବାକୁ NO।"},
    "unlinked": {
        "en": "You are unlinked. No more work orders will come here. Thank you for your service! Press /start any time to join again.",
        "hi": "आप अनलिंक हो गए हैं। अब यहाँ काम के आदेश नहीं आएँगे। आपकी सेवा के लिए धन्यवाद! फिर से जुड़ने के लिए कभी भी /start दबाएँ।",
        "or": "ଆପଣ ଅନଲିଙ୍କ ହୋଇଗଲେ। ଏଠାକୁ ଆଉ କାମ ଆଦେଶ ଆସିବ ନାହିଁ। ଆପଣଙ୍କ ସେବା ପାଇଁ ଧନ୍ୟବାଦ! ପୁଣି ଯୋଡ଼ିବାକୁ ଯେକୌଣସି ସମୟରେ /start ଦବାନ୍ତୁ।"},
    "stop_cancelled": {
        "en": "OK, you are still linked. Work orders will keep coming here.",
        "hi": "ठीक है, आप जुड़े हुए हैं। काम के आदेश यहीं आते रहेंगे।",
        "or": "ଠିକ୍ ଅଛି, ଆପଣ ଯୋଡ଼ି ହୋଇ ରହିଛନ୍ତି। କାମ ଆଦେଶ ଏଠାକୁ ଆସୁଥିବ।"},
    "removed_by_supervisor": {
        "en": "Your phone was unlinked by the supervisor. No more work orders will come here. Press /start if you need to join again.",
        "hi": "सुपरवाइज़र ने आपका फोन अनलिंक कर दिया है। अब यहाँ काम के आदेश नहीं आएँगे। फिर से जुड़ने के लिए /start दबाएँ।",
        "or": "ସୁପରଭାଇଜର ଆପଣଙ୍କ ଫୋନ୍ ଅନଲିଙ୍କ କରିଛନ୍ତି। ଏଠାକୁ ଆଉ କାମ ଆଦେଶ ଆସିବ ନାହିଁ। ପୁଣି ଯୋଡ଼ିବାକୁ /start ଦବାନ୍ତୁ।"},
    # ---- response / penalty flow (escalation.py)
    "accepted": {
        "en": "Thank you! You accepted {wo}. After the repair, send a photo of the work here.",
        "hi": "धन्यवाद! आपने {wo} स्वीकार किया। मरम्मत के बाद काम की फोटो यहाँ भेजें।",
        "or": "ଧନ୍ୟବାଦ! ଆପଣ {wo} ଗ୍ରହଣ କଲେ। ମରାମତି ପରେ କାମର ଫଟୋ ଏଠାରେ ପଠାନ୍ତୁ।"},
    "notice_normal": {
        "en": "📋 TICKET {wo}: you have not accepted this work order yet. Tap ✅ Accept to take the job, or ❌ Reject (and give the reason) if you cannot go. Please answer within {mins} minutes.",
        "hi": "📋 टिकट {wo}: आपने अभी तक यह वर्क ऑर्डर स्वीकार नहीं किया है। काम लेने के लिए ✅ Accept दबाएँ, या न जा सकें तो ❌ Reject दबाएँ और कारण बताएँ। कृपया {mins} मिनट में जवाब दें।",
        "or": "📋 ଟିକେଟ୍ {wo}: ଆପଣ ଏପର୍ଯ୍ୟନ୍ତ ଏହି ୱର୍କ ଅର୍ଡର ଗ୍ରହଣ କରିନାହାଁନ୍ତି। କାମ ନେବାକୁ ✅ Accept ଦବାନ୍ତୁ, କିମ୍ବା ଯାଇ ନପାରିଲେ ❌ Reject ଦବାଇ କାରଣ ଜଣାନ୍ତୁ। ଦୟାକରି {mins} ମିନିଟ ଭିତରେ ଉତ୍ତର ଦିଅନ୍ତୁ।"},
    "ask_reason": {
        "en": "Please type, in one message, why you cannot take {wo}. The supervisor will check it.",
        "hi": "कृपया एक संदेश में लिखें कि आप {wo} क्यों नहीं ले सकते। सुपरवाइज़र इसकी जाँच करेंगे।",
        "or": "ଦୟାକରି ଗୋଟିଏ ମେସେଜରେ ଲେଖନ୍ତୁ ଆପଣ {wo} କାହିଁକି ନେଇପାରିବେ ନାହିଁ। ସୁପରଭାଇଜର ଏହା ଯାଞ୍ଚ କରିବେ।"},
    "reason_sent": {
        "en": "Your reason for {wo} was sent to the supervisor for verification. Please wait for the decision.",
        "hi": "{wo} के लिए आपका कारण जाँच के लिए सुपरवाइज़र को भेजा गया। कृपया निर्णय का इंतज़ार करें।",
        "or": "{wo} ପାଇଁ ଆପଣଙ୍କ କାରଣ ଯାଞ୍ଚ ପାଇଁ ସୁପରଭାଇଜରଙ୍କୁ ପଠାଗଲା। ଦୟାକରି ନିଷ୍ପତ୍ତି ପାଇଁ ଅପେକ୍ଷା କରନ୍ତୁ।"},
    "reason_accepted": {
        "en": "The supervisor accepted your reason for {wo}. No penalty. The job will go to another lineman.",
        "hi": "सुपरवाइज़र ने {wo} के लिए आपका कारण स्वीकार किया। कोई जुर्माना नहीं। यह काम किसी दूसरे लाइनमैन को दिया जाएगा।",
        "or": "ସୁପରଭାଇଜର {wo} ପାଇଁ ଆପଣଙ୍କ କାରଣ ଗ୍ରହଣ କଲେ। କୌଣସି ଜରିମାନା ନାହିଁ। ଏହି କାମ ଅନ୍ୟ ଲାଇନମ୍ୟାନଙ୍କୁ ଦିଆଯିବ।"},
    "penalty_notice": {
        "en": "⚠ PENALTY TICKET {wo}: the supervisor did not accept your reason. Tap ✅ Accept to take the job now. If you tap ❌ Reject (or do not answer within {mins} minutes), the supervisor will deduct 5–10% from your pay.",
        "hi": "⚠ पेनल्टी टिकट {wo}: सुपरवाइज़र ने आपका कारण स्वीकार नहीं किया। अभी काम लेने के लिए ✅ Accept दबाएँ। अगर आप ❌ Reject दबाते हैं (या {mins} मिनट में जवाब नहीं देते), तो सुपरवाइज़र आपके वेतन से 5–10% काटेंगे।",
        "or": "⚠ ପେନାଲ୍ଟି ଟିକେଟ୍ {wo}: ସୁପରଭାଇଜର ଆପଣଙ୍କ କାରଣ ଗ୍ରହଣ କଲେ ନାହିଁ। ବର୍ତ୍ତମାନ କାମ ନେବାକୁ ✅ Accept ଦବାନ୍ତୁ। ଯଦି ଆପଣ ❌ Reject ଦବାନ୍ତି (କିମ୍ବା {mins} ମିନିଟ ଭିତରେ ଉତ୍ତର ନ ଦିଅନ୍ତି), ସୁପରଭାଇଜର ଆପଣଙ୍କ ଦରମାରୁ 5–10% କାଟିବେ।"},
    "penalty_refused": {
        "en": "You refused penalty ticket {wo}. The supervisor will now decide the deduction.",
        "hi": "आपने पेनल्टी टिकट {wo} अस्वीकार किया। अब सुपरवाइज़र कटौती तय करेंगे।",
        "or": "ଆପଣ ପେନାଲ୍ଟି ଟିକେଟ୍ {wo} ପ୍ରତ୍ୟାଖ୍ୟାନ କଲେ। ବର୍ତ୍ତମାନ ସୁପରଭାଇଜର କଟାଣ ସ୍ଥିର କରିବେ।"},
    "penalty_applied": {
        "en": "PENALTY: the supervisor has deducted {pct}% from your pay for refusing work order {wo}. The job has been given to another lineman.",
        "hi": "जुर्माना: वर्क ऑर्डर {wo} अस्वीकार करने पर सुपरवाइज़र ने आपके वेतन से {pct}% काटा है। यह काम दूसरे लाइनमैन को दे दिया गया है।",
        "or": "ଜରିମାନା: ୱର୍କ ଅର୍ଡର {wo} ପ୍ରତ୍ୟାଖ୍ୟାନ ପାଇଁ ସୁପରଭାଇଜର ଆପଣଙ୍କ ଦରମାରୁ {pct}% କାଟିଛନ୍ତି। ଏହି କାମ ଅନ୍ୟ ଲାଇନମ୍ୟାନଙ୍କୁ ଦିଆଯାଇଛି।"},
    "supervisor_assigned": {
        "en": "📌 The supervisor has personally assigned {wo} to you. This job is mandatory.",
        "hi": "📌 सुपरवाइज़र ने {wo} आपको खुद सौंपा है। यह काम अनिवार्य है।",
        "or": "📌 ସୁପରଭାଇଜର {wo} ନିଜେ ଆପଣଙ୍କୁ ଦେଇଛନ୍ତି। ଏହି କାମ ବାଧ୍ୟତାମୂଳକ।"},
    "accept_first": {
        "en": "Please tap ✅ Accept on {wo} first, then send the repair photo.",
        "hi": "कृपया पहले {wo} पर ✅ Accept दबाएँ, फिर मरम्मत की फोटो भेजें।",
        "or": "ଦୟାକରି ପ୍ରଥମେ {wo} ରେ ✅ Accept ଦବାନ୍ତୁ, ତାପରେ ମରାମତିର ଫଟୋ ପଠାନ୍ତୁ।"},
    "tickets_header": {
        "en": "Your open work orders: {n}",
        "hi": "आपके खुले वर्क ऑर्डर: {n}",
        "or": "ଆପଣଙ୍କ ଖୋଲା ୱର୍କ ଅର୍ଡର: {n}"},
    "ticket_send_photo": {
        "en": "{wo}: accepted. Send the repair photo here when the work is done.",
        "hi": "{wo}: स्वीकार किया गया। काम पूरा होने पर मरम्मत की फोटो यहाँ भेजें।",
        "or": "{wo}: ଗ୍ରହଣ ହୋଇଛି। କାମ ସରିଲେ ମରାମତିର ଫଟୋ ଏଠାରେ ପଠାନ୍ତୁ।"},
    "ticket_waiting": {
        "en": "{wo}: waiting for the supervisor. Nothing to do now.",
        "hi": "{wo}: सुपरवाइज़र के निर्णय का इंतज़ार है। अभी कुछ नहीं करना है।",
        "or": "{wo}: ସୁପରଭାଇଜରଙ୍କ ନିଷ୍ପତ୍ତି ପାଇଁ ଅପେକ୍ଷା। ବର୍ତ୍ତମାନ କିଛି କରିବାକୁ ନାହିଁ।"},
    "not_active": {
        "en": "This request is no longer active.",
        "hi": "यह अनुरोध अब सक्रिय नहीं है।",
        "or": "ଏହି ଅନୁରୋଧ ଆଉ ସକ୍ରିୟ ନାହିଁ।"},
    # ---- "Need more linemen" (backup.py)
    "backup_choose_ticket": {
        "en": "Which work order needs more linemen?",
        "hi": "किस वर्क ऑर्डर के लिए और लाइनमैन चाहिए?",
        "or": "କେଉଁ ୱର୍କ ଅର୍ଡର ପାଇଁ ଆଉ ଲାଇନମ୍ୟାନ ଦରକାର?"},
    "backup_ask_count": {
        "en": "{wo}: how many more linemen do you need?",
        "hi": "{wo}: आपको और कितने लाइनमैन चाहिए?",
        "or": "{wo}: ଆପଣଙ୍କୁ ଆଉ କେତେ ଜଣ ଲାଇନମ୍ୟାନ ଦରକାର?"},
    "backup_ask_reason": {
        "en": "You asked for {n} more. In one short message, why is the extra help needed? You can type it or send a voice note, or tap Skip.",
        "hi": "आपने {n} और माँगे हैं। एक छोटे संदेश में बताइए कि अतिरिक्त मदद क्यों चाहिए। लिखकर या वॉइस नोट भेजकर बताइए, या Skip दबाइए।",
        "or": "ଆପଣ ଆଉ {n} ଜଣ ମାଗିଛନ୍ତି। ଗୋଟିଏ ଛୋଟ ମେସେଜରେ ଜଣାନ୍ତୁ ଅତିରିକ୍ତ ସାହାଯ୍ୟ କାହିଁକି ଦରକାର। ଲେଖି କିମ୍ବା ଭଏସ୍ ନୋଟ୍ ପଠାଇ ଜଣାନ୍ତୁ, କିମ୍ବା Skip ଦବାନ୍ତୁ।"},
    "backup_ask_photo": {
        "en": "You can send one photo of the site now, or tap Send without photo.",
        "hi": "आप अभी साइट की एक फोटो भेज सकते हैं, या Send without photo दबाइए।",
        "or": "ଆପଣ ବର୍ତ୍ତମାନ ସାଇଟର ଗୋଟିଏ ଫଟୋ ପଠାଇପାରିବେ, କିମ୍ବା Send without photo ଦବାନ୍ତୁ।"},
    "backup_sent": {
        "en": "Request sent. A supervisor will review it. ({wo}: {n} more)",
        "hi": "अनुरोध भेज दिया गया। सुपरवाइज़र इसकी जाँच करेंगे। ({wo}: {n} और लाइनमैन)",
        "or": "ଅନୁରୋଧ ପଠାଗଲା। ସୁପରଭାଇଜର ଏହାକୁ ଯାଞ୍ଚ କରିବେ। ({wo}: ଆଉ {n} ଜଣ ଲାଇନମ୍ୟାନ)"},
    "backup_already": {
        "en": "Your request for {n} more linemen on {wo} is still pending with the supervisor. You can cancel it below.",
        "hi": "{wo} पर {n} और लाइनमैन का आपका अनुरोध अभी सुपरवाइज़र के पास लंबित है। आप इसे नीचे रद्द कर सकते हैं।",
        "or": "{wo} ରେ ଆଉ {n} ଜଣ ଲାଇନମ୍ୟାନ ପାଇଁ ଆପଣଙ୍କ ଅନୁରୋଧ ଏବେ ବି ସୁପରଭାଇଜରଙ୍କ ପାଖରେ ବାକି ଅଛି। ଆପଣ ଏହାକୁ ତଳେ ବାତିଲ କରିପାରିବେ।"},
    "backup_cancelled": {
        "en": "Your request for more linemen on {wo} was cancelled.",
        "hi": "{wo} पर और लाइनमैन का आपका अनुरोध रद्द कर दिया गया।",
        "or": "{wo} ରେ ଆଉ ଲାଇନମ୍ୟାନ ପାଇଁ ଆପଣଙ୍କ ଅନୁରୋଧ ବାତିଲ କରାଗଲା।"},
    "backup_closed": {
        "en": "{wo} is already closed or escalated, so more linemen cannot be sent for it.",
        "hi": "{wo} पहले ही बंद या आगे भेजा जा चुका है, इसलिए इसके लिए और लाइनमैन नहीं भेजे जा सकते।",
        "or": "{wo} ପୂର୍ବରୁ ବନ୍ଦ କିମ୍ବା ଆଗକୁ ପଠାଯାଇସାରିଛି, ତେଣୁ ଏଥିପାଇଁ ଆଉ ଲାଇନମ୍ୟାନ ପଠାଯାଇପାରିବ ନାହିଁ।"},
    "backup_accept_first": {
        "en": "Please tap ✅ Accept on {wo} first. Then you can ask for more linemen.",
        "hi": "कृपया पहले {wo} पर ✅ Accept दबाएँ। उसके बाद आप और लाइनमैन माँग सकते हैं।",
        "or": "ଦୟାକରି ପ୍ରଥମେ {wo} ରେ ✅ Accept ଦବାନ୍ତୁ। ତାପରେ ଆପଣ ଆଉ ଲାଇନମ୍ୟାନ ମାଗିପାରିବେ।"},
    "backup_no_ticket": {
        "en": "You have no active work order. More linemen can only be requested for a job you have accepted.",
        "hi": "आपके पास कोई चालू वर्क ऑर्डर नहीं है। और लाइनमैन केवल उसी काम के लिए माँगे जा सकते हैं जिसे आपने स्वीकार किया है।",
        "or": "ଆପଣଙ୍କ ପାଖରେ କୌଣସି ଚାଲୁ ୱର୍କ ଅର୍ଡର ନାହିଁ। ଆପଣ ଗ୍ରହଣ କରିଥିବା କାମ ପାଇଁ ହିଁ ଆଉ ଲାଇନମ୍ୟାନ ମାଗିପାରିବେ।"},
    "backup_rejected": {
        "en": "The supervisor did not approve more linemen for {wo}. Please continue the job with your current crew, and send the repair photo when done.",
        "hi": "सुपरवाइज़र ने {wo} के लिए और लाइनमैन मंज़ूर नहीं किए। कृपया मौजूदा टीम के साथ काम जारी रखें और काम पूरा होने पर मरम्मत की फोटो भेजें।",
        "or": "ସୁପରଭାଇଜର {wo} ପାଇଁ ଆଉ ଲାଇନମ୍ୟାନ ମଞ୍ଜୁର କଲେ ନାହିଁ। ଦୟାକରି ବର୍ତ୍ତମାନର ଦଳ ସହ କାମ ଜାରି ରଖନ୍ତୁ ଏବଂ କାମ ସରିଲେ ମରାମତିର ଫଟୋ ପଠାନ୍ତୁ।"},
    "backup_on_way": {
        "en": "👷 {n} more linemen are on the way for {wo}: {names}.",
        "hi": "👷 {wo} के लिए {n} और लाइनमैन आ रहे हैं: {names}।",
        "or": "👷 {wo} ପାଇଁ ଆଉ {n} ଜଣ ଲାଇନମ୍ୟାନ ଆସୁଛନ୍ତି: {names}।"},
    "backup_short": {
        "en": "The supervisor approved {total}; {missing} more will be sent as soon as someone is free.",
        "hi": "सुपरवाइज़र ने {total} मंज़ूर किए हैं; बाकी {missing} किसी के खाली होते ही भेजे जाएँगे।",
        "or": "ସୁପରଭାଇଜର {total} ଜଣ ମଞ୍ଜୁର କରିଛନ୍ତି; ବାକି {missing} ଜଣ କେହି ଖାଲି ହେଲେ ପଠାଯିବେ।"},
    "backup_none_free": {
        "en": "The supervisor approved {total} more linemen for {wo}, but nobody is free right now. Help will be sent as soon as someone is free.",
        "hi": "सुपरवाइज़र ने {wo} के लिए {total} और लाइनमैन मंज़ूर किए, पर अभी कोई खाली नहीं है। कोई खाली होते ही मदद भेजी जाएगी।",
        "or": "ସୁପରଭାଇଜର {wo} ପାଇଁ ଆଉ {total} ଜଣ ଲାଇନମ୍ୟାନ ମଞ୍ଜୁର କଲେ, କିନ୍ତୁ ଏବେ କେହି ଖାଲି ନାହାଁନ୍ତି। କେହି ଖାଲି ହେଲେ ସାହାଯ୍ୟ ପଠାଯିବ।"},
    "backup_note": {
        "en": "Supervisor's note: {note}",
        "hi": "सुपरवाइज़र की टिप्पणी: {note}",
        "or": "ସୁପରଭାଇଜରଙ୍କ ମନ୍ତବ୍ୟ: {note}"},
    # ---- New lineman registration (registration.py)
    "reg_hint": {
        "en": "New lineman? Tap 📝 Register below. A supervisor will approve you.",
        "hi": "नए लाइनमैन हैं? नीचे 📝 Register दबाइए। सुपरवाइज़र आपको मंज़ूरी देंगे।",
        "or": "ନୂଆ ଲାଇନମ୍ୟାନ? ତଳେ 📝 Register ଦବାନ୍ତୁ। ସୁପରଭାଇଜର ଆପଣଙ୍କୁ ମଞ୍ଜୁରି ଦେବେ।"},
    "reg_ask_name": {
        "en": "Registration as a new lineman. Please type your full name.",
        "hi": "नए लाइनमैन का पंजीकरण। कृपया अपना पूरा नाम लिखें।",
        "or": "ନୂଆ ଲାଇନମ୍ୟାନ ପଞ୍ଜୀକରଣ। ଦୟାକରି ଆପଣଙ୍କ ପୂରା ନାମ ଲେଖନ୍ତୁ।"},
    "reg_bad_name": {
        "en": "Please type your name using letters only (2 to 60 characters).",
        "hi": "कृपया केवल अक्षरों में अपना नाम लिखें (2 से 60 अक्षर)।",
        "or": "ଦୟାକରି କେବଳ ଅକ୍ଷରରେ ଆପଣଙ୍କ ନାମ ଲେଖନ୍ତୁ (2 ରୁ 60 ଅକ୍ଷର)।"},
    "reg_ask_phone": {
        "en": "Thank you, {name}. Tap 📱 Share my phone number, or type your 10-digit mobile number.",
        "hi": "धन्यवाद, {name}। 📱 Share my phone number दबाइए, या अपना 10 अंकों का मोबाइल नंबर लिखिए।",
        "or": "ଧନ୍ୟବାଦ, {name}। 📱 Share my phone number ଦବାନ୍ତୁ, କିମ୍ବା ଆପଣଙ୍କ 10 ଅଙ୍କର ମୋବାଇଲ ନମ୍ବର ଲେଖନ୍ତୁ।"},
    "reg_bad_phone": {
        "en": "That does not look like a phone number. Please send 10 to 13 digits, or tap 📱 Share my phone number.",
        "hi": "यह फोन नंबर नहीं लगता। कृपया 10 से 13 अंक भेजें, या 📱 Share my phone number दबाएँ।",
        "or": "ଏହା ଫୋନ୍ ନମ୍ବର ପରି ଲାଗୁନାହିଁ। ଦୟାକରି 10 ରୁ 13 ଅଙ୍କ ପଠାନ୍ତୁ, କିମ୍ବା 📱 Share my phone number ଦବାନ୍ତୁ।"},
    "reg_ask_place": {
        "en": "Where are you based? Tap 📍 Share my location, or type your village or area name.",
        "hi": "आप कहाँ रहते/तैनात हैं? 📍 Share my location दबाइए, या अपने गाँव या इलाके का नाम लिखिए।",
        "or": "ଆପଣ କେଉଁଠି ରହନ୍ତି/କାମ କରନ୍ତି? 📍 Share my location ଦବାନ୍ତୁ, କିମ୍ବା ଆପଣଙ୍କ ଗାଁ ବା ଅଞ୍ଚଳର ନାମ ଲେଖନ୍ତୁ।"},
    "reg_confirm": {
        "en": "Please check your details:\nName: {name}\nPhone: {phone}\nBase: {place}\nLanguage: {lang}\n\nTap ✅ Submit to send them to the supervisor.",
        "hi": "कृपया अपनी जानकारी जाँचें:\nनाम: {name}\nफोन: {phone}\nस्थान: {place}\nभाषा: {lang}\n\nसुपरवाइज़र को भेजने के लिए ✅ Submit दबाएँ।",
        "or": "ଦୟାକରି ଆପଣଙ୍କ ବିବରଣୀ ଯାଞ୍ଚ କରନ୍ତୁ:\nନାମ: {name}\nଫୋନ୍: {phone}\nସ୍ଥାନ: {place}\nଭାଷା: {lang}\n\nସୁପରଭାଇଜରଙ୍କୁ ପଠାଇବାକୁ ✅ Submit ଦବାନ୍ତୁ।"},
    "reg_sent": {
        "en": "Registration sent. A supervisor will check and approve it. You will not get work orders until you are approved.",
        "hi": "पंजीकरण भेज दिया गया। सुपरवाइज़र इसकी जाँच करके मंज़ूरी देंगे। मंज़ूरी मिलने तक आपको काम के आदेश नहीं मिलेंगे।",
        "or": "ପଞ୍ଜୀକରଣ ପଠାଗଲା। ସୁପରଭାଇଜର ଯାଞ୍ଚ କରି ମଞ୍ଜୁରି ଦେବେ। ମଞ୍ଜୁରି ନ ମିଳିବା ପର୍ଯ୍ୟନ୍ତ ଆପଣଙ୍କୁ କାମ ଆଦେଶ ମିଳିବ ନାହିଁ।"},
    "reg_pending": {
        "en": "Your registration is waiting for the supervisor's approval. Work orders will start after you are approved.",
        "hi": "आपका पंजीकरण सुपरवाइज़र की मंज़ूरी का इंतज़ार कर रहा है। मंज़ूरी के बाद काम के आदेश आने लगेंगे।",
        "or": "ଆପଣଙ୍କ ପଞ୍ଜୀକରଣ ସୁପରଭାଇଜରଙ୍କ ମଞ୍ଜୁରି ପାଇଁ ଅପେକ୍ଷା କରୁଛି। ମଞ୍ଜୁରି ପରେ କାମ ଆଦେଶ ଆସିବା ଆରମ୍ଭ ହେବ।"},
    "reg_already": {
        "en": "This phone is already registered as {name}. Send /tickets to see your work orders.",
        "hi": "यह फोन पहले से {name} के नाम से पंजीकृत है। अपने काम के आदेश देखने के लिए /tickets भेजें।",
        "or": "ଏହି ଫୋନ୍ ପୂର୍ବରୁ {name} ନାମରେ ପଞ୍ଜୀକୃତ। ଆପଣଙ୍କ କାମ ଆଦେଶ ଦେଖିବାକୁ /tickets ପଠାନ୍ତୁ।"},
    "reg_cancelled": {
        "en": "Registration cancelled. Send /register to start again.",
        "hi": "पंजीकरण रद्द किया गया। फिर से शुरू करने के लिए /register भेजें।",
        "or": "ପଞ୍ଜୀକରଣ ବାତିଲ ହେଲା। ପୁଣି ଆରମ୍ଭ କରିବାକୁ /register ପଠାନ୍ତୁ।"},
    "reg_approved": {
        "en": "✅ Welcome to the team, {name}! The supervisor approved your registration (lineman ID {id}). Work orders will now come here. Send /tickets any time to see them.",
        "hi": "✅ टीम में स्वागत है, {name}! सुपरवाइज़र ने आपका पंजीकरण मंज़ूर किया (लाइनमैन ID {id})। अब काम के आदेश यहीं आएँगे। उन्हें देखने के लिए कभी भी /tickets भेजें।",
        "or": "✅ ଦଳକୁ ସ୍ୱାଗତ, {name}! ସୁପରଭାଇଜର ଆପଣଙ୍କ ପଞ୍ଜୀକରଣ ମଞ୍ଜୁର କଲେ (ଲାଇନମ୍ୟାନ ID {id})। ବର୍ତ୍ତମାନ କାମ ଆଦେଶ ଏଠାକୁ ଆସିବ। ଦେଖିବାକୁ ଯେକୌଣସି ସମୟରେ /tickets ପଠାନ୍ତୁ।"},
    "reg_rejected": {
        "en": "The supervisor did not approve your registration. You will not get work orders. You can contact the office or send /register again.",
        "hi": "सुपरवाइज़र ने आपका पंजीकरण मंज़ूर नहीं किया। आपको काम के आदेश नहीं मिलेंगे। आप दफ़्तर से संपर्क कर सकते हैं या फिर से /register भेज सकते हैं।",
        "or": "ସୁପରଭାଇଜର ଆପଣଙ୍କ ପଞ୍ଜୀକରଣ ମଞ୍ଜୁର କଲେ ନାହିଁ। ଆପଣଙ୍କୁ କାମ ଆଦେଶ ମିଳିବ ନାହିଁ। ଆପଣ ଅଫିସ୍ ସହ ଯୋଗାଯୋଗ କରିପାରିବେ କିମ୍ବା ପୁଣି /register ପଠାଇପାରିବେ।"},
    "unknown_user": {
        "en": "Hello! I could not match you to a lineman. Send /start followed by your lineman ID, e.g. /start 1\n{roster}",
        "hi": "नमस्ते! आप किसी लाइनमैन से मेल नहीं खाए। अपना लाइनमैन ID लिखकर /start भेजें, जैसे /start 1\n{roster}",
        "or": "ନମସ୍କାର! ଆପଣଙ୍କୁ କୌଣସି ଲାଇନମ୍ୟାନ ସହ ମେଳ କରିପାରିଲୁ ନାହିଁ। /start ପରେ ଆପଣଙ୍କ ID ଲେଖି ପଠାନ୍ତୁ, ଯେପରି /start 1\n{roster}"},
}


def reply(key: str, language: str | None, **kw) -> str:
    """Bot reply in the language the lineman chose (Odia, Hindi or English)."""
    code = LANG_CODE.get(language or "", "en")
    return REPLIES[key][code].format(**kw)


def build_work_message(tx: dict, wo_number: str, fault: str, priority: str, tools: list[str]) -> dict:
    """Return {"en", "hi", "or"} instruction texts."""
    num = tx["id"].split("-")[-1].lstrip("0") or tx["id"]
    vil = tx["village"]
    ftext = FAULT_TEXT.get(fault, FAULT_TEXT["Under observation"])
    when = WHEN.get(priority, WHEN["P2"])
    t_hi = ", ".join(TOOL_TEXT.get(t, {}).get("hi", t) for t in tools)
    t_or = ", ".join(TOOL_TEXT.get(t, {}).get("or", t) for t in tools)
    en_items = [t if t[:2].isupper() else t[0].lower() + t[1:] for t in tools]
    t_en = en_items[0] if len(en_items) == 1 else ", ".join(en_items[:-1]) + " and " + en_items[-1]
    loc_hi = VILLAGE_LOCAL.get(vil, {}).get("hi", vil)
    loc_or = VILLAGE_LOCAL.get(vil, {}).get("or", vil)
    return {
        "en": (f"{when['en']} go to transformer {num} at {vil}. {ftext['en']} "
               f"Bring {t_en}. Work order {wo_number}. After the repair, send a photo here."),
        "hi": (f"{when['hi']} {loc_hi} में ट्रांसफॉर्मर {num} पर जाइए। {ftext['hi']} "
               f"साथ में {t_hi} ले जाइए। वर्क ऑर्डर {wo_number}। मरम्मत के बाद यहाँ फोटो भेजिए।"),
        "or": (f"{when['or']} {loc_or}ରେ ଟ୍ରାନ୍ସଫର୍ମର {num} କୁ ଯାଆନ୍ତୁ। {ftext['or']} "
               f"{t_or} ସାଙ୍ଗରେ ନିଅନ୍ତୁ। ୱର୍କ ଅର୍ଡର {wo_number}। ମରାମତି ପରେ ଏଠାରେ ଫଟୋ ପଠାନ୍ତୁ।"),
    }


def build_backup_message(tx: dict, wo_number: str, fault: str, tools: list[str], lead_name: str,
                         lead_phone: str | None) -> dict:
    """Return {"en", "hi", "or"} texts for a lineman sent as backup on someone else's work order."""
    num = tx["id"].split("-")[-1].lstrip("0") or tx["id"]
    vil = tx["village"]
    ftext = FAULT_TEXT.get(fault, FAULT_TEXT["Under observation"])
    t_hi = ", ".join(TOOL_TEXT.get(t, {}).get("hi", t) for t in tools) or "-"
    t_or = ", ".join(TOOL_TEXT.get(t, {}).get("or", t) for t in tools) or "-"
    t_en = ", ".join(tools) or "-"
    loc_hi = VILLAGE_LOCAL.get(vil, {}).get("hi", vil)
    loc_or = VILLAGE_LOCAL.get(vil, {}).get("or", vil)
    maps = f"https://maps.google.com/?q={tx['lat']:.5f},{tx['lng']:.5f}"
    lead = lead_name + (f" ({lead_phone})" if lead_phone else "")
    return {
        "en": (f"👷 BACKUP for {wo_number}: you are joining {lead} as backup. Go to transformer {num} at {vil} "
               f"({maps}). {ftext['en']} Bring: {t_en}. The lead lineman is {lead_name}; report to him at the site."),
        "hi": (f"👷 {wo_number} के लिए बैकअप: आप {lead} के साथ बैकअप के रूप में जा रहे हैं। {loc_hi} में ट्रांसफॉर्मर "
               f"{num} पर जाइए ({maps})। {ftext['hi']} साथ में लाइए: {t_hi}। मुख्य लाइनमैन {lead_name} हैं; "
               f"साइट पर उन्हें रिपोर्ट करें।"),
        "or": (f"👷 {wo_number} ପାଇଁ ବ୍ୟାକଅପ୍: ଆପଣ {lead}ଙ୍କ ସହ ବ୍ୟାକଅପ୍ ଭାବେ ଯାଉଛନ୍ତି। {loc_or}ରେ ଟ୍ରାନ୍ସଫର୍ମର "
               f"{num} କୁ ଯାଆନ୍ତୁ ({maps})। {ftext['or']} ସାଙ୍ଗରେ ଆଣନ୍ତୁ: {t_or}। ମୁଖ୍ୟ ଲାଇନମ୍ୟାନ {lead_name}; "
               f"ସାଇଟରେ ତାଙ୍କୁ ରିପୋର୍ଟ କରନ୍ତୁ।"),
    }
