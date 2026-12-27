"""Small, deterministic structural and semantic checks for H3 output.

No inference or silent rewriting is performed here. Findings are returned to
OBVPM Director's existing optional repair path; advisory findings are
distinguished from hard failures in the validation report.
"""
import re
from .action_fidelity import action_role_checks

SECTIONS = [
    "subject_definitions",
    "summary",
    "retention_analysis",
    "detailed_description",
    "overall_soundscape",
    "non_diegetic_music",
]
LABEL_RE = re.compile(r"<(Subject|Picture|Video|Audio)\s+(\d+)>")
DIALOGUE_RE = re.compile(r"<d>\s*\[([^\]]+)\]\s*(.*?)\s*</d>", re.I | re.S)
SPEAKER_RE = re.compile(r"\(S([1-9]\d*)\)")
SUBJECT_RE = re.compile(r"<Subject\s+(\d+)>")
SUMMARY_PREFIX_RE = re.compile(r"(?im)^summary:\s*\[([^\]\n]+)\]")


def _section_body(text, section):
    """Return one canonical section's body or an empty string."""
    m = re.search(r"(?im)^" + re.escape(section) + r":\s*", text)
    if not m:
        return ""
    next_heading = re.search(r"(?im)^(?:" + "|".join(SECTIONS) + r"):\s*", text[m.end():])
    return text[m.end():m.end() + next_heading.start()] if next_heading else text[m.end():]


class ValidationWarning(str):
    """Advisory finding, retaining the existing list-of-strings contract."""


def _reference_checks(text, required_picture_bindings):
    problems = []
    definitions = _section_body(text, "subject_definitions")
    detail = _section_body(text, "detailed_description")
    # Check the accepted source mapping, not merely whether some <Picture N>
    # appears somewhere in the prompt.
    for binding in required_picture_bindings or []:
        if not isinstance(binding, dict):
            continue
        try:
            picture = int(binding["picture"])
        except (KeyError, TypeError, ValueError):
            continue
        role = str(binding.get("role") or "unknown").casefold()
        subjects = []
        for raw_subject in binding.get("subjects") or []:
            try:
                subjects.append(int(raw_subject))
            except (TypeError, ValueError):
                continue
        picture_tag = f"<Picture {picture}>"
        if role == "character" and not subjects:
            problems.append(
                f"unresolved character reference: {picture_tag} has no accepted Subject binding; "
                "provide an explicit owner in reference_roles or re-analyze"
            )
        required_in_shot = binding.get("required_in_shot", True) is not False
        if subjects:
            for subject in subjects:
                definition = re.search(
                    rf"(?m)^\s*<Subject\s+{subject}>\s+is\s+([^\n]*)", definitions,
                    flags=re.I,
                )
                # Optional offscreen environments need not be explicitly defined.
                binding_correct = definition is not None and picture_tag in definition.group(0)
                if ((required_in_shot or definition is not None) and not binding_correct):
                    problems.append(
                        f"reference binding missing: <Subject {subject}> must cite {picture_tag} "
                        "in subject_definitions"
                    )
                if (role == "environment" and required_in_shot
                        and f"<Subject {subject}>" not in detail):
                    # Correctly defined environment, but its explicit shot citation
                    # is missing. Report the continuity risk without calling the
                    # prompt structurally invalid. Missing/wrong source bindings
                    # above and missing direct reference roles below remain errors.
                    if binding_correct:
                        problems.append(ValidationWarning(
                            f"environment <Subject {subject}> from {picture_tag} is defined "
                            "but not used in detailed_description"
                        ))
                    else:
                        problems.append(
                            f"environment <Subject {subject}> from {picture_tag} has an invalid or "
                            "missing definition and is not used in detailed_description"
                        )
        elif role in {"environment", "target_perspective", "end_keyframe"} and required_in_shot and picture_tag not in detail:
            problems.append(
                f"{role} reference missing: cite {picture_tag} in detailed_description "
                "to preserve its accepted picture role"
            )
    return problems


