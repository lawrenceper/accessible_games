"""
Voices: the computer's speech voices, sorted into languages for the
speech settings.

A Speaker lists the voices it can use as Voice objects (see
Speaker.voices). A VoiceCatalog sorts them the way the settings dialog
shows them, like a library shelving books by language: the computer's
own language first, then every other English region, then every other
language from A to Z. Inside a language, voices go from A to Z.

The Voice setting (VoiceSetting in soundstage_settings.py) holds a
voice's id, or SYSTEM_VOICE for the
computer's own voice. Picking a language in the settings dialog switches
to a voice in it: the computer's own voice for the computer's own
language, and otherwise the first voice that isn't a novelty voice like
Bubbles or Bells.
"""

from __future__ import annotations

import locale
import os
import re
from dataclasses import dataclass

# The Voice setting's value for the computer's own voice.
SYSTEM_VOICE = "system"
SYSTEM_VOICE_LABEL = "System default"

# Spoken for voices that don't say what language they speak.
UNKNOWN_LANGUAGE = "Unknown language"

# macOS's joke and sound effect voices. They're still in the list, but
# picking a language never lands on one by itself.
NOVELTY_VOICES = {
    "Albert",
    "Bad News",
    "Bahh",
    "Bells",
    "Boing",
    "Bubbles",
    "Cellos",
    "Deranged",
    "Good News",
    "Hysterical",
    "Jester",
    "Organ",
    "Pipe Organ",
    "Superstar",
    "Trinoids",
    "Whisper",
    "Wobble",
    "Zarvox",
}

# Language names by their two or three letter code.
LANGUAGES = {
    "af": "Afrikaans",
    "am": "Amharic",
    "ar": "Arabic",
    "as": "Assamese",
    "az": "Azerbaijani",
    "be": "Belarusian",
    "bg": "Bulgarian",
    "bn": "Bangla",
    "bs": "Bosnian",
    "ca": "Catalan",
    "cmn": "Mandarin Chinese",
    "cs": "Czech",
    "cy": "Welsh",
    "da": "Danish",
    "de": "German",
    "el": "Greek",
    "en": "English",
    "eo": "Esperanto",
    "es": "Spanish",
    "et": "Estonian",
    "eu": "Basque",
    "fa": "Persian",
    "fi": "Finnish",
    "fil": "Filipino",
    "fr": "French",
    "ga": "Irish",
    "gd": "Scottish Gaelic",
    "gl": "Galician",
    "gu": "Gujarati",
    "he": "Hebrew",
    "hi": "Hindi",
    "hr": "Croatian",
    "hu": "Hungarian",
    "hy": "Armenian",
    "id": "Indonesian",
    "is": "Icelandic",
    "it": "Italian",
    "ja": "Japanese",
    "ka": "Georgian",
    "kk": "Kazakh",
    "kn": "Kannada",
    "ko": "Korean",
    "la": "Latin",
    "lt": "Lithuanian",
    "lv": "Latvian",
    "mk": "Macedonian",
    "ml": "Malayalam",
    "mr": "Marathi",
    "ms": "Malay",
    "mt": "Maltese",
    "my": "Burmese",
    "nb": "Norwegian",
    "ne": "Nepali",
    "nl": "Dutch",
    "no": "Norwegian",
    "or": "Odia",
    "pa": "Punjabi",
    "pl": "Polish",
    "pt": "Portuguese",
    "ro": "Romanian",
    "ru": "Russian",
    "sk": "Slovak",
    "sl": "Slovenian",
    "sq": "Albanian",
    "sr": "Serbian",
    "sv": "Swedish",
    "sw": "Swahili",
    "ta": "Tamil",
    "te": "Telugu",
    "th": "Thai",
    "tr": "Turkish",
    "uk": "Ukrainian",
    "ur": "Urdu",
    "vi": "Vietnamese",
    "yue": "Cantonese",
    "zh": "Chinese",
}

