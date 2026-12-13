import math
import re
from collections import Counter
from difflib import SequenceMatcher


STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "has",
    "have",
    "i",
    "in",
    "inside",
    "into",
    "is",
    "it",
    "its",
    "item",
    "lost",
    "found",
    "my",
    "near",
    "next",
    "of",
    "on",
    "or",
    "some",
    "someone",
    "that",
    "the",
    "there",
    "this",
    "to",
    "was",
    "were",
    "with",
}

LOCATION_STOPWORDS = {
    "at",
    "in",
    "near",
    "next",
    "to",
    "opposite",
    "behind",
    "front",
    "of",
    "the",
    "campus",
    "college",
    "area",
    "side",
}

ITEM_SYNONYMS = {
    "airpod": "earphone",
    "airpods": "earphone",
    "earbud": "earphone",
    "earbuds": "earphone",
    "earphone": "earphone",
    "earphones": "earphone",
    "headphone": "earphone",
    "headphones": "earphone",
    "headset": "earphone",
    "iphone": "phone",
    "smartphone": "phone",
    "cellphone": "phone",
    "mobile": "phone",
    "android": "phone",
    "phone": "phone",
    "macbook": "laptop",
    "notebook": "laptop",
    "ultrabook": "laptop",
    "chromebook": "laptop",
    "laptop": "laptop",
    "backpack": "bag",
    "rucksack": "bag",
    "knapsack": "bag",
    "satchel": "bag",
    "handbag": "bag",
    "bag": "bag",
    "purse": "wallet",
    "billfold": "wallet",
    "cardholder": "wallet",
    "wallet": "wallet",
    "spectacle": "glasses",
    "spectacles": "glasses",
    "spec": "glasses",
    "specs": "glasses",
    "eyeglass": "glasses",
    "eyeglasses": "glasses",
    "sunglass": "glasses",
    "sunglasses": "glasses",
    "glasses": "glasses",
    "identity": "idcard",
    "id": "idcard",
    "badge": "idcard",
    "calc": "calculator",
    "calculator": "calculator",
    "pendrive": "usb",
    "flashdrive": "usb",
    "thumbdrive": "usb",
    "usb": "usb",
    "textbook": "book",
    "book": "book",
    "books": "book",
    "keychain": "key",
    "keyfob": "key",
    "key": "key",
    "keys": "key",
    "adapter": "charger",
    "charger": "charger",
    "powerbank": "charger",
    "flask": "bottle",
    "thermos": "bottle",
    "bottle": "bottle",
    "grey": "gray",
}

LOCATION_SYNONYMS = {
    "lib": "library",
    "library": "library",
    "audi": "auditorium",
    "auditorium": "auditorium",
    "cafeteria": "canteen",
    "mess": "canteen",
    "foodcourt": "canteen",
    "canteen": "canteen",
    "dept": "department",
    "department": "department",
    "bldg": "building",
    "building": "building",
    "blk": "block",
    "block": "block",
    "flr": "floor",
    "floor": "floor",
    "rm": "room",
    "room": "room",
    "cs": "cse",
    "cse": "cse",
    "ece": "ece",
    "eee": "eee",
    "mech": "mechanical",
    "mechanical": "mechanical",
    "lab": "laboratory",
    "laboratory": "laboratory",
    "parking": "parking",
    "lot": "parking",
    "stadium": "ground",
    "field": "ground",
    "ground": "ground",
}

RELATED_CATEGORIES = {
    frozenset(("Mobile", "Laptop")): 35,
    frozenset(("Wallet", "ID Card")): 40,
    frozenset(("Wallet", "Bag")): 25,
    frozenset(("Books", "Bag")): 20,
}

CATEGORY_KEYWORDS = {
    "Mobile": {"phone", "mobile", "iphone", "samsung", "oneplus", "xiaomi", "earphone"},
    "Laptop": {"laptop", "macbook", "dell", "hp", "lenovo", "asus", "acer", "charger"},
    "Wallet": {"wallet", "purse", "cash", "leather", "card"},
    "ID Card": {"id", "idcard", "card", "usn", "lanyard", "badge"},
    "Books": {"book", "textbook", "notebook", "notes", "journal", "diary"},
    "Keys": {"key", "keychain", "bike", "scooter", "hostel", "room"},
    "Bag": {"bag", "backpack", "pouch", "luggage", "zipper"},
}