# Director compatibility: resolve a late speaker marker in a bounded local
# actor clause, not from the last Subject mention in the whole event lead.
# This is intentionally a small grammar, not unrestricted coreference.
_SPEECH_LOCAL_BOUNDARY = re.compile(r"[.!?;]\s+|\[Shot\s+\d+\]\s*", re.I)
_SPEECH_TIME_PREFIX = re.compile(
    r"^(?:(?:at|around|by|after|before)\s+\d+(?::\d+)?(?:\.\d+)?"
    r"\s*(?:seconds?|secs?|s)?\s*,\s*|"
    r"(?:then|finally|next|meanwhile|subsequently|moments later)\s*,?\s+)", re.I)
_SPEECH_OBJECT_PREP = re.compile(
    r"\b(?:to|toward|towards|at|with|for|of|about|from|beside|behind|near|"
    r"next\s+to|alongside|on|over|under|into|across|against|around|past)\s*$", re.I)
# Only unambiguous self-directed staging predicates. Expand from regression
# examples rather than inferring the speaker from arbitrary narrative prose.
_SPEECH_STAGE_START = re.compile(
    r"^(?:(?:slowly|slightly|gently|softly|quietly|briefly|warmly|calmly|"
    r"suddenly|subtly|carefully|playfully|tenderly|deliberately)\s+)*"
    r"(?:turns?|turned|looks?|looked|glances?|glanced|gazes?|gazed|"
    r"smiles?|smiled|grins?|grinned|nods?|nodded|leans?|leaned|"
    r"shifts?|shifted|sits?|sat|stands?|stood|opens?|opened|closes?|closed|"
    r"raises?|raised|lifts?|lifted|lowers?|lowered|takes?|took|"
    r"breathes?|breathed|inhales?|inhaled|exhales?|exhaled|"
    r"pauses?|paused|sighs?|sighed|laughs?|laughed|giggles?|giggled|"
    r"tilts?|tilted|blinks?|blinked|relaxes?|relaxed|settles?|settled|"
    r"gestures?|gestured|waves?|waved|reaches?|reached|steps?|stepped|"
    r"walks?|walked|moves?|moved|holds?|held|touches?|touched|"
    r"hugs?|hugged|embraces?|embraced|pats?|patted)\b", re.I)
_SPEECH_DIRECT_OBJECT = re.compile(
    r"\b(?:touches?|touched|hugs?|hugged|embraces?|embraced|pats?|patted)\s*$", re.I)
_SPEECH_STAGE_END = re.compile(r"(?:\b(?:and(?:\s+then)?|then)|,)\s*$", re.I)
_SPEECH_SUBORDINATE = re.compile(
    r"\b(?:who|whom|whose|which|while|when|where|because|unless|until|"
    r"although|whereas|if|that|as|before|after)\b|"
    r"\b(?:and|but|then)\s+(?:he|she|they|we|you|someone|another|the\s+(?:other|latter|former))\b", re.I)
_SPEECH_ADVERBS = re.compile(
    r"(?:\s*(?:softly|quietly|gently|warmly|calmly|firmly|slowly|hesitantly|"
    r"nervously|aloud|suddenly|clearly|loudly|tenderly|breathlessly|"
    r"playfully|cheerfully|sadly|angrily|sarcastically|briefly|finally)\s*)+", re.I)


