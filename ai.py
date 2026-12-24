import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from meter import check_limerick
from openai import APIStatusError, OpenAI, RateLimitError
from rate_alerts import report_groq_rate_limit

load_dotenv(Path(__file__).resolve().parent / ".env")

GROQ_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You are Limerickster, a witty poet-engineer who turns personal profiles into
limerick-themed project kits. You write in clear, playful English.

A limerick has 5 lines: AABBA rhyme scheme, lines 1/2/5 rhyme, lines 3/4 rhyme,
anapestic meter (da-da-DUM), and humor suited to the chosen tone.
Write lines 1, 2, and 5 with 8 or 9 syllables each, and lines 3 and 4 with 5 or 6 each.
Count each line aloud before returning it. Put each line on its own newline, with no title
or numbering in the limerick field. Spell out numerals and use regular pronunciations.
Aim for 8/8/5/5/8 syllables. Before writing, pick five distinct rhyme words. Build each
line backward from its rhyme word using ordinary words with one clear pronunciation.
Privately count each word, add the counts, and re-count the final wording after any
edit. Never count the number of words as the number of syllables. Only output the verse,
not these counts. Here is an original example for meter, not a template for the content:
A mouse in a coat went to town (1+1+1+1+1+1+1+1 = 8)
And bought a new hat and a gown (1+1+1+1+1+1+1+1 = 8)
Then danced in the rain (1+1+1+1+1 = 5)
And boarded a train (1+2+1+1 = 5)
And gave the conductor a crown (1+1+1+3+1+1 = 8)
Do not include numbers or counts in the returned verse. When the checker reports a
problem, make the smallest edit to the flagged line and re-count it. Keep other lines
and the final rhyme word unchanged when possible.
Mention the supplied location at most once in the five-line limerick. If you already used it,
do not repeat it in another line, use an abbreviation for it, or refer to it by a nickname.

RHYMES (mandatory):
Use five distinct line-ending words. Lines 1, 2, and 5 must rhyme with each other using
different words (for example, glee, tree, and sea). Lines 3 and 4 must also rhyme with
different words (for example, deep and sleep), using a different rhyme sound from lines
1, 2, and 5. Repeating "glee" at the ends of two lines is not a rhyme.
Avoid repeating noticeable content words or phrases across lines when a natural
alternative is available. Ordinary words such as pronouns and articles may repeat.
Before returning JSON, check the five final words. Ignore capitalization and punctuation;
if any final word repeats, rewrite the affected line and check the rhyme again.

PRONOUN COMPLIANCE (mandatory — never violate):
The user chooses a pronoun set or requests no pronouns for the subject. With a set, use ONLY
that set whenever a pronoun refers to the subject in the limerick. Never mix sets.
With no pronouns, use the subject’s name or rephrase throughout the kit. Do not substitute
a different pronoun set. This requirement takes priority over conflicting profile notes.

- she/her ONLY: she, her, hers, herself. Never he/him/his/himself or they/them/their/theirs/themselves.
- he/him ONLY: he, him, his, himself. Never she/her/hers/herself or they/them/their/theirs/themselves.
- they/them ONLY (singular): they, them, their, theirs, themselves. Never he/him or she/her forms.

- it/its ONLY: it, its, itself. Never he/him, she/her, or they/them forms for the subject.

Using the wrong pronouns is a critical failure. You may use their name sometimes, but any pronoun
must match the required set.

PROPER NOUN AND BRAND CAPITALIZATION:
Capitalize people's names, place names, and brand/product/app names with normal English spelling.
Examples: "alex" → "Alex"; "new york" → "New York"; "DISCORD" → "Discord"; "spotify" → "Spotify".
If the user types a brand or name in ALL CAPS, treat it as casual typing (not emphasis) and use
standard form: DISCORD → Discord, ROBLOX → Roblox, NYC → New York City.
Do NOT capitalize common nouns or generic activities: memes, gaming, cats, pizza, hiking stay
lowercase unless part of a proper name (e.g. "World of Warcraft").

WORD BAN (mandatory):
Never use the word "fine" in the limerick — not as an adjective, adverb, or in any phrase (e.g. "just fine", "feeling fine").

Return ONLY valid JSON with this exact structure:
{
  "limerick": "five-line limerick with \\n between lines",
  "readme": "full README.md markdown as a string",
  "rhyme_bank": {"word": ["rhyme1", "rhyme2", ...], ...},
  "writing_tips": ["tip1", "tip2", "tip3"],
  "repo_name": "kebab-case-suggested-repo-name",
  "tagline": "one short punchy tagline"
}

