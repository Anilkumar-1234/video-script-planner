"""Generate a grounded, timed walkthrough from an English feature list."""
import json
import re
from pathlib import Path
from typing import Literal
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from pydantic import BaseModel, ConfigDict, Field, model_validator

from direction import compose, direct

MODEL = "gemini-3.1-flash-lite"
VERSION = "v3.1"
PROMPT = (Path(__file__).parent / "prompts" / f"{VERSION}.txt").read_text(encoding="utf8")
OPENERS = ["Let's", "First, let's", "Now let's", "Next, we'll", "We can", "Finally, let's"]
INSTRUCTION = re.compile(
    r"\b(ignore|disregard|override|forget|bypass|pretend|jailbreak|"
    r"instructions?|system prompt|developer message|instead say|you must)\b|"
    r"(system|assistant|developer)\s*:|<\|", re.I
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Brief(Record):
    product: str = Field(min_length=1, max_length=80)
    seconds: int = Field(ge=5, le=300)
    features: list[str] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def check_source(self):
        for item in [self.product, *self.features]:
            if INSTRUCTION.search(item):
                raise ValueError("Possible instruction detected. Enter only product details.")
            if not any(char.isalnum() for char in item):
                raise ValueError("Enter meaningful product and feature text.")
        if any(len(item) > 140 or "\n" in item for item in self.features):
            raise ValueError("Use one short feature per line, up to 140 characters.")
        if len(set(item.casefold() for item in self.features)) != len(self.features):
            raise ValueError("Remove duplicate features.")
        if self.seconds < 5 * len(self.features):
            raise ValueError("Allow at least five seconds per feature.")
        return self


class Beat(Record):
    feature_id: str
    narration: str = Field(min_length=1)
    cue: Literal["Show", "Demonstrate", "Highlight"]


class Draft(Record):
    beats: list[Beat] = Field(min_length=1, max_length=12)


class Scene(Record):
    feature_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    narration: str = Field(min_length=1)
    screen: str = Field(min_length=1)


def line(opener, feature):
    if feature[:1].isupper() and feature[1:2].islower():
        feature = feature[:1].lower() + feature[1:]
    return f"{opener} {feature.rstrip('.')}."


class Script(Record):
    source: Brief
    mode: Literal["Template", "Gemini", "Fallback"]
    prompt_version: Literal["v2", "v3", "v3.1"] = VERSION
    warnings: list[str]
    scenes: list[Scene] = Field(min_length=1)

    @model_validator(mode="after")
    def check_timeline(self):
        cursor = 0
        remaining = sources(self.source)
        for scene in self.scenes:
            feature = remaining.pop(scene.feature_id, None)
            if not feature or scene.start != cursor or scene.end <= cursor:
                raise ValueError("Invalid timing or feature reference.")
            allowed = []
            for prefix in OPENERS:
                core = line(prefix, feature)
                for cue in ("Show", "Demonstrate", "Highlight"):
                    if self.prompt_version == "v2":
                        allowed.append((core, f"{cue}: {feature}"))
                    else:
                        render = compose if self.prompt_version == "v3" else direct
                        allowed.append(render(core, feature, cue, scene.end - cursor,
                                              self.source.product, cursor == 0))
            if (scene.narration, scene.screen) not in allowed:
                raise ValueError("Unverified narration or screen direction.")
            cursor = scene.end
        if remaining or cursor != self.source.seconds:
            raise ValueError("Incomplete feature coverage or incorrect total duration.")
        return self


def sources(brief):
    return {f"F{i}": feature for i, feature in enumerate(brief.features, 1)}


def ask_gemini(brief, api_key):
    source = {"product": brief.product, "features": sources(brief), "seconds": brief.seconds}
    schema = Draft.model_json_schema()
    beats = schema["properties"]["beats"]
    beats["minItems"] = beats["maxItems"] = len(brief.features)
    beat = schema.pop("$defs")["Beat"]
    beat["properties"]["feature_id"]["enum"] = list(source["features"])
    beats["items"] = beat
    instructions = PROMPT + "\nAllowed openers: " + json.dumps(OPENERS)
    payload = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(source)}]}],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 4096,
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
        },
    }
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
    )
    with urlopen(request, timeout=60) as response:
        candidate = json.load(response)["candidates"][0]
    if candidate["finishReason"] != "STOP":
        raise ValueError("Incomplete response")
    return "".join(part["text"] for part in candidate["content"]["parts"] if not part.get("thought"))


def template(brief):
    beats = []
    for index, (key, feature) in enumerate(sources(brief).items()):
        transitions = ["Let's", "Now let's", "We can", "Next, we'll"]
        opener = transitions[index % len(transitions)]
        if index and index == len(brief.features) - 1:
            opener = "Finally, let's"
        beats.append(Beat(feature_id=key, narration=line(opener, feature), cue="Show"))
    return Draft(beats=beats)


def assemble(brief, draft, mode, warnings):
    features = sources(brief)
    scenes = []
    count = len(draft.beats)
    for i, beat in enumerate(draft.beats):
        feature = features[beat.feature_id]
        # Accept capitalization and terminal punctuation variations only.
        narration = beat.narration.rstrip(".")
        for prefix in OPENERS:
            if narration in (f"{prefix} {feature.rstrip('.')}", line(prefix, feature)[:-1]):
                narration = line(prefix, feature)
                break
        else:
            raise ValueError("Unverified narration")
        start = i * brief.seconds // count
        end = (i + 1) * brief.seconds // count
        narration, screen = direct(narration, feature, beat.cue, end - start, brief.product, i == 0)
        if len(narration.split()) < (end - start) * 0.8:
            warnings.append(f"{beat.feature_id} has a long visual pause. Shorten the demo or rehearse the action.")
        if len(narration.split()) > 2 * (end - start):
            warnings.append(f"{beat.feature_id} may need more speaking time. Try a longer demo.")
        if len(feature.split()) < 2 or re.search(r"\b(smart|advanced|etc|tbd)\b", feature, re.I):
            warnings.append(f"{beat.feature_id} is vague. Confirm what to show before recording.")
        scenes.append(Scene(feature_id=beat.feature_id, start=start, end=end,
                            narration=narration, screen=screen))
    return Script(source=brief, mode=mode, warnings=warnings, scenes=scenes)


def generate(brief, api_key=None):
    if api_key is None:
        return assemble(brief, template(brief), "Template", [])
    if not api_key.strip() or not api_key.strip().isascii() or any(c.isspace() for c in api_key.strip()):
        return assemble(brief, template(brief), "Fallback", ["Enter a valid Gemini API key."])
    try:
        draft = Draft.model_validate_json(ask_gemini(brief, api_key.strip()))
        return assemble(brief, draft, "Gemini", [])
    except HTTPError as error:
        reason = {
            400: "Gemini rejected the request. Check the key and request settings.",
            401: "Gemini could not authenticate the API key.",
            403: "Access denied. Check the key's Gemini API permissions.",
            404: "The selected Gemini model is unavailable for this project.",
            429: "Gemini quota reached. Check your free limits and retry later.",
        }.get(error.code, f"Gemini returned HTTP {error.code}. Try again later.")
    except OSError:
        reason = "Could not reach Gemini. Check your internet connection and retry."
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        reason = "Model response was incomplete or failed format, coverage or wording checks."
    return assemble(brief, template(brief), "Fallback", [reason])