def _grounded_dialogue_subject(lead, marker):
    """Return (grounded actor, explicit-adjacent actor), or (None, None).

    Never consult expected_speech to decide who actually speaks. Canonical
    adjacent markers retain their previous meaning; the late-marker path
    requires a local subject-led stage clause and an immediate vocal cue.
    The stricter explicit marker requirement for split quotations is unchanged.
    """
    from .vocal_cues import VOCAL_CUE
    before = lead[:marker.start()]
    local = _SPEECH_LOCAL_BOUNDARY.split(before)[-1].strip()
    adjacent = re.search(r"<Subject\s+(\d+)>\s*$", local)
    if adjacent:
        # An object of a preposition immediately before a marker is not a
        # safe grammatical actor. A repeated explicit subject after a new
        # sentence remains valid.
        if _SPEECH_OBJECT_PREP.search(local[:adjacent.start()]):
            return None, None
        source = int(adjacent.group(1))
        return source, source
    # A late marker must introduce the actual vocal action, not refer back
    # to an earlier speaker mentioned in unrelated prose.
    after = lead[marker.end():].lstrip()
    cue = VOCAL_CUE.search(after)
    if not cue or (cue.start() and not _SPEECH_ADVERBS.fullmatch(after[:cue.start()])):
        return None, None
    while True:
        prefix = _SPEECH_TIME_PREFIX.match(local)
        if not prefix:
            break
        local = local[prefix.end():].lstrip()
    actor = SUBJECT_RE.match(local)
    if not actor:
        return None, None
    source = int(actor.group(1))
    staging = local[actor.end():].strip()
    if _SPEECH_ADVERBS.fullmatch(staging):
        return source, None
    if not (_SPEECH_STAGE_START.match(staging) and _SPEECH_STAGE_END.search(staging)):
        return None, None
    if _SPEECH_SUBORDINATE.search(staging):
        return None, None
    # An intermediate coordinated clause must retain the actor. Do not
    # silently accept e.g. "and Jessica smiles and (S1) says".
    for conjunction in re.finditer(r"\b(?:and|but)\b", staging, re.I):
        remainder = staging[conjunction.end():].strip()
        if remainder and remainder.casefold() != "then" and not _SPEECH_STAGE_START.match(remainder):
            return None, None
    # Any further Subject must be an object, not a new or coordinated actor.
    for mention in SUBJECT_RE.finditer(staging):
        prefix = staging[:mention.start()]
        if not (_SPEECH_OBJECT_PREP.search(prefix) or _SPEECH_DIRECT_OBJECT.search(prefix)):
            return None, None
    return source, None


