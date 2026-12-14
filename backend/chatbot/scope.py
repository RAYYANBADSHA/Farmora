"""
Keeps Farmora Bot on topic.

A system prompt alone is only a request: models like Gemini Flash-Lite
often answer off-topic questions anyway. So the check happens here, in
our own code, BEFORE Gemini is called. An off-topic message gets a fixed
refusal and never reaches the model (which also saves API quota).

The check is deliberately a keyword allow-list: simple to explain and
to extend. To let the bot cover a new topic, add words to STRONG_WORDS.
"""

import re

# English, Roman Urdu and Urdu-script words that mark a message as being
# about the platform, animals, animal health, or livestock trading.
# STRONG words only make sense about this platform or about animals, so one
# is enough. WEAK words are everyday words ("list", "price", "password")
# that appear in off-topic questions too ("sort a list", "bitcoin price"),
# so they only count with a second weak word or an explicit mention of
# the platform.
STRONG_WORDS = {
    "farmora", "bid", "bids", "bidding", "auction", "autobid", "jazzcash", "cnic", "pvmc",
    "vet", "vets", "veterinarian", "veterinary", "prescription", "disease", "symptom", "symptoms",
    "vaccine", "vaccination", "vaccinate", "lsd", "fmd", "lumpy", "fever", "mastitis", "bloat",
    "deworm", "parasite", "calving", "pregnant", "lame", "limp",
    "animal", "animals", "livestock", "cattle", "cow", "cows", "bull", "bulls", "calf", "calves",
    "heifer", "ox", "oxen", "buffalo", "buffaloes", "goat", "goats", "sheep", "lamb", "camel",
    "camels", "breed", "breeds", "breeding", "dairy", "herd", "farmer", "mandi", "bakra", "bakri",
    "dumba", "chhagal", "gai", "gaye", "bhains", "oont", "janwar", "qurbani", "udhiyah",
    "fodder", "silage", "wanda",
    "گائے", "گاۓ", "بکرا", "بکری", "بھینس", "اونٹ", "دنبہ", "جانور", "مویشی", "قربانی",
    "نیلامی", "بولی", "ویٹ", "بیماری", "چارہ", "منڈی", "فارمورا",
}

WEAK_WORDS = {
    "listing", "listings", "list", "post", "sell", "selling", "sold", "buy", "buying", "buyer",
    "seller", "price", "prices", "pricing", "offer", "payment", "pay", "refund", "featured",
    "promote", "account", "login", "register", "signup", "password", "reset", "change", "forgot",
    "otp", "verify", "verification", "verified", "profile", "message", "chat", "review", "rating",
    "report", "block", "notification", "renew", "expire", "expired", "badge", "dashboard",
    "consultation", "appointment", "book", "booking", "doctor", "sick", "treatment", "medicine",
    "feed", "feeding", "diet", "milk", "meat", "weight", "age", "farm", "eid", "sacrifice",
    "health", "reserve", "negotiate", "support", "contact",
}

PLATFORM_MARKERS = {"farmora", "platform", "website", "app", "site"}

GREETINGS = {
    "hi", "hello", "hey", "salam", "salaam", "assalamualaikum", "aoa", "thanks", "thank", "thankyou",
    "shukriya", "ok", "okay", "yes", "no", "bye", "السلام", "شکریہ",
}

# A reply this short ("how much?", "and for goats?") only makes sense as
# a follow-up, so it is judged by the conversation, not on its own.
FOLLOW_UP_MAX_WORDS = 8

REFUSAL = (
    "I can only help with Farmora and livestock: listing, bidding, buying and selling animals, "
    "vet consultations, animal health and feeding, and Qurbani guidance. "
    "Please ask me something about those.\n\n"
    "میں صرف فارمورا اور مویشیوں سے متعلق سوالات میں مدد کر سکتا ہوں۔"
)


def _words(text):
    return re.findall(r"[\w\u0600-\u06FF']+", (text or "").lower())


def is_on_topic(text):
    words = _words(text)
    if any(w in STRONG_WORDS for w in words):
        return True
    weak = sum(1 for w in set(words) if w in WEAK_WORDS)
    if weak >= 2:
        return True
    return weak == 1 and any(w in PLATFORM_MARKERS for w in words)


def message_is_in_scope(message, previous_user_messages=()):
    """True if the bot should answer `message`.

    `previous_user_messages` are the user's earlier messages, newest last
    (not including `message`).
    """
    words = _words(message)
    if not words:
        return False
    if is_on_topic(message):
        return True
    if len(words) <= 3 and all(w in GREETINGS for w in words):
        return True
    # Short follow-up inside a conversation that has been on topic.
    if len(words) <= FOLLOW_UP_MAX_WORDS and any(is_on_topic(m) for m in list(previous_user_messages)[-2:]):
        return True
    return False
