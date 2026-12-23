"""Normalize common Hindi speech transcripts without inferring checkout consent."""
import re


WORDS = {
    "प्याज":"onion", "प्याज़":"onion", "मिर्च":"mirch", "मिर्ची":"mirch",
    "मेरा":"mera", "कहाँ":"kahan", "कहां":"kahan", "कहा":"kaha",
    "मुझे":"mujhe", "कुछ":"kuch", "दिखाओ":"dikhao", "चाहिए":"chahiye",
    "के":"ke", "अंदर":"andar", "से":"se", "कम":"kam", "तक":"tak",
    "रुपये":"rupees", "रुपए":"rupees", "रुपएं":"rupees", "सौ":"sau",
    "एक":"ek", "दो":"do", "तीन":"teen", "पांच":"paanch", "पाँच":"paanch",
    "वेज":"veg", "वेजिटेरियन":"veg", "शाकाहारी":"veg", "जैन":"jain",
    "नॉन":"non", "तीखा":"teekha", "स्पाइसी":"spicy", "मीठा":"meetha",
    "मिठाई":"mithai", "डेजर्ट":"dessert", "पनीर":"paneer", "बिरयानी":"biryani",
    "डोसा":"dosa", "मसाला":"masala", "चिकन":"chicken", "इडली":"idli",
    "मूंगफली":"peanut", "मूँगफली":"peanut", "पीनट":"peanut", "दूध":"dairy",
    "अंडा":"egg", "अंडे":"egg", "बिना":"bina", "एलर्जी":"allergy",
    "कोई":"koi", "नहीं":"nahi", "नही":"nahi", "है":"hai", "और":"and",
    "पहला":"pehla", "दूसरा":"dusra", "वाला":"wala", "ऐड":"add",
    "कर":"kar", "करो":"karo", "कार्ट":"cart", "ऑर्डर":"order", "ट्रैक":"track",
    "चेकआउट":"checkout", "मिनट":"min", "मत":"mat", "हाँ":"haan", "हां":"haan",
}
COMMANDS = {
    "haan":"yes", "han":"yes", "haan ji":"yes", "nahi":"no", "nahin":"no",
    "cart dikhao":"view cart", "order kahan hai":"track order",
    "order track karo":"track order", "checkout karo":"checkout",
    "order cancel karo":"cancel order", "do kar do":"make it two",
    "2 kar do":"make it two", "teen kar do":"make it three",
    "add kar do":"add it", "add karo":"add it",
}


def spoken_budget(text):
    """Accept a single amount with conversational filler only during a budget prompt."""
    match = re.fullmatch(
        r"(?:(?:try|for|some|around|please|budget|mujhe|ट्राई|ट्राइ|ट्री|फॉर|सम|सोम|बजट|लगभग) )*"
        r"₹?\s*(\d{1,8}(?:\.\d{1,2})?)(?: (?:rupees?|rupaye|rs|please|kar do|dikhao|hai))*", text)
    if match and float(match[1]) <= 10_000_000:
        return float(match[1])
    return None


def normalize(text):
    text = text.translate(str.maketrans("०१२३४५६७८९", "0123456789")).strip("।")
    text = " ".join(WORDS.get(w, w) for w in re.sub(r"(?<=[\u0900-\u097f])[,।]", " ", text).split())
    if text in COMMANDS:
        return COMMANDS[text]
    if re.fullmatch(r"(?:mera )?order kaha[n]? hai", text):
        return "track order"
    if m := re.fullmatch(r"(pehla|pahla|dusra|doosra)(?: wala)?(?: add (?:kar do|karo))?", text):
        return "first" if m[1].startswith("p") else "second"
    text = re.sub(r"\b(ek|do|teen|paanch) sau\b",
                  lambda m: {"ek":"100","do":"200","teen":"300","paanch":"500"}[m[1]], text)
    text = re.sub(r"\bsau\b", "100", text)
    text = re.sub(r"₹?\s*(\d+)\s*(?:rupees?|rupaye|rs)?\s*(ke andar|se kam|tak)\b",
                  lambda m: (" up to " if m[2]=="tak" else " under ")+m[1], text)
    text = re.sub(r"\b(?:meetha|mitha|meethi)\b", "dessert", text)
    text = re.sub(r"\b(?:t[iI]kha|teekhi)\b", "teekha", text)
    text = re.sub(r"\b(?:mungfali|moongfali)\b", "peanut", text)
    text = re.sub(r"\ballerg(?:y|ic|ies)\s+(?:with|to|from)\s+", "allergic to ", text)
    text = re.sub(r"\b\w+ se allergy nahin?\b", "allergy unclear", text)
    text = re.sub(r"\b(?:koi )?allergy nahin?(?: hai)?\b", "no allergy", text)
    text = re.sub(r"\b(\w+) (?:se allergy(?: hai)?|nahin? chahiye|ke bina)\b", r"without \1", text)
    text = re.sub(r"\bbina (\w+)(?: ke)?\b", r"without \1", text)
    return re.sub(r"^mujhe no allergy$", "no allergy", text.strip())