def _speech_checks(text, expected_speech=None, speaker_subject_map=None):
    problems = []
    detail = _section_body(text, "detailed_description")
    matches = list(DIALOGUE_RE.finditer(detail))
    raw_opens = len(re.findall(r"<d>", detail, flags=re.I))
    raw_closes = len(re.findall(r"</d>", detail, flags=re.I))
    if raw_opens != len(matches) or raw_closes != len(matches):
        problems.append("noncanonical or unbalanced dialogue: each vocal event needs <d>[Language] words</d>")

    source_to_speaker = {}
    speaker_to_source = {}
    first_seen_ids = []
    previous_end = 0
    event_subjects = []
    event_speaker_ids = []
    explicit_event_subjects = []
    for event_number, match in enumerate(matches, 1):
        # The speaker tag for this event must be present *after* the preceding
        # vocal event.  An ID used for event 1 cannot silently label event 2.
        lead = detail[previous_end:match.start()]
        marker = list(SPEAKER_RE.finditer(lead))
        event_subject = None
        speaker_id = None
        explicit_subject = None
        if not marker:
            problems.append(f"dialogue event {event_number} has no preceding (Sx) speaker ID")
        else:
            if len(marker) != 1:
                problems.append(f"dialogue event {event_number} has multiple preceding speaker IDs")
            mark = marker[-1]
            speaker_id = int(mark.group(1))
            if speaker_id not in first_seen_ids:
                first_seen_ids.append(speaker_id)
            event_subject, explicit_subject = _grounded_dialogue_subject(lead, mark)
            if event_subject is not None:
                source = event_subject
                previous = source_to_speaker.setdefault(source, speaker_id)
                if previous != speaker_id:
                    problems.append(
                        f"<Subject {source}> changes speaker ID from (S{previous}) to (S{speaker_id})"
                    )
                other = speaker_to_source.setdefault(speaker_id, source)
                if other != source:
                    problems.append(
                        f"(S{speaker_id}) is assigned to both <Subject {other}> and <Subject {source}>"
                    )
        event_subjects.append(event_subject)
        event_speaker_ids.append(speaker_id)
        explicit_event_subjects.append(explicit_subject)
        previous_end = match.end()
    if SPEAKER_RE.search(detail[previous_end:]):
        problems.append("speaker ID without a following canonical dialogue event")
    if first_seen_ids != list(range(1, len(first_seen_ids) + 1)):
        problems.append("speaker IDs must be assigned (S1), (S2), ... in first-vocal-event order")

    request = expected_speech if isinstance(expected_speech, dict) else {}
    if request.get("language_authority") == "user_direction" and request.get("language"):
        for i, match in enumerate(matches, 1):
            if match.group(1).strip().casefold() != str(request["language"]).strip().casefold():
                problems.append(f"dialogue event {i} uses language [{match.group(1)}], not user-authorized [{request['language']}]")
    if request.get("unresolved_dialogue_events"):
        problems.append("unresolved user dialogue speaker attribution for event(s): " + ", ".join(map(str, request["unresolved_dialogue_events"])))
    if request.get("unresolved_collective_speakers"):
        problems.append("unresolved collective dialogue attribution: " + ", ".join(request["unresolved_collective_speakers"]))
    if request.get("required") and str(request.get("mode", "")).casefold() in {"preserve", "invent"}:
        if not matches:
            problems.append("required speech has no canonical <d>[Language] ...</d> vocal events")
        if str(request.get("mode")).casefold() == "preserve":
            utterances = request.get("utterances") or []
            if not utterances:
                problems.append("required preserved dialogue has no authoritative utterances; cannot validate wording or speaker order")
            expected = []
            for entry in utterances:
                if isinstance(entry, str):
                    expected.append(entry.split(":", 1)[-1].strip() if ":" in entry else entry.strip())
                elif isinstance(entry, dict):
                    expected.append(str(entry.get("text") or entry.get("utterance") or "").strip())
            actual = [m.group(2).strip() for m in matches]
            # Align each original quotation to one or more adjacent tags. Never
            # merge separate user quotes or erase internal wording/punctuation.
            # Split events require the SAME grounded Subject, speaker ID and
            # language. Collective events retain their existing exact shape.
            from .speaker_ids import _speech_entry
            groups = []
            cursor = 0
            for i, words in enumerate(expected):
                start = cursor
                joined = ""
                while cursor < len(actual):
                    joined = (joined + " " + actual[cursor]) if cursor > start else actual[cursor]
                    cursor += 1
                    if joined == words:
                        break
                    if not words.startswith(joined + " ") or not actual[cursor-1]:
                        break
                if start == cursor or joined != words:
                    groups = None
                    break
                groups.append(range(start, cursor))
            if expected and (groups is None or cursor != len(actual)):
                problems.append("preserved dialogue differs from the user-supplied wording, order, or event count")
            elif groups is not None:
                for i, (entry, indices) in enumerate(zip(utterances, groups), 1):
                    name, _ = _speech_entry(entry)
                    expected_subject = (speaker_subject_map or {}).get(name.casefold())
                    shared = isinstance(entry, dict) and entry.get("shared_line") is not None
                    if len(indices) > 1:
                        ids = {event_speaker_ids[j] for j in indices}
                        subjects = {explicit_event_subjects[j] for j in indices}
                        languages = {matches[j].group(1).strip().casefold() for j in indices}
                        if (shared or request.get("authority") != "user_direction"
                                or expected_subject is None or subjects != {int(expected_subject)}
                                or None in ids or len(ids) != 1 or len(languages) != 1):
                            problems.append(f"dialogue quotation {i} split without consistent grounded speaker and language")
                    if request.get("authority") == "user_direction" and speaker_subject_map:
                        for j in indices:
                            actual_subject = event_subjects[j]
                            if shared and (expected_subject is None or actual_subject is None):
                                problems.append(f"shared dialogue event {j + 1} has no grounded individual speaker attribution")
                            elif expected_subject is not None and actual_subject is None:
                                problems.append(f"dialogue event {j + 1} has no grounded attribution to user-authorized speaker '{name}'")
                            if (expected_subject is not None and actual_subject is not None
                                    and int(expected_subject) != int(actual_subject)):
                                problems.append(
                                    f"dialogue event {j + 1} attributed to <Subject {actual_subject}> "
                                    f"but user-authorized speaker '{name}' is <Subject {expected_subject}>"
                                )
    return problems