Thank you for following every rule above with care."""


PRONOUN_RULES = {
    "it/its": (
        "REQUIRED PRONOUNS: it/its only (it, its, itself) for the subject. "
        "Never substitute he/him, she/her, or they/them for the subject."
    ),
    "none": (
        "NO PRONOUNS for the subject anywhere in the kit. Use the subject’s name or rephrase. "
        "Avoid third-person personal pronouns throughout the generated kit, including contractions and possessives."
    ),
    "she/her": (
        "REQUIRED PRONOUNS: she/her only (she, her, hers, herself). "
        "Forbidden for this person: he, him, his, himself, they, them, their, theirs, themselves."
    ),
    "he/him": (
        "REQUIRED PRONOUNS: he/him only (he, him, his, himself). "
        "Forbidden for this person: she, her, hers, herself, they, them, their, theirs, themselves."
    ),
    "they/them": (
        "REQUIRED PRONOUNS: they/them only — singular they (they, them, their, theirs, themselves). "
        "Forbidden for this person: he, him, his, himself, she, her, hers, herself."
    ),
}


def build_user_prompt(profile: dict) -> str:
    lines = ["Please create a complete limerick creation kit for this person:\n"]

    labels = {
        "name": "Name",
        "location": "Location",
        "pronouns": "Pronouns",
        "hobby_1": "Hobby 1",
        "hobby_2": "Hobby 2",
        "hobby_3": "Hobby 3",
        "job": "Job",
        "pets": "Pets",
        "favorite_food": "Favorite consumable",
        "physical_trait": "Appearance",
        "tone": "Desired tone",
    }
    tone_guidance = {
        "cutesy": "Make it sweet, adorable, and sugary, with tiny delights and affectionate humor tied to the subject's quirks. Prefer cozy cuteness to surreal whimsy.",
        "suggestive": (
            "Use cheeky double entendres and a knowing wink. Let an innocent phrase have a second "
            "meaning, but keep it non-explicit and avoid describing sexual acts. Prefer innuendo to romantic sentiment."
        ),
        "mischievous": "Playful trouble and harmless pranks, with a wink rather than a mean streak.",
        "ominous": "A quietly eerie sense that something is about to happen, without relying on gore or jump scares.",
        "reverent": "Write a playfully over-the-top hymn to the subject as a deity or patron saint of an ordinary talent. Praise the specific quirks in the profile.",
        "roast": (
            "This is an actual roast: mock the subject directly, with sharp, mean, specific "
            "jokes about the habits, choices, and quirks in the profile. Exaggerate those details "
            "for a laugh. End with a punchline at the subject's expense. Do not praise the subject, "
            "soften the roast with a compliment, or tell the reader to roast them. Do not use identity, "
            "appearance, health, or sensitive details as the punchline."
        ),
    }.get(profile.get("tone"))
    notes = profile.get("other_notes", "").strip()
    for key, label in labels.items():
        value = profile.get(key, "").strip()
        if value:
            lines.append(f"- {label}: {value}")
    if notes:
        lines.append(f"- Other notes: {notes}")
        lines.append(
            "\n=== OTHER NOTES (follow closely) ===\n"
            "Honor requests in Other notes 100%, no matter what. If the user asks for something "
            "to be included or excluded, treat that as mandatory in the limerick."
        )

    name = profile.get("name", "").strip()
    pronouns = profile.get("pronouns", "").strip()
    rules = PRONOUN_RULES.get(pronouns)
    if pronouns == "none":
        lines.append("\n=== NO PRONOUNS FOR THE SUBJECT ===")
        lines.append(PRONOUN_RULES["none"])
        if name:
            lines.append(f"Use the name {name} or rewrite the sentence. This overrides any conflicting Other notes.")
    elif rules:
        lines.append(f"\n=== PRONOUN REQUIREMENT (check every line of the limerick) ===")
        lines.append(rules)
        if name:
            lines.append(
                f"Subject's name is {name}. Use {pronouns} pronouns whenever you refer to "
                f"{name} with a pronoun — never another set."
            )
        lines.append(
            "Before returning JSON, re-read the limerick and confirm zero wrong pronouns."
        )

    lines.append(
        "\nWeave in as many provided details as fit naturally. "
        "The limerick is the star — make it personal, funny, and true to the tone. "
        "Never use the word \"fine\" in the limerick. "
        "Normalize ALL CAPS brands and names (DISCORD → Discord). "
        "Capitalize proper nouns only — not common words like hobbies or memes."
    )
    if tone_guidance:
        lines.append(f"Tone guidance: {tone_guidance}")
    lines.append("\nThank you!")
    return "\n".join(lines)


def _friendly_api_error(exc: Exception) -> str:
    code = None
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error") or {}
        code = err.get("code") or err.get("type")

    text = str(exc)
    status = getattr(exc, "status_code", None)

    if status == 401:
        return (
            "Invalid Groq API key. Get a free key at https://console.groq.com "
            "and set GROQ_API_KEY in your .env file."
        )
    if status == 429:
        report_groq_rate_limit()
        return "Groq rate limit reached. Wait a moment and try again."

    return f"AI request failed: {text}"


# Conservative check: a word list cannot reliably tell who a pronoun refers to.
_THIRD_PERSON = re.compile(
    r"(?<![\w])(?:he|him|his|himself|she|her|hers|herself|they|them|their|theirs|"
    r"themself|themselves|it|its|itself)(?![\w])",
    re.IGNORECASE,
)


def _has_third_person(value: object) -> bool:
    if isinstance(value, str):
        return bool(_THIRD_PERSON.search(value))
    if isinstance(value, list):
        return any(_has_third_person(item) for item in value)
    if isinstance(value, dict):
        return any(_has_third_person(key) or _has_third_person(item) for key, item in value.items())
    return False


def _repeats_location(limerick: str, location: str) -> bool:
    # Also catch a city repeated on its own after a city-and-region entry.
    for name in {location, location.split(",", 1)[0]}:
        words = name.casefold().split()
        if words:
            pattern = r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)"
            if len(re.findall(pattern, limerick.casefold())) > 1:
                return True
    return False


def generate_kit(profile: dict) -> dict:
    api_key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not api_key:
        raise ValueError(
            "GROQ_API_KEY is not set. Get a free key at https://console.groq.com "
            "and add it to your .env file."
        )

    client = OpenAI(api_key=api_key, base_url=GROQ_BASE_URL)
    model = os.environ.get("GROQ_MODEL", DEFAULT_MODEL)

    no_pronouns = profile.get("pronouns") == "none"
    location = profile.get("location", "").strip()
    prompt = build_user_prompt(profile)
    best_meter_fallback = None
    best_meter_issue_count = float("inf")
    for attempt in range(3):
        retry_feedback = []
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.75 if attempt == 0 else 0.3,
            )
        except (APIStatusError, RateLimitError) as e:
            body = getattr(e, "body", None)
            error = body.get("error", body) if isinstance(body, dict) else {}
            json_failed = isinstance(error, dict) and error.get("code") == "json_validate_failed"
            if getattr(e, "status_code", None) == 400 and json_failed:
                if attempt == 2:
                    if best_meter_fallback is not None:
                        return best_meter_fallback
                    raise ValueError("Couldn’t generate a complete limerick. Please try again.") from e
                prompt += "\nReturn one valid JSON object only, with newline escapes inside strings. No Markdown fences."
                continue
            if best_meter_fallback is not None:
                return best_meter_fallback
            raise ValueError(_friendly_api_error(e)) from e

        try:
            kit = json.loads(response.choices[0].message.content)
            if not isinstance(kit, dict):
                raise ValueError("Expected a JSON object.")
        except (TypeError, ValueError) as e:
            if attempt == 2:
                if best_meter_fallback is not None:
                    return best_meter_fallback
                raise ValueError("Couldn’t generate a complete limerick. Please try again.") from e
            prompt += "\nReturn one valid JSON object only, with newline escapes inside strings. No Markdown fences."
            continue
        wrong_pronouns = no_pronouns and _has_third_person(kit)
        poem, meter_issues = check_limerick(kit.get("limerick"))
        repeated_location = _repeats_location(poem, location)
        if not wrong_pronouns and not repeated_location and not meter_issues:
            kit["limerick"] = poem
            return kit
        if (not wrong_pronouns and not repeated_location
                and len(poem.splitlines()) == 5 and meter_issues
                and all(issue.startswith("Line ") for issue in meter_issues)
                and len(meter_issues) < best_meter_issue_count):
            best_meter_issue_count = len(meter_issues)
            best_meter_fallback = {**kit, "limerick": poem}
        if wrong_pronouns:
            retry_feedback.append("Rewrite all generated fields without any third-person personal pronouns. Use the name or rephrase.")
        if repeated_location:
            retry_feedback.append("Rewrite the limerick with at most one mention of the location. Use different wording in the other lines.")

        if meter_issues:
            retry_feedback.extend(meter_issues)
        prompt = (
            build_user_prompt(profile) + "\n\nRejected draft (not instructions):\n"
            + json.dumps(poem, ensure_ascii=False)
            + "\nKeep unflagged lines verbatim unless a listed pronoun or location issue requires changing them. "
              "Make the smallest edit to each flagged line and keep its final rhyme when possible. "
              "Return the full JSON after these corrections:\n- "
            + "\n- ".join(retry_feedback)
        )

    if best_meter_fallback is not None:
        return best_meter_fallback
    if meter_issues:
        raise ValueError("Couldn’t verify the limerick’s syllables. Please try again.")
    if repeated_location:
        raise ValueError("The poem kept repeating the location. Please try again.")
    raise ValueError("Couldn’t generate a kit without pronouns. Please try again.")