# Region names by their code, kept short the way macOS says them.
REGIONS = {
    "001": "World",
    "029": "Caribbean",
    "419": "Latin America",
    "AE": "United Arab Emirates",
    "AR": "Argentina",
    "AT": "Austria",
    "AU": "Australia",
    "BE": "Belgium",
    "BG": "Bulgaria",
    "BR": "Brazil",
    "CA": "Canada",
    "CH": "Switzerland",
    "CL": "Chile",
    "CN": "China",
    "CO": "Colombia",
    "CZ": "Czechia",
    "DE": "Germany",
    "DK": "Denmark",
    "EE": "Estonia",
    "EG": "Egypt",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GB": "UK",
    "GR": "Greece",
    "HK": "Hong Kong",
    "HR": "Croatia",
    "HU": "Hungary",
    "ID": "Indonesia",
    "IE": "Ireland",
    "IL": "Israel",
    "IN": "India",
    "IR": "Iran",
    "IS": "Iceland",
    "IT": "Italy",
    "JP": "Japan",
    "KE": "Kenya",
    "KR": "Korea",
    "KZ": "Kazakhstan",
    "LT": "Lithuania",
    "LU": "Luxembourg",
    "LV": "Latvia",
    "MX": "Mexico",
    "MY": "Malaysia",
    "NG": "Nigeria",
    "NL": "Netherlands",
    "NO": "Norway",
    "NZ": "New Zealand",
    "PE": "Peru",
    "PH": "Philippines",
    "PK": "Pakistan",
    "PL": "Poland",
    "PT": "Portugal",
    "RO": "Romania",
    "RS": "Serbia",
    "RU": "Russia",
    "SA": "Saudi Arabia",
    "SE": "Sweden",
    "SG": "Singapore",
    "SI": "Slovenia",
    "SK": "Slovakia",
    "TH": "Thailand",
    "TR": "Turkey",
    "TW": "Taiwan",
    "UA": "Ukraine",
    "UK": "UK",
    "US": "US",
    "VE": "Venezuela",
    "VN": "Vietnam",
    "ZA": "South Africa",
}


@dataclass(frozen=True)
class Voice:
    """
    One voice the computer can speak with.

    Args:
        id: What the Speaker needs to switch to it. This is what the
            Voice setting saves.
        name: The voice's name, like "Daniel".
        language: Its language code, like "en-GB", or "" if unknown.
        language_name: What the speech system itself calls the
            language, like "English (Caribbean)", used when the code
            isn't one Soundstage knows. Often "".
    """

    id: str
    name: str
    language: str = ""
    language_name: str = ""


def normalize_language(code: str) -> str:
    """
    Write a language code one way, so "en_us", "en-US" and "en-us" match.

    Args:
        code: A code like "en_US", "en_US.UTF-8" or "en-gb-scotland".

    Returns:
        The language in lower case, then the region in upper case, then
        anything after it (like an accent) in lower case, joined by
        dashes, like "en-US" or "en-GB-scotland". An encoding like
        ".UTF-8" is dropped. Empty text stays empty.
    """

    code = code.strip().split(".")[0].split("@")[0]
    parts = [part.lower() for part in re.split(r"[-_]", code) if part]
    if len(parts) > 1 and (len(parts[1]) == 2 or parts[1].isdigit()):
        parts[1] = parts[1].upper()
    return "-".join(parts)


def language_label(code: str, fallback: str = "") -> str:
    """
    Say a language code in words.

    Args:
        code: A code like "en-GB".
        fallback: What the speech system calls it, like "English
            (Scotland)", for codes Soundstage doesn't know, or codes
            with an accent after the region, like "en-GB-scotland".

    Returns:
        Words like "English, UK" or "French". A name like "English
        (Scotland)" is said "English, Scotland".
    """

    code = normalize_language(code)
    if not code:
        return UNKNOWN_LANGUAGE
    language, *rest = code.split("-")
    region = rest.pop(0) if rest and not rest[0].islower() else ""
    known = language in LANGUAGES and (not region or region in REGIONS)
    if known and not rest:
        name = LANGUAGES[language]
        return f"{name}, {REGIONS[region]}" if region else name
    if fallback:
        return re.sub(r"\s*\((.*)\)\s*$", r", \1", fallback.strip())
    if language in LANGUAGES:
        words = [REGIONS.get(region, region), *rest]
        return ", ".join([LANGUAGES[language], *(word for word in words if word)])
    return code


def computer_language() -> str:
    """
    Guess the computer's language from its locale, for speech systems
    that don't say which language their own voice speaks.

    Returns:
        A code like "en-US", or "" if there's no clue.
    """

    for variable in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(variable, "")
        if value and value not in ("C", "POSIX"):
            return normalize_language(value)
    try:
        code = locale.getlocale()[0] or ""
    except ValueError:
        code = ""
    return normalize_language(code)


def short_name(voice: Voice) -> str:
    """
    A voice's name without the language macOS sometimes adds to it,
    since the Voice language combo box already says it.

    Args:
        voice: The voice.

    Returns:
        "Eddy" for "Eddy (English (UK))", but "Ava (Premium)" stays.
    """

    match = re.fullmatch(r"(.*?)\s*\((.*\(.*\))\)", voice.name)
    return match.group(1) if match else voice.name


