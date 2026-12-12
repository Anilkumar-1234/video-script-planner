"""Grounded narration and presenter cues, selected by available speaking time."""

# These examples are presenter scenarios, not descriptions of extra product features.
EXAMPLES = {
    "create a study task": (
        "Imagine you have a computer networks exam tomorrow.",
        "For this example, we'll call the task “Revise network protocols.”",
        "Use “Revise network protocols” as the sample task. Keep the name in view.",
    ),
    "mark a task as complete": (
        "You've finished studying for the day.",
        "Watch how the task looks before and after this step.",
        "Hold on the unfinished task, mark it complete, then pause on the result.",
    ),
    "set deadlines": (
        "Suppose the next assignment is due on Friday.",
        "For this example, we'll use the day before it's due.",
        "Use Thursday as a sample deadline. Pause to show the chosen date.",
    ),
    "track study progress": (
        "Think back to what you planned to study today.",
        "Compare your progress with the goal you set for yourself.",
        "Frame the progress information and give viewers time to read it.",
    ),
    "add an expense": (
        "Imagine you just bought lunch and want to record what you spent.",
        "For this example, we'll use a lunch that cost two hundred rupees.",
        "Use a sample lunch expense of ₹200. Pause so viewers can read the amount.",
    ),
    "choose a category": (
        "Consider which label best describes this example.",
        "Take a moment to review the choices, then pick the one that fits your example best.",
        "Show the available choices. Pause briefly before selecting the closest match.",
    ),
    "export a report": (
        "Suppose you need a copy to review later.",
        "Before we finish, pause on the report and decide which details you'd like to review first.",
        "Keep the report in view before the export. Hold the final frame for a moment.",
    ),
}

SHOTS = {
    "Show": "Begin with the full view, then move the pointer to the action.",
    "Demonstrate": "Follow the pointer through the action and pause on the result.",
    "Highlight": "Frame the relevant area closely, then pull back to the full view.",
}


def timecode(seconds):
    return f"{seconds // 60:02}:{seconds % 60:02}"


def compose(core, feature, cue, seconds, product, first):
    example = EXAMPLES.get(feature.casefold().rstrip("."))
    before = ""
    after = "Watch the action once, then pause here to try it yourself."
    direction = SHOTS[cue]
    if example:
        before, after, direction = example
    elif first:
        before = f"In this walkthrough of {product}, we'll take it one step at a time."

    # Reserve roughly 15 percent of the scene for interaction at 120 spoken words/minute.
    budget = int(seconds * 1.7)
    narration = core
    if before and len((before + " " + core).split()) <= budget:
        narration = before + " " + core
    if len((narration + " " + after).split()) <= budget:
        narration += " " + after
    if seconds < 9:
        direction = "Keep the action in frame."
    return narration, f"{cue}: {feature.rstrip('.')}. {direction}"


# A scene may be shorter than its full script. Keep the source action first in priority.
FITNESS = {
    "track daily step count": (
        "How many steps have you taken today?", "",
        "Frame today's step count. Leave the number visible long enough to read.",
    ),
    "monitor water intake": (
        "Think back to your last glass of water.", "",
        "Shift focus to water intake and hold on the amount shown.",
    ),
    "create personalized workout plans": (
        "What would your ideal workout look like?", "",
        "Show a sample workout plan taking shape, then frame the finished plan.",
    ),
    "calculate calories burned": (
        "", "For this example, imagine you've just finished a walk.",
        "Show the calculation, then hold on the calorie estimate.",
    ),
    "track sleep duration": (
        "How long did you sleep last night?", "",
        "Center the sleep duration in the frame. Give viewers time to read it.",
    ),
    "generate weekly fitness reports": (
        "", "Here's our chance to look back at the week.",
        "Show the report being generated. Finish with the whole report in view.",
    ),
}

# Keep the shot tied to the supplied object, including on unfamiliar products.
CAMERA = {
    "Show": "Frame the action “{feature}” in the full view.",
    "Demonstrate": "Follow the action “{feature}” from start to finish.",
    "Highlight": "Move in for a closer view of “{feature}”.",
}
ACTION_SHOTS = {
    "upload": "Show the sample file, then follow the upload of {object}.",
    "select": "Pause on the available choices before selecting {object}.",
    "choose": "Frame the options and show the choice of {object}.",
    "generate": "Show the request, then pause so viewers can review the output.",
    "create": "Show the starting point, then frame the completed example.",
    "review": "Slowly move through {object} so the details are readable.",
    "export": "Show the export step and hold on the result.",
    "compare": "Keep both examples in frame while comparing {object}.",
    "track": "Hold on the current reading for {object}.",
    "monitor": "Move the pointer to {object} and keep the value visible.",
}


def direct(core, feature, cue, seconds, product, first):
    phrase = feature.rstrip(".")
    key = phrase.casefold()
    if key in EXAMPLES:
        return compose(core, feature, cue, seconds, product, first)
    if key in FITNESS:
        before, after, shot = FITNESS[key]
        full = " ".join(part for part in (before, core, after) if part)
        voice = full if len(full.split()) <= int(seconds * 1.7) else core
        return voice, f"{cue}: {phrase}. {shot}"

    voice = core
    if first:
        intro = f"Welcome to {product}. {core}"
        if len(intro.split()) <= int(seconds * 1.7):
            voice = intro
    verb, _, target = phrase.partition(" ")
    shot = ACTION_SHOTS.get(verb.casefold())
    if shot and target:
        return voice, f"{cue}: {phrase}. {shot.format(object=target)}"
    return voice, CAMERA[cue].format(feature=phrase)