def validate_h3_prompt(text: str, available_pictures, allowed_subjects=None,
                       pov_viewer_mode=False, visible_person_subject_count=None,
                       viewer_full_visibility=False, required_picture_bindings=None,
                       expected_speech=None, picture_roles=None, operation=None,
                       speaker_subject_map=None, required_actions=None):
    problems = []
    positions = []
    lower = text.lower()
    for sec in SECTIONS:
        needle = sec + ":"
        p = lower.find(needle)
        if p < 0:
            problems.append(f"missing section: {sec}")
        positions.append(p)

    present_positions = [p for p in positions if p >= 0]
    if present_positions and present_positions != sorted(present_positions):
        problems.append("sections are not in canonical order")

    available_pictures = set(int(x) for x in available_pictures)
    for kind, n_s in LABEL_RE.findall(text):
        if kind == "Picture":
            n = int(n_s)
            if n not in available_pictures:
                problems.append(f"references unavailable <Picture {n}>; connected slots are {sorted(available_pictures)}")

    used_subjects = sorted({int(n) for k, n in LABEL_RE.findall(text) if k == "Subject"})
    if "subject_definitions:" in lower and "summary:" in lower:
        definitions = _section_body(text, "subject_definitions")
        for n in used_subjects:
            if f"<Subject {n}>" not in definitions:
                problems.append(f"<Subject {n}> used but not defined in subject_definitions")

    if allowed_subjects is not None:
        allowed_subjects = {int(x) for x in allowed_subjects}
        for n in used_subjects:
            if n not in allowed_subjects:
                problems.append(
                    f"<Subject {n}> is not reference-backed for this run; POV/viewer roles must remain descriptive unless bound to an allowed reference Subject"
                )

    if pov_viewer_mode and not viewer_full_visibility and visible_person_subject_count == 1:
        plural_visual_patterns = [
            (r"\btwo\s+(?:visible\s+)?figures\b", "two figures"),
            (r"\bboth\s+(?:of\s+their\s+)?faces\b", "both faces"),
            (r"\btheir\s+faces\b", "their faces"),
            (r"\btwo\s+people\b", "two people"),
        ]
        for pattern, label in plural_visual_patterns:
            if re.search(pattern, text, flags=re.I):
                problems.append(
                    f"POV viewer was promoted to a second fully visible person via '{label}'; viewer body-part actions remain first-person/partial unless explicitly revealed"
                )
                break

    if SPEAKER_RE.search(text) and "<d>" not in text:
        problems.append("speaker IDs are present but no <d> dialogue tag was found")
    problems.extend(_speech_checks(text, expected_speech, speaker_subject_map))
    problems.extend(_reference_checks(text, required_picture_bindings))
    problems.extend(action_role_checks(_section_body(text, "detailed_description"), required_actions))

    roles = picture_roles or []
    has_concrete_keyframe = any(
        isinstance(item, dict) and item.get("role") == "end_keyframe"
        and item.get("picture") in available_pictures for item in roles
    )
    summary = SUMMARY_PREFIX_RE.search(text)
    if summary:
        types = {piece.strip().casefold() for piece in summary.group(1).split("+")}
        if "keyframe completion" in types and not has_concrete_keyframe:
            problems.append("task prefix 'keyframe completion' has no connected concrete keyframe picture")
        if str(operation or "new").casefold() in {"extend", "prepend", "bridge"} and "video continuation" not in types:
            problems.append("continuity operation requires 'video continuation' in summary task prefix")
    elif operation is not None:
        # A new, source-free text-to-video shot has no applicable reference /
        # continuation task type. Never label it fictitiously as reference
        # generation. Keep the existing requirement for reference/continuity.
        op = str(operation or "new").casefold()
        if available_pictures or op in {"extend", "prepend", "bridge"}:
            problems.append("summary must start with a canonical [task type] prefix")

    extras = re.findall(r"(?mi)^([a-z_ ]{3,40}):\s*$", text)
    extra_names = [x.strip().lower().replace(" ", "_") for x in extras if x.strip().lower().replace(" ", "_") not in SECTIONS]
    if extra_names:
        problems.append("noncanonical top-level section(s): " + ", ".join(sorted(set(extra_names))))
    return problems


def report(problems):
    if not problems:
        return "PASS — six-section structure, reference bindings and speaker checks passed."
    errors = [p for p in problems if not isinstance(p, ValidationWarning)]
    warnings = [p for p in problems if isinstance(p, ValidationWarning)]
    parts = []
    if errors:
        parts.append("FAIL\n- " + "\n- ".join(errors))
    if warnings:
        parts.append("WARNING\n- " + "\n- ".join(warnings))
    return "\n".join(parts)