class VoiceCatalog:
    """
    The computer's voices, sorted into languages for the settings
    dialog. See the top of this file.
    """

    def __init__(self, voices: list[Voice], system_language: str = "") -> None:
        """
        Sort voices into languages.

        Args:
            voices: Every voice the Speaker can use.
            system_language: The language the computer's own voice
                speaks, like "en-US", or "" if unknown.
        """

        self.system_language = normalize_language(system_language)
        self._by_id: dict[str, Voice] = {}
        self._by_language: dict[str, list[Voice]] = {}
        names: dict[str, str] = {}
        for voice in voices:
            if voice.id in self._by_id:
                continue
            self._by_id[voice.id] = voice
            code = normalize_language(voice.language)
            self._by_language.setdefault(code, []).append(voice)
            names.setdefault(code, voice.language_name)
        self._by_language.setdefault(self.system_language, [])

        self._labels = {
            code: language_label(code, names.get(code, ""))
            for code in self._by_language
        }
        self.languages = sorted(self._by_language, key=self._language_order)
        self._voice_labels: dict[str, str] = {}
        for code, group in self._by_language.items():
            group.sort(key=lambda voice: (short_name(voice).lower(), voice.id))
            self._voice_labels.update(_unique_labels(group))

    def _language_order(self, code: str) -> tuple[int, str]:
        """
        Where a language goes in the list: the computer's own first,
        then English, then the rest, each from A to Z.

        Args:
            code: The language's code.

        Returns:
            A key that sorts languages in that order.
        """

        if code == self.system_language:
            return (0, "")
        english = code.split("-")[0] == "en"
        return (1 if english else 2, self._labels[code].lower())

    def language_label(self, code: str) -> str:
        """
        Say one of the catalog's languages in words.

        Args:
            code: The language's code.

        Returns:
            Words like "English, UK".
        """

        return self._labels.get(code) or language_label(code)

    def voice_label(self, voice_id: str) -> str:
        """
        Say a voice in words, as the Voice combo box shows it.

        Args:
            voice_id: A voice's id, or SYSTEM_VOICE.

        Returns:
            "System default", or the voice's name, like "Daniel". A
            voice id the computer doesn't have is said as it is.
        """

        if voice_id == SYSTEM_VOICE:
            return SYSTEM_VOICE_LABEL
        return self._voice_labels.get(voice_id, voice_id)

    def has(self, voice_id: str) -> bool:
        """
        Check that the computer has a voice.

        Args:
            voice_id: A voice's id, or SYSTEM_VOICE.

        Returns:
            True for SYSTEM_VOICE and every voice in the catalog.
        """

        return voice_id == SYSTEM_VOICE or voice_id in self._by_id

    def choices(self, code: str) -> list[str]:
        """
        The voices the Voice combo box offers for a language.

        Args:
            code: The language's code.

        Returns:
            Voice ids from A to Z, with SYSTEM_VOICE first for the
            computer's own language.
        """

        ids = [voice.id for voice in self._by_language.get(code, [])]
        if code == self.system_language:
            ids.insert(0, SYSTEM_VOICE)
        return ids

    def language_of(self, voice_id: str) -> str:
        """
        Find the language a voice speaks.

        Args:
            voice_id: A voice's id, or SYSTEM_VOICE.

        Returns:
            Its language's code. The computer's own voice, and voices
            the computer doesn't have, give the computer's language.
        """

        voice = self._by_id.get(voice_id)
        if voice is None:
            return self.system_language
        return normalize_language(voice.language)

    def pick_for(self, code: str) -> str:
        """
        The voice to switch to when the player picks a language.

        Args:
            code: The language's code.

        Returns:
            SYSTEM_VOICE for the computer's own language, otherwise the
            first voice that isn't a novelty voice, or the first voice
            if they all are.
        """

        choices = self.choices(code)
        if not choices or choices[0] == SYSTEM_VOICE:
            return SYSTEM_VOICE
        voices = [self._by_id[voice_id] for voice_id in choices]
        # eSpeak's main voice for a language is named after it, like
        # "English (Scotland)", and beats its variants, like Adam.
        for voice in voices:
            if voice.language_name and voice.name == voice.language_name:
                return voice.id
        for voice in voices:
            if short_name(voice) not in NOVELTY_VOICES:
                return voice.id
        return choices[0]


def _unique_labels(voices: list[Voice]) -> dict[str, str]:
    """
    Give each voice in one language a label, numbering any that would
    otherwise sound the same, like "Samantha" and "Samantha 2".

    Args:
        voices: One language's voices, already sorted.

    Returns:
        Each voice's label, by its id.
    """

    labels: dict[str, str] = {}
    seen: dict[str, int] = {}
    for voice in voices:
        name = short_name(voice)
        seen[name] = seen.get(name, 0) + 1
        labels[voice.id] = name if seen[name] == 1 else f"{name} {seen[name]}"
    return labels