def _simple_stem(token):
    """Apply lightweight suffix normalization for English item nouns."""
    if len(token) > 4 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 4 and token.endswith("es") and not token.endswith(("ses", "xes")):
        return token[:-2]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _tokenize(text, stopwords, synonyms):
    """Extract normalized tokens and semantic concept tokens from text."""
    if not text:
        return [], []
    cleaned = re.sub(r"[^a-z0-9\s]", " ", text.lower())
    raw_tokens = []
    semantic_tokens = []
    for word in cleaned.split():
        if word in stopwords:
            continue
        stemmed = _simple_stem(word)
        if stemmed in stopwords:
            continue
        raw_tokens.append(stemmed)
        semantic = synonyms.get(word) or synonyms.get(stemmed) or stemmed
        semantic_tokens.append(semantic)
    return raw_tokens, semantic_tokens


def _cosine_similarity(tokens_a, tokens_b):
    """Compute cosine similarity between two token sequences."""
    if not tokens_a or not tokens_b:
        return 0.0
    freq_a = Counter(tokens_a)
    freq_b = Counter(tokens_b)
    common = set(freq_a.keys()) & set(freq_b.keys())
    if not common:
        return 0.0
    dot = sum(freq_a[t] * freq_b[t] for t in common)
    mag_a = math.sqrt(sum(v * v for v in freq_a.values()))
    mag_b = math.sqrt(sum(v * v for v in freq_b.values()))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def _token_overlap_similarity(tokens_a, tokens_b):
    """Blend Jaccard and containment similarity so concise titles match rich ones."""
    set_a = set(tokens_a)
    set_b = set(tokens_b)
    if not set_a or not set_b:
        return 0.0
    inter = len(set_a & set_b)
    if inter == 0:
        return 0.0
    jaccard = inter / len(set_a | set_b)
    containment = inter / min(len(set_a), len(set_b))
    return 0.55 * jaccard + 0.45 * containment


def _token_sort_fuzzy(tokens_a, tokens_b, text_a, text_b):
    """Compute fuzzy string similarity invariant to word order."""
    sorted_a = " ".join(sorted(set(tokens_a))) if tokens_a else (text_a or "").lower().strip()
    sorted_b = " ".join(sorted(set(tokens_b))) if tokens_b else (text_b or "").lower().strip()
    if not sorted_a or not sorted_b:
        return 0.0
    return SequenceMatcher(None, sorted_a, sorted_b).ratio()


def _haversine_meters(lat1, lng1, lat2, lng2):
    """Return great-circle distance in meters between two lat/lng coordinates."""
    radius_m = 6371000.0
    phi1 = math.radians(float(lat1))
    phi2 = math.radians(float(lat2))
    dphi = math.radians(float(lat2) - float(lat1))
    dlambda = math.radians(float(lng2) - float(lng1))
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    return 2.0 * radius_m * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


class MatchingEngine:
    """AI-inspired similarity scoring engine for lost and found campus items."""

    MIN_MATCH_SCORE = 25
    STRONG_MATCH_THRESHOLD = 65
    GOOD_MATCH_THRESHOLD = 45

    WEIGHT_NAME = 0.40
    WEIGHT_DESCRIPTION = 0.30
    WEIGHT_CATEGORY = 0.12
    WEIGHT_LOCATION = 0.18

    @classmethod
    def score_name(cls, title_a, title_b):
        """Compare two item names and return a 0-100 similarity score."""
        raw_a, sem_a = _tokenize(title_a, STOPWORDS, ITEM_SYNONYMS)
        raw_b, sem_b = _tokenize(title_b, STOPWORDS, ITEM_SYNONYMS)
        if not raw_a and not raw_b:
            return 0
        if not raw_a or not raw_b:
            ratio = SequenceMatcher(
                None, (title_a or "").lower().strip(), (title_b or "").lower().strip()
            ).ratio()
            return round(ratio * 100)

        cosine = _cosine_similarity(sem_a, sem_b)
        overlap = _token_overlap_similarity(sem_a, sem_b)
        fuzzy = _token_sort_fuzzy(raw_a, raw_b, title_a, title_b)
        sem_fuzzy = _token_sort_fuzzy(sem_a, sem_b, title_a, title_b)

        blended = (
            0.35 * cosine
            + 0.30 * overlap
            + 0.20 * max(fuzzy, sem_fuzzy)
            + 0.15 * SequenceMatcher(None, (title_a or "").lower(), (title_b or "").lower()).ratio()
        )
        return max(0, min(100, round(blended * 100)))

    @classmethod
    def score_description(cls, desc_a, desc_b, title_a="", title_b=""):
        """Compare item descriptions (with cross-title keyword support) from 0-100."""
        raw_a, sem_a = _tokenize(desc_a, STOPWORDS, ITEM_SYNONYMS)
        raw_b, sem_b = _tokenize(desc_b, STOPWORDS, ITEM_SYNONYMS)

        if not raw_a or not raw_b:
            return 0

        # Include bigrams for phrase-level matching (e.g. "silver sticker", "cracked screen")
        bigrams_a = [f"{sem_a[i]}_{sem_a[i + 1]}" for i in range(len(sem_a) - 1)]
        bigrams_b = [f"{sem_b[i]}_{sem_b[i + 1]}" for i in range(len(sem_b) - 1)]

        unigram_cos = _cosine_similarity(sem_a, sem_b)
        bigram_cos = _cosine_similarity(bigrams_a, bigrams_b) if bigrams_a and bigrams_b else 0.0
        overlap = _token_overlap_similarity(sem_a, sem_b)
        fuzzy = _token_sort_fuzzy(raw_a, raw_b, desc_a, desc_b)

        # Cross-field signal: keywords in one item's title appearing in the other's description
        _, title_sem_a = _tokenize(title_a, STOPWORDS, ITEM_SYNONYMS)
        _, title_sem_b = _tokenize(title_b, STOPWORDS, ITEM_SYNONYMS)
        cross_a = len(set(title_sem_a) & set(sem_b)) / max(1, len(set(title_sem_a)))
        cross_b = len(set(title_sem_b) & set(sem_a)) / max(1, len(set(title_sem_b)))
        cross_signal = (cross_a + cross_b) / 2.0

        blended = (
            0.40 * unigram_cos
            + 0.15 * bigram_cos
            + 0.25 * overlap
            + 0.10 * fuzzy
            + 0.10 * cross_signal
        )
        return max(0, min(100, round(blended * 100)))

    @classmethod
    def score_category(cls, cat_a, cat_b, text_a="", text_b=""):
        """Compare item categories and return a 0-100 similarity score."""
        norm_a = (cat_a or "").strip()
        norm_b = (cat_b or "").strip()
        if not norm_a or not norm_b:
            return 0
        if norm_a.lower() == norm_b.lower():
            return 100

        pair = frozenset((norm_a, norm_b))
        if pair in RELATED_CATEGORIES:
            return RELATED_CATEGORIES[pair]

        # If one item is categorized as 'Other', check if its text mentions the other category
        if "Other" in pair:
            other_cat = norm_b if norm_a == "Other" else norm_a
            other_text = text_a if norm_a == "Other" else text_b
            _, sem_text = _tokenize(other_text, STOPWORDS, ITEM_SYNONYMS)
            keywords = CATEGORY_KEYWORDS.get(other_cat, set())
            if set(sem_text) & keywords:
                return 65
            return 20

        return 0

    @classmethod
    def score_location(cls, loc_a, loc_b, lat_a=None, lng_a=None, lat_b=None, lng_b=None):
        """Compare reported campus locations using text similarity and optional GPS proximity."""
        raw_a, sem_a = _tokenize(loc_a, LOCATION_STOPWORDS, LOCATION_SYNONYMS)
        raw_b, sem_b = _tokenize(loc_b, LOCATION_STOPWORDS, LOCATION_SYNONYMS)

        if raw_a and raw_b:
            cosine = _cosine_similarity(sem_a, sem_b)
            overlap = _token_overlap_similarity(sem_a, sem_b)
            fuzzy = _token_sort_fuzzy(raw_a, raw_b, loc_a, loc_b)
            text_score = round((0.40 * cosine + 0.40 * overlap + 0.20 * fuzzy) * 100)
        elif (loc_a or "").strip() and (loc_b or "").strip():
            text_score = round(
                SequenceMatcher(
                    None, loc_a.lower().strip(), loc_b.lower().strip()
                ).ratio()
                * 100
            )
        else:
            text_score = 0

        text_score = max(0, min(100, text_score))

        has_coords = (
            lat_a is not None
            and lng_a is not None
            and lat_b is not None
            and lng_b is not None
        )
        if not has_coords:
            return text_score

        try:
            distance_m = _haversine_meters(lat_a, lng_a, lat_b, lng_b)
        except (TypeError, ValueError):
            return text_score

        if distance_m <= 40:
            geo_score = 100
        elif distance_m <= 120:
            geo_score = 85
        elif distance_m <= 250:
            geo_score = 65
        elif distance_m <= 500:
            geo_score = 40
        elif distance_m <= 900:
            geo_score = 20
        else:
            geo_score = 0

        return max(0, min(100, round(0.55 * text_score + 0.45 * geo_score)))

    @classmethod
    def classify_confidence(cls, score):
        """Return a human-readable confidence label for a 0-100 match score."""
        if score >= cls.STRONG_MATCH_THRESHOLD:
            return "Strong Match"
        if score >= cls.GOOD_MATCH_THRESHOLD:
            return "Good Match"
        return "Possible Match"

    @classmethod
    def compare_items(cls, item_a, item_b):
        """
        Compare two items (typically one lost and one found) and return full match metrics.

        Returns a dict with:
        - match_score (0-100)
        - name_score (0-100)
        - description_score (0-100)
        - category_score (0-100)
        - location_score (0-100)
        - confidence_label
        - is_strong
        - reasons (list of concise explanation strings)
        """
        title_a = item_a.get("title") or ""
        title_b = item_b.get("title") or ""
        desc_a = item_a.get("description") or ""
        desc_b = item_b.get("description") or ""
        cat_a = item_a.get("category") or ""
        cat_b = item_b.get("category") or ""
        loc_a = item_a.get("location_name") or ""
        loc_b = item_b.get("location_name") or ""

        name_score = cls.score_name(title_a, title_b)
        description_score = cls.score_description(desc_a, desc_b, title_a, title_b)
        category_score = cls.score_category(
            cat_a,
            cat_b,
            f"{title_a} {desc_a}",
            f"{title_b} {desc_b}",
        )
        location_score = cls.score_location(
            loc_a,
            loc_b,
            item_a.get("latitude"),
            item_a.get("longitude"),
            item_b.get("latitude"),
            item_b.get("longitude"),
        )

        raw_score = (
            name_score * cls.WEIGHT_NAME
            + description_score * cls.WEIGHT_DESCRIPTION
            + category_score * cls.WEIGHT_CATEGORY
            + location_score * cls.WEIGHT_LOCATION
        )

        # Prevent unrelated items in the same category/building from producing false positives
        text_signal = 0.60 * name_score + 0.40 * description_score
        if text_signal < 18:
            raw_score = min(raw_score, text_signal * 1.2)
        elif text_signal < 32:
            raw_score = min(raw_score, text_signal + 20)

        match_score = max(0, min(100, round(raw_score)))

        reasons = cls._build_reasons(
            title_a,
            title_b,
            desc_a,
            desc_b,
            cat_a,
            cat_b,
            loc_a,
            loc_b,
            name_score,
            description_score,
            category_score,
            location_score,
        )

        return {
            "match_score": match_score,
            "name_score": name_score,
            "description_score": description_score,
            "category_score": category_score,
            "location_score": location_score,
            "confidence_label": cls.classify_confidence(match_score),
            "is_strong": match_score >= cls.STRONG_MATCH_THRESHOLD,
            "reasons": reasons,
        }

    @classmethod
    def _build_reasons(
        cls,
        title_a,
        title_b,
        desc_a,
        desc_b,
        cat_a,
        cat_b,
        loc_a,
        loc_b,
        name_score,
        description_score,
        category_score,
        location_score,
    ):
        """Generate concise, user-facing explanations for why two items matched."""
        reasons = []
        if name_score >= 60:
            reasons.append(f"High item name similarity ({name_score}%)")
        elif name_score >= 30:
            reasons.append(f"Partial item name similarity ({name_score}%)")

        _, sem_a = _tokenize(f"{title_a} {desc_a}", STOPWORDS, ITEM_SYNONYMS)
        _, sem_b = _tokenize(f"{title_b} {desc_b}", STOPWORDS, ITEM_SYNONYMS)
        shared_terms = sorted(set(sem_a) & set(sem_b))
        if shared_terms:
            preview = ", ".join(shared_terms[:5])
            reasons.append(f"Matching keywords: {preview}")

        if category_score == 100 and cat_a:
            reasons.append(f"Exact category match ({cat_a})")
        elif category_score >= 35 and cat_a and cat_b:
            reasons.append(f"Related categories ({cat_a} & {cat_b})")

        if location_score >= 60 and loc_a and loc_b:
            reasons.append(f"Close campus location ({loc_a} / {loc_b})")
        elif location_score >= 30 and loc_a and loc_b:
            reasons.append(f"Similar campus area ({location_score}%)")

        if description_score >= 50:
            reasons.append(f"Strong description match ({description_score}%)")

        if not reasons:
            reasons.append("Low overall text and attribute overlap")
        return reasons
