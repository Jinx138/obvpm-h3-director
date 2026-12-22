# H3-DIRECTOR-NONLEXICAL-DEV12D
# H3-DIRECTOR-CONTEXT-DEV09
# H3-DIRECTOR-CONTEXT-DEV08
# H3-DIRECTOR-CONTEXT-DEV06
import gc
from .audio_context import timeline_audio_context, append_audio_context
from .character_contract import unpack_prepared_context, prepared_brief, align_endpoint_reference_map, scene_guidance_prompt, retention_guidance_prompt, retention_mismatches
from .character_contract import (merge_character_inputs, character_brief, analyst_context, analyst_system as character_analyst_system, resolve_cast_subjects, complete_participating_cast, cast_allowed_subjects, composer_system as character_composer_system, validate_cast_definitions)
import json
import re

import numpy as np
from .vision_budget import PICTURE_MAX_PIXELS as VISION_MAX_PIXELS, BOUNDARY_MAX_PIXELS as BOUNDARY_VISION_MAX_PIXELS, normalize_vision_budget, normalize_vision_settings, deferred_vision_budget, resolve_profile, limit_vision_image as _limit_vision_image
from .continuity import (
    boundary_frame_index,
    narrative_boundary_frame_index,
    classify_pin_specs,
    decode_frame,
    extract_subject_contract,
    extract_scene_contract,
    recover_director_state,
    resolve_source_path,
)
from .prompt_skill import (
    SKILL_VERSION,
    REPAIR_SYSTEM,
    analysis_user_prompt,
    composer_user_prompt,
)
from .speaker_resolution import _delivery_speaker_subject
from .prompt_contracts import _delivery_speech_lines
from .validator import validate_h3_prompt, report, ValidationWarning
from .format_repair import normalize_reference_tokens
from .reference_contract_guard import reconcile_asset_slots, sanitize_actor_bindings
from .format_contract_repair import normalize_continuity_task_prefix, normalize_single_shot_retention
from .flavour_skills import (
    GENRES as FLAVOUR_GENRES, STYLES as FLAVOUR_STYLES,
    PERFORMANCE as FLAVOUR_PERFORMANCE,
    INTIMACY_TONES as FLAVOUR_INTIMACY_TONES,
    make_profile as make_flavour_profile,
    parse_profile as parse_flavour_profile,
    compose_system as compose_flavour_system,
    manifest as flavour_system_manifest,
    render_message, render_template,
)

# H3-DIRECTOR-FLAVOUR-DEV8
# H3-DIRECTOR-SKILL-ISOLATION-DEV9
from .speaker_ids import _named_subjects
from .vocal_events import normalize_nonlexical_speaker_ids
from .vocal_events import (normalize_vocal_events, normalize_detached_postfix_events,
                           normalize_authorized_terminal_punctuation)
from .dialogue_authority import authoritative_speech_request, enforce_user_dialogue, bind_collective_dialogue, normalize_shared_line_placeholder
from .action_fidelity import explicit_pin_roles
from .reference_roles import (
    make_reference_brief, resolve_reference_roles, enrich_context, status_summary,
)
from .reference_bindings import reconcile_subject_references, reconcile_endpoint_subjects, endpoint_scene_facts, endpoint_prompt_facts
from .contracts import (
    DIRECTOR_CONTEXT_SCHEMA,
    DIRECTOR_CONTEXT_SCHEMA_VERSION,
    ANALYSIS_SCHEMA,
    ANALYSIS_SCHEMA_VERSION,
    SHOT_STATE_SCHEMA,
    SHOT_STATE_SCHEMA_VERSION,
)



def _strip_fence(text):
    s = (text or "").strip()
    m = re.match(r"^```(?:json)?\s*(.*?)\s*```$", s, flags=re.I | re.S)
    return m.group(1).strip() if m else s


def _extract_json_tolerant(text):
    """Decode only the OUTERMOST JSON object, never an inner valid fragment.

    Mild model-friendly tolerance: optional code fence or plain introductory /
    trailing prose is accepted. A truncated root, concatenated objects, or
    malformed root always raises rather than silently treating asset_analysis[0]
    or subjects[0] as the complete analysis.
    """
    s = _strip_fence(text)
    start = s.find("{")
    if start < 0:
        raise ValueError("Analysis JSON has no root object")
    before = s[:start].strip()
    if any(ch in before for ch in "{}[]"):
        raise ValueError("Invalid text before the analysis JSON root")
    try:
        obj, end = json.JSONDecoder().raw_decode(s, start)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Incomplete or malformed top-level analysis JSON: {exc}") from exc
    if not isinstance(obj, dict):
        raise ValueError("Analysis JSON root must be an object")
    tail = s[end:].strip()
    # A small number of VLM backends occasionally append ONE additional
    # closing brace after a fully decoded JSON root. The parsed object is
    # already complete, so discard only that exact trailing token. Keep
    # rejecting multiple objects, truncated roots and all other structural
    # trailing data (including two or more redundant closing braces).
    if tail == "}":
        print(
            "[H3 Director] Analysis JSON normalized: "
            "removed one redundant trailing closing brace."
        )
        tail = ""
    if any(ch in tail for ch in "{}[]"):
        raise ValueError("Analysis JSON has trailing structured data; expected one complete object")
    return obj


def _assert_analysis_contract(obj):
    """Pass #1 always returns these root keys, even for an empty scene."""
    if not isinstance(obj, dict):
        raise ValueError("Analysis JSON root must be an object")
    for key, kind in (("asset_analysis", list), ("subjects", list), ("intent", dict)):
        if not isinstance(obj.get(key), kind):
            raise ValueError(f"Analysis JSON is missing the root '{key}' {kind.__name__}; "
                             "a nested object or truncated analysis cannot be composed")
    if "reference_strategy" in obj and not isinstance(obj["reference_strategy"], dict):
        raise ValueError("Analysis JSON root reference_strategy must be an object")
    return obj


def _required_picture_bindings(picture_roles, subjects, intent=None, direction=""):
    """Serialize source-image obligations using connected, accepted picture roles.

    Scene identities are retained, but close-up shots need not force a location
    reference into visible shot prose. Environment references may stay
    Picture-only; they must not become people merely to bind the image.
    """
    by_picture = {}
    for subject in subjects:
        try:
            sid = int(subject["subject"])
        except (KeyError, TypeError, ValueError):
            continue
        for picture in subject.get("source_pictures") or []:
            try:
                by_picture.setdefault(int(picture), []).append(sid)
            except (TypeError, ValueError):
                pass
    intent = intent if isinstance(intent, dict) else {}
    shot_scale = str(intent.get("shot_scale") or "").casefold().replace("-", "_").replace(" ", "_")
    tight_crop = shot_scale in {"close_up", "closeup", "tight_close_up", "extreme_close_up", "macro", "insert", "detail"}
    # Explicitly showing the location overrides the close-up default.
    force_location = bool(re.search(
        r"\b(?:show|include|reveal|establish|display)\b.{0,60}\b(?:room|location|environment|background)\b"
        r"|\b(?:room|location|environment|background)\b.{0,60}\b(?:visible|in frame|in shot)\b",
        direction or "", flags=re.I,
    ))
    # Scene knowledge is never dropped; this marks only the *shot-visible*
    # obligation. A close-up may use the established room for lighting without
    # explicitly citing a room image outside the visible frame.
    requirements = []
    for item in picture_roles:
        picture = int(item["picture"])
        role = str(item.get("role") or "unknown")
        subjects_for_picture = sorted(set(by_picture.get(picture, [])))
        if subjects_for_picture or role in {"character", "environment", "target_perspective", "end_keyframe"}:
            binding = {"picture": picture, "role": role, "subjects": subjects_for_picture}
            if role == "character" and not subjects_for_picture:
                binding["unresolved_subject"] = True
            if (role == "environment" and tight_crop and not force_location
                    and str(item.get("source") or "") not in {"user override", "user prompt"}):
                binding["required_in_shot"] = False
            requirements.append(binding)
    return requirements



def _cuda_memory_snapshot():
    """Best-effort CUDA memory snapshot for VRAM handoff diagnostics."""
    try:
        import torch
        if not torch.cuda.is_available():
            return {"cuda_available": False}
        free_b, total_b = torch.cuda.mem_get_info()
        return {
            "cuda_available": True,
            "free_gib": round(free_b / (1024 ** 3), 3),
            "total_gib": round(total_b / (1024 ** 3), 3),
            "torch_allocated_gib": round(torch.cuda.memory_allocated() / (1024 ** 3), 3),
            "torch_reserved_gib": round(torch.cuda.memory_reserved() / (1024 ** 3), 3),
        }
    except Exception as exc:
        return {"cuda_available": None, "error": str(exc)}


def _free_comfy_vram_for_external_llm():
    """Evict ComfyUI-managed models before an external/local GPU LLM runtime wakes.

    An external LLM runtime runs outside ComfyUI's model manager, so its CUDA allocations cannot
    trigger ComfyUI's normal memory-pressure eviction.  This explicit handoff uses
    ComfyUI's own unload/cache APIs immediately before the first LLM request.
    """
    before = _cuda_memory_snapshot()
    try:
        import comfy.model_management as mm
        mm.unload_all_models()
        gc.collect()
        mm.soft_empty_cache()
        after = _cuda_memory_snapshot()
        result = {
            "requested": True,
            "performed": True,
            "before": before,
            "after": after,
        }
        print(
            "[H3 Prompt Composer] ComfyUI→LLM VRAM handoff: "
            f"free {before.get('free_gib', '?')} GiB -> {after.get('free_gib', '?')} GiB"
        )
        return result
    except Exception as exc:
        after = _cuda_memory_snapshot()
        result = {
            "requested": True,
            "performed": False,
            "before": before,
            "after": after,
            "error": str(exc),
        }
        print(f"[H3 Prompt Composer] WARNING: VRAM handoff failed: {exc}")
        return result



def _pil_to_comfy_tensor(image):
    """Convert a PIL image to one ComfyUI IMAGE tensor [1,H,W,C]."""
    import torch
    arr = np.asarray(image.convert("RGB"), dtype=np.float32) / 255.0
    return torch.from_numpy(arr)[None, ...]


# Vision handoff ONLY: keep source IMAGE tensors untouched for OBVPM/H3.
# Numbered Pictures retain their established budget. Boundary previews convey
# seam geometry and cast presence, not native H3 reference detail.
def _normalize_hunting(value):
    """Interpret OBVPM wildcard Unbundle bool without treating 'False' as true."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)) and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        word = value.strip().casefold()
        if word in {"true", "1", "on", "yes"}:
            return True
        if word in {"false", "0", "off", "no"}:
            return False
    return None


def _normalize_hunt_count(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        count = int(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return count if count >= 0 and str(value).strip() in {str(count), f"{count}.0"} else None


def _context_load(raw):
    if isinstance(raw, dict):
        return raw
    try:
        obj = json.loads(str(raw or "{}"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


class H3DirectorFlavour:
    """Required production selection for both Director passes.

    Genre and directing style are independent, and the selected profile is
    frozen in the Director Context alongside Generate #1 analysis.
    """
    DESCRIPTION = "Select creative priorities for both Director passes. User direction and reference assignments remain authoritative."
    CATEGORY = "obvpm/director"
    FUNCTION = "render"
    RETURN_TYPES = ("DIRECTOR_FLAVOUR",)
    RETURN_NAMES = ("flavour_profile",)

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "genre": (list(FLAVOUR_GENRES), {
                "default": "auto", "tooltip":
                    "World/genre module: Auto, contemporary, science fiction or fantasy. "
                    "Independent of the directing style."
            }),
            "directing_style": (list(FLAVOUR_STYLES), {
                "default": "general", "tooltip":
                    "Selected directing skill. Only this style's analyst/composer modules "
                    "are loaded; style does not override user Direction."
            }),
            "performance": (list(FLAVOUR_PERFORMANCE), {
                "default": "adaptive", "tooltip":
                    "Adaptive uses scene-driven acting; restrained emphasizes economy; "
                    "expressive emphasizes readable, motivated facial and body reactions."
            }),
            "intimacy_tone": (list(FLAVOUR_INTIMACY_TONES), {
                "default": "adaptive", "tooltip":
                    "Applies only to adult_nsfw directing style: adaptive, tender, playful "
                    "or passionate. Not a substitute for the actual shot Direction."
            }),
            "flavour_notes": ("STRING", {
                "multiline": True, "default": "", "tooltip":
                    "Optional creative priorities for the chosen genre/style (max 2000 characters). "
                    "Subject, reference, dialogue and continuity contracts remain authoritative."
            }),
        }}

    def render(self, genre, directing_style, performance, intimacy_tone, flavour_notes):
        profile = make_flavour_profile(
            genre, directing_style, performance, intimacy_tone, flavour_notes
        )
        return (json.dumps(profile, ensure_ascii=False),)


class H3DirectorRequestBuilder:
    """Build the Director analysis request without owning the LLM runtime."""
    DESCRIPTION = "Legacy manual request builder. For role editing and RefMods, use Context Prepare and Context Request Builder."
    CATEGORY = "obvpm/director"
    FUNCTION = "build"
    RETURN_TYPES = ("STRING", "STRING", "IMAGE", "STRING", "STRING", "STRING")
    RETURN_NAMES = (
        "system",
        "prompt",
        "llm_images",
        "director_context",
        "current_direction",
        "continuity_info",
    )
    # llm_images is intentionally a real ComfyUI list so differently-sized
    # references can travel independently to multimodal LLM Generate nodes.
    OUTPUT_IS_LIST = (False, False, True, False, False, False)

    @classmethod
    def INPUT_TYPES(cls):
        # Native ComfyUI widgets render in required-field declaration order.
        # Keep duration LAST among widgets; unlike 0.6.2 its same-name FLOAT
        # socket is connectable. The JS extension positions that socket among
        # stable inputs, BEFORE the dynamic picture family.
        # reference_roles remains semantically optional (blank = Auto); it is
        # declared as a required UI widget solely to control its layout.
        return {
            "required": {
                "flavour_profile": ("DIRECTOR_FLAVOUR", {
                    "tooltip": "Connect flavour_profile from H3 Director Flavour (required). User Direction remains authoritative."
                }),
                "direction": ("STRING", {
                    "multiline": True,
                    "default": "the two talk about cars",
                    "tooltip": "Describe action, staging and camera in natural language. Quote exact dialogue. For existing audio say e.g. dance to the supplied music or use it as a cinematic soundtrack.",
                }),
                "reference_roles": ("STRING", {
                    "multiline": True, "default": "",
                    "tooltip": (
                        "Optional picture assignments, one per line: "
                        "'Picture 1: Alex (character)' or 'Picture 3: living room (location)'. "
                        "Leave blank for automatic matching."
                    ),
                }),
                "duration_seconds": ("FLOAT", {
                    "default": 5.2, "min": 1.0, "max": 15.0, "step": 0.1,
                    # Leave the widget editable and expose its standard FLOAT
                    # socket. The connected FLOAT overrides this widget;
                    # OBVPM `length` overrides both when connected.
                    "tooltip": (
                        "Shot duration in seconds (Vanilla H3): leave unconnected to edit this "
                        "FLOAT widget, or connect a FLOAT duration source. If OBVPM Unbundle "
                        "'length' is connected, its 24-fps frame count has priority over both."
                    ),
                }),
            },
            "optional": {
                # OBVPM 0.5.x Unbundle (obvpm) exposes each named bundle
                # field as a wildcard (*) even when its payload is typed.
                # Accept that transport type; classify_pin_specs still checks
                # the actual before/after/track entries after execution.
                "pin_specs": ("*", {
                    "tooltip": (
                        "Connect OBVPM Unbundle 'pin_specs' for Extend, Prepend or Bridge continuity. "
                        "Audio-track pins do not affect visual boundaries; relevant timeline audio metadata can ground both Director passes."
                    ),
                }),
                # Reserved, typed connection points. Intentionally ignored by
                # this version: no hidden inference, decoding, or track binding.
                "audio_in": ("AUDIO", {"tooltip": "Reserved for future direct audio analysis. This input is not read in v0.7.0; timeline audio metadata is handled separately through pin_specs."}),
                "video_in": ("VIDEO", {"tooltip": "Reserved for future direct video analysis. This input is not read in v0.7.0; visual continuity frames are obtained separately from timeline pins."}),
                # Fixed diagnostic/timing inputs are declared BEFORE the dynamic
                # pictures. This keeps their live socket positions stable when
                # picture_N inputs grow or shrink (including in subgraphs).
                # The required duration_seconds widget/socket is positioned
                # with this fixed family by request_builder_inputs.js.
                # OBVPM Timeline 0.5.2 Unbundle `length` is a wildcard field
                # with an INTEGER frame count at the timeline's fixed 24 fps.
                "length": ("*", {
                    "tooltip": (
                        "Connect OBVPM Timeline Unbundle 'length' (total frames at 24 fps). "
                        "Takes priority over both a connected duration_seconds FLOAT socket and "
                        "its editable widget. In standalone H3 workflows leave length unconnected."
                    ),
                }),
                # Advisory runtime signals; these values become available only
                # during execution, so they cannot gate browser queueing.
                "hunting": ("*", {"tooltip": (
                    "Optional OBVPM Timeline Unbundle 'hunting' status. Diagnostics only: "
                    "this input neither starts nor stops Seed Hunt."
                )}),
                "hunt_count": ("*", {"tooltip": (
                    "Optional OBVPM Timeline Unbundle 'hunt_count'. Records the requested hunt "
                    "count for diagnostics; does not schedule jobs."
                )}),
                **{f"picture_{i}": ("IMAGE", {
                    "tooltip": (
                        f"Optional visual reference Picture {i}; remains H3 <Picture {i}> even "
                        "when earlier Picture slots are disconnected. For Generate #1 only, "
                        "images larger than 1 megapixel are scaled down without cropping."
                    ),
                }) for i in range(1, 10)},
            },
        }

    @classmethod
    def VALIDATE_INPUTS(cls, input_types):
        # ComfyUI does not consistently validate wildcard source links to
        # custom datatypes. The wildcard is restricted to pin_specs; all other
        # sockets keep their ordinary declared frontend types. Runtime pin
        # classification remains unchanged (unsupported placements fail closed).
        return True

    @staticmethod
    def _load_endpoint(spec, role, llm_images, numbered_picture_count):
        """Decode the technical seam preview and, if different, the intended cut."""
        if spec is None:
            return None, None

        summary = {
            "role": role,
            "place": str(spec.get("place") or ""),
            "take_from": str(spec.get("take_from") or ""),
            "source_path": "",
            "requested_boundary_frame": None,
            "decoded_boundary_frame": None,
            "llm_image_position": None,
            "frame_found": False,
            "narrative_requested_frame": None,
            "narrative_decoded_frame": None,
            "narrative_llm_image_position": None,
            "narrative_frame_found": False,
            "narrative_offset_frames": None,
            "timeline_cut_stamped": "tl_cut" in spec,
            "timeline_cut": spec.get("tl_cut"),
            "technical_preview_kind": "pin_preview",
            "prompt_found": False,
            "analysis_found": False,
            "direction_found": False,
            "director_state_source": "",
            "subject_contract_found": False,
            "warnings": [],
        }
        state = {
            "role": role,
            "direction": "",
            "h3_prompt": "",
            "analysis": "",
            "subject_contract": [],
            "scene_contract": {},
        }

        source_path = None
        try:
            source_path = resolve_source_path(spec)
            summary["source_path"] = source_path
            wanted = boundary_frame_index(spec, role=role)
            summary["requested_boundary_frame"] = wanted
            frame, decoded = decode_frame(source_path, wanted)
            llm_images.append(_pil_to_comfy_tensor(frame))
            summary["decoded_boundary_frame"] = decoded
            summary["llm_image_position"] = len(llm_images)  # one-based human-facing position
            summary["frame_found"] = True
            if wanted >= 0 and decoded != wanted:
                summary["warnings"].append(f"{role} pin preview decoded frame {decoded}, requested {wanted}")
        except Exception as exc:
            summary["warnings"].append(f"{role} boundary frame unavailable: {exc}")

        # Do not replace the existing physical preview: the native sampler
        # still uses its own pin resolution. Add a second Director-only image
        # only when the original cut can be located in the same delivered file.
        narrative = narrative_boundary_frame_index(spec, role)
        summary["narrative_requested_frame"] = narrative
        if narrative is not None and source_path:
            try:
                if summary["frame_found"] and summary["decoded_boundary_frame"] == narrative:
                    narrative_decoded = narrative
                    position = summary["llm_image_position"]
                else:
                    narrative_image, narrative_decoded = decode_frame(source_path, narrative)
                    if narrative_decoded != narrative:
                        raise ValueError(f"decoded {narrative_decoded}, expected {narrative}")
                    llm_images.append(_pil_to_comfy_tensor(narrative_image))
                    position = len(llm_images)
                summary["narrative_decoded_frame"] = narrative_decoded
                summary["narrative_llm_image_position"] = position
                summary["narrative_frame_found"] = True
                if summary["frame_found"] and summary["requested_boundary_frame"] == summary["decoded_boundary_frame"]:
                    summary["narrative_offset_frames"] = narrative - summary["decoded_boundary_frame"]
            except Exception as exc:
                summary["warnings"].append(f"{role} narrative boundary unavailable: {exc}")
        elif "tl_cut" in spec:
            summary["warnings"].append(f"{role} narrative cut not resolved in the same delivered source")
        if source_path:
            prior = recover_director_state(source_path)
            state["direction"] = prior.get("direction") or ""
            state["h3_prompt"] = prior.get("h3_prompt") or ""
            state["analysis"] = prior.get("analysis") or ""
            state["subject_contract"] = extract_subject_contract(state["h3_prompt"])
            state["scene_contract"] = extract_scene_contract(
                state["analysis"], state["subject_contract"]
            )
            summary["prompt_found"] = bool(state["h3_prompt"])
            summary["analysis_found"] = bool(state["analysis"])
            summary["direction_found"] = bool(state["direction"])
            summary["director_state_source"] = prior.get("source") or ""
            summary["subject_contract_found"] = bool(state["subject_contract"])
            if not state["h3_prompt"]:
                summary["warnings"].append(
                    f"materialized H3 prompt not found for {role} endpoint"
                )

        if summary["frame_found"]:
            ordinal = int(summary["llm_image_position"])
            summary["director_note"] = render_message(
                "shared", "start_frame_note" if role == "start" else "target_frame_note",
                ordinal=ordinal, picture_count=numbered_picture_count,
            )
        else:
            summary["director_note"] = render_message(
                "shared", "missing_frame_note", role=role.capitalize(),
            )

        if summary["narrative_frame_found"]:
            ordinal = summary["narrative_llm_image_position"]
            if ordinal == summary["llm_image_position"]:
                summary["director_note"] += " " + render_message("shared", "same_narrative_frame_note", role=role.upper(), frame=narrative)
            else:
                summary["director_note"] += " " + render_message(
                    "shared", "narrative_frame_note", ordinal=ordinal, role=role.upper(), frame=narrative)
                offset = summary["narrative_offset_frames"]
                if offset is not None:
                    summary["director_note"] += " " + render_message(
                        "shared", "boundary_offset_note", role=role.upper(),
                        technical=summary["decoded_boundary_frame"], narrative=narrative,
                        offset=offset)
        elif summary["timeline_cut_stamped"]:
            summary["director_note"] += " " + render_message("shared", "missing_narrative_frame_note", role=role.upper())
        try:
            free = max(0, int(spec.get("mask_free_head", 0) or 0))
        except (ValueError, TypeError):
            free = 0
        summary["mask_free_head"] = free
        if free and spec.get("mode") in ("masked", "both"):
            summary["director_note"] += " " + render_message("shared", "mask_overlap_note", role=role.upper(), frames=free)
        return summary, state

    def build(self, direction, duration_seconds, flavour_profile, pin_specs=None,
              picture_1=None, picture_2=None, picture_3=None, picture_4=None,
              reference_roles="", audio_in=None, video_in=None,
              picture_5=None, picture_6=None, picture_7=None, picture_8=None,
              picture_9=None, total_frames=None, length=None,
              hunting=None, hunt_count=None, _prepared_context=None):
        flavour = parse_flavour_profile(flavour_profile)
        # Numbered images stay one-based, matching H3 <Picture N> grammar.
        # Noncontiguous older workflows remain valid: never renumber pictures.
        indexed = [
            (1, picture_1), (2, picture_2), (3, picture_3),
            (4, picture_4), (5, picture_5), (6, picture_6),
            (7, picture_7), (8, picture_8), (9, picture_9),
        ]
        connected = [(slot, pic) for slot, pic in indexed if pic is not None]
        director_characters = []
        reference_map = []
        if _prepared_context is not None:
            connected, director_characters, reference_map = unpack_prepared_context(_prepared_context)
        # Guard logical Picture slots, not the general-purpose vision scaler.
        for slot, image in connected:
            shape = getattr(image, "shape", ())
            if len(shape) == 4 and int(shape[0]) != 1:
                raise ValueError(f"Picture {slot}: expected one image, not a batch of {shape[0]} frames. Select one frame or make a composite image before connecting it.")
        picture_slots = [slot for slot, _ in connected]
        llm_images = [pic for _, pic in connected]

        classified = classify_pin_specs(pin_specs)
        operation = str(classified.get("operation") or "new")
        hunt_active = _normalize_hunting(hunting)
        hunt_runs = _normalize_hunt_count(hunt_count)
        continuity = {
            "prompt_policy_version": SKILL_VERSION,
            "operation": operation,
            "pin_count": int(classified.get("pin_count") or 0),
            "audio_track_count": int(classified.get("audio_track_count") or 0),
            "start_endpoint": None,
            "target_endpoint": None,
            "warnings": list(classified.get("warnings") or []),
        }
        if hunt_active is not None:
            continuity["hunting"] = hunt_active
        if hunt_runs is not None:
            continuity["hunt_count"] = hunt_runs
        if hunt_active is True:
            continuity["warnings"].append(
                "OBVPM Seed Hunt is ACTIVE: a full workflow Run may start several "
                "H3 video jobs. Use Shot Editor DIRECT to queue only the Director branch."
            )

        start_summary, start_state = self._load_endpoint(
            classified.get("start_spec"), "start", llm_images, len(connected)
        )
        target_summary, target_state = self._load_endpoint(
            classified.get("target_spec"), "target", llm_images, len(connected)
        )
        if _prepared_context is not None:
            for summary, state in ((start_summary, start_state), (target_summary, target_state)):
                notice = align_endpoint_reference_map(state, reference_map)
                if summary and notice:
                    summary.setdefault("warnings", []).append(notice)
        continuity["start_endpoint"] = start_summary
        continuity["target_endpoint"] = target_summary
        for endpoint in (start_summary, target_summary):
            if endpoint:
                continuity["warnings"].extend(endpoint.get("warnings") or [])

        # Scale only the outgoing vision list; no transformations are applied to
        # the user's original numbered IMAGE nodes or H3 generation inputs.
        vision_sizing = list(_prepared_context.get("vision_sizing", [])) if _prepared_context is not None else []
        settings = normalize_vision_settings(_prepared_context.get("vision_budget") if _prepared_context is not None else None)
        deferred = deferred_vision_budget(settings)
        profile_info = None
        if deferred:
            budget, profile_info = resolve_profile(settings, len(llm_images))
            vision_sizing = []
            print("[H3 Director] Vision Budget: " + profile_info['profile'] + " / " + profile_info['quality']
                  + f" | {len(llm_images)} image(s) | {budget['picture_max_pixels']} / {budget['boundary_max_pixels']} px | "
                  + profile_info['reason'])
        else:
            budget = settings
        reduced_images = []
        endpoint_labels = {}
        for role, ep in (("start", start_summary), ("target", target_summary)):
            if not ep:
                continue
            if ep.get("llm_image_position"):
                endpoint_labels[ep["llm_image_position"]] = role + "_boundary"
            if ep.get("narrative_llm_image_position") and ep["narrative_llm_image_position"] != ep.get("llm_image_position"):
                endpoint_labels[ep["narrative_llm_image_position"]] = role + "_narrative_boundary"
        for index, image in enumerate(llm_images):
            if _prepared_context is not None and not deferred and index < len(picture_slots):
                reduced_images.append(image)
                continue
            is_picture = index < len(picture_slots)
            cap = budget["picture_max_pixels"] if is_picture else budget["boundary_max_pixels"]
            reduced, dimensions = _limit_vision_image(image, max_pixels=cap)
            reduced_images.append(reduced)
            if dimensions is not None:
                label = (f"picture_{picture_slots[index]}" if is_picture
                         else endpoint_labels.get(index + 1, "continuity_boundary"))
                vision_sizing.append({"source": label, **dimensions})
        llm_images = reduced_images
        continuity["vision_input_scaling"] = {
            "max_pixels_per_image": budget["picture_max_pixels"],
            "max_pixels_per_boundary_image": budget["boundary_max_pixels"],
            "images": vision_sizing,
            **({"profile": profile_info} if profile_info is not None else {}),
        }

        # Internal continuity state retains the materialized endpoint data for provenance.
        # prompt_skill sanitizes the LLM-facing view so temporal prompt/analysis prose
        # cannot leak into continuation choreography.
        continuity_states = {
            "start": start_state or {},
            "target": target_state or {},
        }
        continuity_note_parts = []
        if start_summary:
            continuity_note_parts.append(start_summary.get("director_note") or "")
        if target_summary:
            continuity_note_parts.append(target_summary.get("director_note") or "")
        continuity_note = "\n".join(x for x in continuity_note_parts if x)

        # Browser-side history stores exactly the executed text pair inside
        # the owning Request Builder's workflow JSON (not in browser storage).
        history_pair = {
            "direction": str(direction or ""),
            "reference_roles": str(reference_roles or ""),
        }
        direction = history_pair["direction"].strip()
        # `total_frames` is a deprecated API alias used by the UI4 testbuild.
        # UI5 displays/serializes the OBVPM field name `length` directly.
        supplied_length = length if length is not None else total_frames
        if supplied_length is None:
            requested_duration = float(duration_seconds)
            duration_source = "duration_seconds"
            duration_frames = None
        else:
            # Timeline frame counts are already snapped to the H3 run grid.
            # Do not round to 17k+5 or to the audio mask grid a second time.
            # In OBVPM Timeline 0.5.2, the timeline FPS is fixed at 24.
            import math
            try:
                numeric_frames = float(supplied_length)
                if (not math.isfinite(numeric_frames)
                        or numeric_frames <= 0
                        or not numeric_frames.is_integer()):
                    raise ValueError("frame count must be a positive integer")
                duration_frames = int(numeric_frames)
            except (TypeError, ValueError, OverflowError) as exc:
                raise ValueError(
                    f"OBVPM `length` expects a positive integer frame count, "
                    f"got {supplied_length!r}"
                ) from exc
            requested_duration = duration_frames / 24.0
            duration_source = "timeline_length_frames"
        reference_brief = make_reference_brief(direction, reference_roles, picture_slots)
        if _prepared_context is not None:
            reference_brief = prepared_brief(reference_brief, director_characters, reference_map)
        analysis_prompt = analysis_user_prompt(
            direction,
            requested_duration,
            picture_slots,
            operation=operation,
            continuity_context=continuity_states,
            continuity_note=continuity_note,
            reference_brief=reference_brief,
        )

        if _prepared_context is not None:
            analysis_prompt = retention_guidance_prompt(scene_guidance_prompt(analyst_context(analysis_prompt, director_characters), reference_brief), reference_brief)
            continuity["warnings"].extend(_prepared_context.get("warnings", []))
        audio_context = timeline_audio_context(pin_specs, duration_frames)
        analysis_prompt = append_audio_context(analysis_prompt, audio_context)
        context = {
            "director_flavour": flavour,
            "schema": DIRECTOR_CONTEXT_SCHEMA,
            "schema_version": DIRECTOR_CONTEXT_SCHEMA_VERSION,
            "prompt_policy_version": SKILL_VERSION,
            "direction": direction,
            "authoritative_dialogue": authoritative_speech_request(direction),
            "duration_seconds": requested_duration,
            "picture_slots": picture_slots,
            "reference_roles": reference_brief,
            "operation": operation,
            "continuity_states": continuity_states,
            "continuity_note": continuity_note,
            "continuity": continuity,
        }
        if _prepared_context is not None:
            context["director_characters"] = director_characters
            context["reference_map"] = reference_map
        if duration_frames is not None:
            context["duration_source"] = duration_source
            context["duration_frames"] = duration_frames
        if audio_context is not None:
            context["audio_context"] = audio_context
        context["director_skill_manifests"] = {
            "analyst": flavour_system_manifest(flavour, "analyst", operation=operation),
            "composer": flavour_system_manifest(flavour, "composer", operation=operation),
        }
        context_json = json.dumps(context, ensure_ascii=False, indent=2)
        continuity_info = json.dumps(continuity, ensure_ascii=False, indent=2)
        analyst_system = compose_flavour_system(flavour, "analyst", operation=operation)
        if _prepared_context is not None:
            analyst_system = character_analyst_system(analyst_system, director_characters)
        print("[H3 Director] Analyst system: "
              f"{len(analyst_system)} chars | "
              f"{len(analyst_system.split())} words | "
              f"{flavour['genre']} + {flavour['directing_style']}")
        return {
            "ui": {
                "director_request_history": [
                    json.dumps(history_pair, ensure_ascii=False)
                ],
            },
            "result": (
                analyst_system,
                analysis_prompt,
                llm_images,
                context_json,
                direction,
                continuity_info,
            ),
        }



class H3DirectorContextRequestBuilder(H3DirectorRequestBuilder):
    """Fixed-socket request builder for the prepared reference context."""
    DESCRIPTION = "Build a Director request from prepared references and manual shot timing. Works without OBVPM; optional timeline fields can supply continuity and audio metadata."
    @classmethod
    def INPUT_TYPES(cls):
        spec = H3DirectorRequestBuilder.INPUT_TYPES()
        req = spec["required"]
        req["reference_context"] = ("H3_DIRECTOR_REFERENCE_CONTEXT", {"tooltip": "Connect reference_context from Context Prepare. Its Reference Map defines the native Picture labels. Use identical source pictures and RefMods in native H3; the Director only prepares semantic context."})
        spec["required"] = {"flavour_profile": req.pop("flavour_profile"), "reference_context": req.pop("reference_context"), **req}
        spec["optional"] = {k:v for k,v in spec["optional"].items() if not k.startswith("picture_")}
        return spec

    def build(self, direction, duration_seconds, flavour_profile, reference_context,
              pin_specs=None, reference_roles="", audio_in=None, video_in=None,
              total_frames=None, length=None, hunting=None, hunt_count=None):
        if reference_context is None:
            raise ValueError("Connect H3 Director Context Prepare to reference_context.")
        result = super().build(direction, duration_seconds, flavour_profile,
            pin_specs=pin_specs, reference_roles=reference_roles, audio_in=audio_in,
            video_in=video_in, total_frames=total_frames, length=length,
            hunting=hunting, hunt_count=hunt_count, _prepared_context=reference_context)
        if isinstance(result, dict):
            outputs = result.get("result") or ()
            if len(outputs) >= 4:
                try:
                    timing = json.loads(outputs[3])
                    if timing.get("duration_frames") is not None:
                        label = f'{timing["duration_seconds"]:.3f} s | {timing["duration_frames"]} frames @ 24 fps'
                    else:
                        label = f'{timing["duration_seconds"]:.3f} s | manual duration'
                    result.setdefault("ui", {})["director_effective_duration"] = [label]
                except (ValueError, TypeError, KeyError, AttributeError):
                    pass
        return result

class H3DirectorContextRequestBuilderVanilla(H3DirectorContextRequestBuilder):
    """Standalone compact builder. Old class retains its exact socket layout."""
    DESCRIPTION = "Build a standalone H3 request from prepared references and manual shot duration. Audio/video inputs are reserved for future analysis."
    @classmethod
    def INPUT_TYPES(cls):
        spec = super().INPUT_TYPES()
        spec["required"].pop("reference_roles")
        spec["required"]["duration_seconds"] = ("FLOAT", {"default": 5.2, "min": 1.0, "max": 15.0, "step": 0.1, "tooltip": "Shot duration in seconds. Edit here or connect a FLOAT duration source."})
        spec["optional"] = {k:v for k,v in spec["optional"].items() if k in ("audio_in", "video_in")}
        return spec

    def build(self, direction, duration_seconds, flavour_profile, reference_context, audio_in=None, video_in=None):
        return super().build(direction, duration_seconds, flavour_profile, reference_context, audio_in=audio_in, video_in=video_in)


class H3DirectorContextRequestBuilderBundle(H3DirectorContextRequestBuilder):
    """Fixed compact OBVPM timeline bundle input; same six outputs as the manual builder."""
    DESCRIPTION = "Connect Get_h3_timeline_outputs directly (no Unbundle required). Timeline duration, visual continuity and relevant audio metadata are read automatically. No acoustic analysis."
    @classmethod
    def INPUT_TYPES(cls):
        spec = super().INPUT_TYPES()
        req = spec["required"]
        req.pop("duration_seconds")
        req.pop("reference_roles")
        spec["required"] = {"flavour_profile": req.pop("flavour_profile"),
            "reference_context": req.pop("reference_context"),
            "timeline_bundle": ("OBVPM_BUNDLE", {"tooltip": "Connect Get_h3_timeline_outputs. Reads length (24 fps), pin_specs (continuity and relevant audio metadata), hunting and hunt_count. Audio contents are not analyzed; native queue and conditioning remain owned by OBVPM."}), **req}
        spec["optional"] = {k:v for k,v in spec["optional"].items() if k in ("audio_in", "video_in")}
        spec.setdefault("hidden", {})["queued_prompt"] = "PROMPT"
        return spec

    def build(self, direction, flavour_profile, reference_context, timeline_bundle,
              reference_roles="", audio_in=None, video_in=None, queued_prompt=None):
        if not isinstance(timeline_bundle, dict):
            raise ValueError("Connect the OBVPM h3_timeline_outputs bundle (named dictionary).")
        if "length" not in timeline_bundle or timeline_bundle["length"] is None:
            raise ValueError("Timeline bundle is missing length (24-fps frame count).")
        if "pin_specs" not in timeline_bundle:
            raise ValueError("Timeline bundle is missing pin_specs; continuity cannot be determined safely.")
        result = super().build(direction, 5.2, flavour_profile, reference_context,
            pin_specs=timeline_bundle["pin_specs"], reference_roles="",
            audio_in=audio_in, video_in=video_in, length=timeline_bundle["length"],
            hunting=timeline_bundle.get("hunting"), hunt_count=timeline_bundle.get("hunt_count"))
        # The submitted graph contains the project pointer even if the user
        # switches projects while this job is in flight. Missing proof never
        # falls back to the currently visible project.
        from .project_history import record_execution
        history = result.get("ui", {}).get("director_request_history", [])
        if history:
            record = record_execution(queued_prompt, json.loads(history[0]))
            result["ui"]["director_project_history"] = [json.dumps(record)]
        return result



class H3DirectorVRAMHandoff:
    """Optional visible ComfyUI -> external/local LLM VRAM handoff barrier."""
    DESCRIPTION = "Free ComfyUI-managed VRAM before local LLM inference. Passes system and prompt through unchanged."
    CATEGORY = "obvpm/director"
    FUNCTION = "handoff"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("system", "prompt", "diagnostics")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "system": ("STRING", {"forceInput": True, "tooltip": "System instructions from Request Builder; passed through unchanged."}),
                "prompt": ("STRING", {"forceInput": True, "tooltip": "Analysis request from Request Builder; passed through unchanged."}),
                "enabled": ("BOOLEAN", {
                    "default": True,
                    "tooltip": "When enabled, unload ComfyUI-managed models and clear CUDA cache before the external LLM runs.",
                }),
            }
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def handoff(self, system, prompt, enabled=True):
        if bool(enabled):
            info = _free_comfy_vram_for_external_llm()
        else:
            info = {
                "requested": False,
                "performed": False,
                "before": _cuda_memory_snapshot(),
                "after": _cuda_memory_snapshot(),
            }
        return (str(system or ""), str(prompt or ""), json.dumps(info, ensure_ascii=False, indent=2))


class H3DirectorVRAMCleanup:
    """Optional local cleanup barrier before the Analyst request is built."""
    CATEGORY = "obvpm/director"
    FUNCTION = "cleanup"
    RETURN_TYPES = ("H3_DIRECTOR_REFERENCE_CONTEXT",)
    RETURN_NAMES = ("reference_context",)
    DESCRIPTION = ("Release ComfyUI-managed models and cache before the local Analyst request "
                   "and its Adaptive Vision Budget check. Passes the reference context unchanged. "
                   "Disable for separate GPUs or remote backends.")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "reference_context": ("H3_DIRECTOR_REFERENCE_CONTEXT",),
            "enabled": ("BOOLEAN", {"default": True, "tooltip": "Unload ComfyUI-managed models and clear cache before local analysis. OFF passes the reference context unchanged."}),
        }, "optional": {
            "url": ("STRING", {"forceInput": True, "tooltip": "Optional Analyst Ollama URL. Non-loopback endpoints skip local cleanup."}),
        }}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def cleanup(self, reference_context, enabled=True, url=None):
        from .vision_profiles import loopback
        settings = normalize_vision_settings(reference_context.get("vision_budget"))
        environment = settings.get("environment")
        remote = environment in ("Ollama Remote", "Remote / Custom")
        actual_url = url if url is not None else settings.get("url")
        if actual_url and not loopback(actual_url):
            remote = True
        if enabled and not remote:
            _free_comfy_vram_for_external_llm()
        return (reference_context,)


class H3DirectorAnalysisSnapshot:
    """Persist Pass #1 and its exact Director context independently of Pass #2.

    Both upstream inputs are LAZY. Once materialized, neither Request Builder,
    VRAM Handoff nor LLM #1 is requested through this node. Re-composition still
    works because the downstream Analysis -> Compose node receives the frozen
    response and the frozen context as ordinary STRING outputs.

    Unlike a second OUTPUT_NODE, this node runs only if a downstream consumer
    actually requests it. That preserves the existing Shot Editor freeze barrier.
    """
    DESCRIPTION = "Capture Pass #1 analysis together with its exact context. Materialized ON reuses the saved pair for composition."
    CATEGORY = "obvpm/director"
    FUNCTION = "snapshot"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("raw_analysis", "director_context", "snapshot_status")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "raw_analysis": ("STRING", {"forceInput": True, "multiline": True, "lazy": True, "tooltip": "Connect Generate #1 response. Evaluated only when this snapshot is not materialized."}),
                "director_context": ("STRING", {"forceInput": True, "multiline": True, "lazy": True, "tooltip": "Connect Request Builder director_context. Captured together with the analysis."}),
                "materialized": ("BOOLEAN", {
                    "default": False,
                    "tooltip": (
                        "OFF: run Generate #1 on DIRECT if the Shot Editor is also OFF. "
                        "ON: reuse the saved analysis for Recompose. The Shot Editor gate is independent."
                    ),
                }),
                "snapshot_raw_analysis": ("STRING", {
                    "multiline": True, "default": "",
                    "tooltip": "Saved Generate #1 analysis JSON. Paired with the saved context; open both gates to refresh after changing direction, references or audio." ,
                }),
                "snapshot_director_context": ("STRING", {
                    "multiline": True, "default": "",
                    "tooltip": (
                        "Saved Director context paired with this analysis. "
                        "Reused for Pass #2 while the snapshot is materialized."
                    ),
                }),
            }
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        # Re-evaluate the lazy gate when toggled or edited; an unfrozen upstream
        # change cannot be mistaken for a still-valid frozen snapshot.
        return float("nan")

    @classmethod
    def check_lazy_status(cls, materialized=False, raw_analysis=None,
                          director_context=None, **kwargs):
        if bool(materialized):
            return []
        needed = []
        if raw_analysis is None:
            needed.append("raw_analysis")
        if director_context is None:
            needed.append("director_context")
        return needed

    def snapshot(self, materialized=False, snapshot_raw_analysis="",
                 snapshot_director_context="", raw_analysis=None,
                 director_context=None):
        if bool(materialized):
            analysis = str(snapshot_raw_analysis or "")
            context = str(snapshot_director_context or "")
            if not analysis.strip() or not context.strip():
                raise ValueError(
                    "Analysis Snapshot is frozen but has empty stored analysis/context. "
                    "Turn materialized OFF and execute once to capture Pass #1."
                )
            # Users can edit the stored text. Validate it again at the lazy gate
            # so a malformed frozen snapshot cannot silently poison Pass #2.
            try:
                _assert_analysis_contract(_extract_json_tolerant(analysis))
            except Exception as exc:
                raise ValueError(f"Frozen Analysis Snapshot contains invalid JSON: {exc}") from exc
            return (analysis, context, "FROZEN — Pass #1 bypassed")

        analysis = str(raw_analysis or "").strip()
        context = str(director_context or "").strip()
        if not analysis or not context:
            raise ValueError(
                "Analysis Snapshot requires both Generate #1.response and "
                "Request Builder.director_context when materialized is OFF."
            )
        # Parse immediately, before snapshot capture: never freeze malformed
        # Pass #1 text that would necessarily fail in Analysis -> Compose.
        try:
            parsed = _assert_analysis_contract(_extract_json_tolerant(analysis))
        except Exception as exc:
            raise ValueError(
                "Analysis Snapshot did not materialize because Pass #1 JSON "
                f"is invalid: {exc}"
            ) from exc
        if not _context_load(context):
            raise ValueError("Analysis Snapshot did not materialize: invalid Director Context JSON.")
        context = enrich_context(json.dumps(parsed, ensure_ascii=False), context)

        payload = {
            "materialized": True,
            "snapshot_raw_analysis": analysis,
            "snapshot_director_context": context,
        }
        print(
            "[H3 Director Analysis Snapshot] captured Pass #1: "
            f"analysis={len(analysis)} chars, context={len(context)} chars"
        )
        return {
            "ui": {"director_analysis_snapshot": [json.dumps(payload, ensure_ascii=False)]},
            "result": (analysis, context, "CAPTURED — awaiting UI materialization"),
        }


class H3DirectorContextReset:
    """Optional frontend-only project-template reset control.

    The button in web/director_state.js clears Director materialized widgets in
    the currently open workflow. Backend execution is intentionally a no-op;
    no input connections, generation dependencies, or OBVPM timeline mutation.
    The same action is available directly on Analysis Snapshot / Shot Editor.
    """
    DESCRIPTION = "Clear saved Director state in the open workflow using the reset button. Does not delete timeline clips."
    CATEGORY = "obvpm/director"
    FUNCTION = "noop"
    RETURN_TYPES = ()

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {}}

    def noop(self):
        return ()


class H3DirectorAnalysisCompose:
    """Normalize the analysis response and build the final H3 composition request."""
    DESCRIPTION = "Normalize the captured analysis and build the text request for Generate #2. Uses the same saved context as Pass #1."
    CATEGORY = "obvpm/director"
    FUNCTION = "compose_request"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = (
        "system",
        "prompt",
        "analysis_json",
        "director_context",
        "analysis_status",
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "raw_analysis": ("STRING", {"forceInput": True, "multiline": True, "tooltip": "Connect the raw_analysis output of Analysis Snapshot."}),
                "director_context": ("STRING", {"forceInput": True, "multiline": True, "tooltip": "Connect the matching director_context output of Analysis Snapshot; do not substitute a newer context."}),
            }
        }

    def compose_request(self, raw_analysis, director_context):
        ctx = _context_load(director_context)
        ctx["authoritative_dialogue"] = authoritative_speech_request(str(ctx.get("direction", "")))
        picture_slots = list(ctx.get("picture_slots") or [])
        status = "PASS"
        try:
            analysis_obj = _assert_analysis_contract(_extract_json_tolerant(raw_analysis))
        except Exception as exc:
            raise ValueError(
                "H3 Director Pass #1 returned malformed analysis JSON. "
                "Pass #2 is text-only and will not run from a fabricated fallback analysis. "
                "Fix/retry the external analysis LLM response. "
                f"Parser error: {exc}"
            ) from exc

        # The external LLM owns the analysis contents; the Director owns the
        # interchange contract and stamps it deterministically.
        flavour = parse_flavour_profile(ctx.get("director_flavour"))
        saved_manifests = ctx.get("director_skill_manifests") or {}
        for stage in ("analyst", "composer"):
            saved = saved_manifests.get(stage) or {}
            actual = flavour_system_manifest(
                flavour, stage, operation=str(ctx.get("operation", "new"))
            )
            if (saved.get("sha256") != actual["sha256"]
                    or (saved.get("request_templates") or {}).get("sha256") != actual["request_templates"]["sha256"]):
                raise ValueError(
                    "Director skill mismatch for " + stage + ". "
                    "Unfreeze Analysis Snapshot AND Shot Editor, then run DIRECT "
                    "with the active Flavour skills and request templates before composing."
                )
        analysis_obj["director_flavour"] = flavour
        analysis_obj["schema"] = ANALYSIS_SCHEMA
        analysis_obj["schema_version"] = ANALYSIS_SCHEMA_VERSION

        # The user's quoted lines are immutable current-interval input, not
        # discretionary Analyst output.  Recover them even if Pass #1 returned
        # mode=preserve with an empty or paraphrased utterances array.
        ctx["analyst_speech_request"] = (analysis_obj.get("intent") or {}).get("speech_request") or {}
        authority = enforce_user_dialogue(analysis_obj, str(ctx.get("direction", "")), ctx["analyst_speech_request"])
        if authority.get("authority") == "user_direction":
            ctx["authoritative_dialogue"] = authority

        # Current user picture-role overrides are resolved BEFORE Subject
        # source bindings and deterministic obligations are assembled.
        # dev10d: the vision LLM may use a compact index 1..N despite
        # actual connected Picture slots 3/4. Move descriptions only when
        # a unique explicit `(Picture N)` label identifies the real slot.
        reconcile_asset_slots(analysis_obj, picture_slots)
        cast_subjects, cast_issues = resolve_cast_subjects(analysis_obj, ctx.get("director_characters") or [])
        if cast_issues:
            ctx.setdefault("reference_binding_issues", []).extend(cast_issues)
        restored_cast = complete_participating_cast(
            analysis_obj, ctx.get("director_characters") or [], cast_subjects)
        if restored_cast:
            ctx.setdefault("reference_binding_issues", []).extend(
                "Restored participating cast: " + item for item in restored_cast)
            print("[H3 Director] Cast normalized: " + ", ".join(restored_cast))
        picture_roles = resolve_reference_roles(analysis_obj, ctx)
        reference_binding_issues = reconcile_subject_references(
            analysis_obj, ctx, picture_roles)
        if reference_binding_issues:
            ctx.setdefault("reference_binding_issues", []).extend(reference_binding_issues)

        # Deterministic H3 reference boundary: <Subject N> is a reference label,
        # not a generic character/viewpoint ID. Keep only Subjects that are
        # actually backed by currently connected numbered Picture references.
        available_picture_set = {int(x) for x in picture_slots}
        allowed_subject_map = {}
        sanitized_subjects = []
        discarded_subject_ids = set()
        for item in analysis_obj.get("subjects") or []:
            if not isinstance(item, dict):
                continue
            try:
                subject_no = int(item.get("subject"))
            except Exception:
                continue
            source_pictures = []
            for value in item.get("source_pictures") or []:
                try:
                    pic_no = int(value)
                except Exception:
                    continue
                if pic_no in available_picture_set:
                    source_pictures.append(pic_no)
            cast_ref = cast_subjects.get(subject_no)
            if not source_pictures and not (cast_ref and cast_ref["refmod_visual"]):
                discarded_subject_ids.add(subject_no)
                continue
            clean = dict(item)
            clean["source_pictures"] = sorted(set(source_pictures))
            sanitized_subjects.append(clean)
            allowed_subject_map.setdefault(subject_no, set()).update(source_pictures)
        analysis_obj["subjects"] = sanitized_subjects
        cast_subjects = {n: c for n, c in cast_subjects.items() if n in allowed_subject_map}

        operation = str(ctx.get("operation", "new")).casefold()
        continuity_states = ctx.get("continuity_states") or {}
        if operation in {"extend", "prepend", "bridge"}:
            start_state = continuity_states.get("start") or {}
            target_state = continuity_states.get("target") or {}
            # Deterministic contract carried into text-only Pass #2.  This is not
            # delegated to Pass #1: endpoint Subject mappings come from the
            # materialized user-authoritative H3 prompts themselves.
            analysis_obj["continuity_contract"] = {
                "operation": operation,
                "contract_mode": "stable_scene_facts_only",
                "current_picture_slots": picture_slots,
                "start_scene": start_state.get("scene_contract") or {
                    "subjects": start_state.get("subject_contract") or [],
                    "environment_references": [],
                    "environment_subjects": [],
                },
                "target_scene": target_state.get("scene_contract") or {
                    "subjects": target_state.get("subject_contract") or [],
                    "environment_references": [],
                    "environment_subjects": [],
                },
            }

            # Endpoint IDs are shot-local. Reconcile reference ownership with
            # the current Analyst instead of unioning by numeric Subject ID.
            continuity_contract = analysis_obj["continuity_contract"]
            for track in analysis_obj.get("performance_tracks") or []:
                if not isinstance(track, dict):
                    continue
                try:
                    actor_subject = int(track.get("reference_subject"))
                except (TypeError, ValueError):
                    continue
                if actor_subject > 0 and actor_subject not in allowed_subject_map:
                    discarded_subject_ids.add(actor_subject)
            allowed_subject_map, endpoint_issues = reconcile_endpoint_subjects(
                allowed_subject_map,
                [continuity_contract[k] for k in ("start_scene", "target_scene")],
                picture_roles, available_picture_set, reserved_ids=discarded_subject_ids)
            if endpoint_issues:
                ctx.setdefault("reference_binding_issues", []).extend(endpoint_issues)
            for role_key in ("start_scene", "target_scene"):
                continuity_contract[role_key] = endpoint_scene_facts(continuity_contract[role_key])
            continuity_contract["subject_numbering_rule"] = render_message("shared", "endpoint_numbering_rule")

        ctx["reference_roles_resolved"] = picture_roles

        analysis_obj["reference_contract"] = {
            "picture_roles": picture_roles,
            "allowed_subjects": cast_allowed_subjects(allowed_subject_map, cast_subjects),
            "required_picture_bindings": _required_picture_bindings(
                picture_roles,
                [{"subject": n, "source_pictures": sorted(pics)}
                 for n, pics in sorted(allowed_subject_map.items()) if pics],
                intent=analysis_obj.get("intent") or {},
                direction=str(ctx.get("direction") or ""),
            ),
            "concrete_keyframe_pictures": [
                int(item["picture"]) for item in picture_roles
                if item.get("role") == "end_keyframe"
            ],
            "rule": render_message("shared", "reference_identity_rule"),
        }

        # dev10d: Actor IDs are independent of H3 Subjects. Reject
        # invented reference Subjects in text-only performance tracks.
        sanitize_actor_bindings(analysis_obj)
        bind_collective_dialogue(analysis_obj, (analysis_obj.get("intent") or {}).get("speech_request"))

        # Only extract very specific, user-owned physical-role assertions.
        # Every other movement detail remains the composer's creative freedom.
        analysis_obj["action_contract"] = explicit_pin_roles(
            str(ctx.get("direction") or ""), _named_subjects(analysis_obj)
        )
        # Keep physical slot numbers out of the LLM-facing Composer JSON.
        # Historical numeric IDs are retained for diagnostic/provenance JSON,
        # never for the text-only Composer's identity decisions.
        composition_view = dict(analysis_obj)
        if operation in {"extend", "prepend", "bridge"}:
            composition_view["continuity_contract"] = dict(analysis_obj["continuity_contract"])
            for key in ("start_scene", "target_scene"):
                composition_view["continuity_contract"][key] = endpoint_prompt_facts(
                    composition_view["continuity_contract"][key], picture_slots)
        composition_analysis_json = json.dumps(
            composition_view, ensure_ascii=False,
            **({"separators": (",", ":")} if operation in {"extend", "prepend", "bridge"}
               else {"indent": 2}),
        )
        if "reference_map" in ctx:
            analysis_obj["director_reference_map"] = ctx["reference_map"]
            analysis_obj["director_reference_characters"] = ctx.get("director_characters", [])
        analysis_json = json.dumps(analysis_obj, ensure_ascii=False, indent=2)
        # The accepted picture assignments are part of the outgoing Director
        # Context, materialized analysis, and downstream OBVPM Shot State.
        stamped_context = json.dumps(ctx, ensure_ascii=False, indent=2)
        prompt = composer_user_prompt(
            str(ctx.get("direction", "")),
            float(ctx.get("duration_seconds", 5.2)),
            picture_slots,
            composition_analysis_json,
            operation=str(ctx.get("operation", "new")),
            continuity_context=ctx.get("continuity_states") or {},
            continuity_note=str(ctx.get("continuity_note", "")),
        )
        prompt = retention_guidance_prompt(scene_guidance_prompt(prompt, ctx.get("reference_roles")), ctx.get("reference_roles"), analysis_obj)
        prompt = append_audio_context(prompt, ctx.get("audio_context"))
        composer_system = character_composer_system(compose_flavour_system(flavour, "composer", operation=str(ctx.get("operation", "new"))), cast_subjects)
        # Promote the current-shot user dialogue delivery contract into the
        # system message as well as the user prompt. No third inference pass.
        speech = (analysis_obj.get("intent") or {}).get("speech_request") or {}
        if speech.get("authority") == "user_direction" and speech.get("utterances"):
            composer_system += render_message("delivery", "mandatory_system_contract", delivery="\n".join(_delivery_speech_lines(analysis_obj)))
        print("[H3 Director] Composer system: "
              f"{len(composer_system)} chars | "
              f"{len(composer_system.split())} words | "
              f"{flavour['genre']} + {flavour['directing_style']}")
        # Small, non-serialized frontend status (also reflected on the Request Builder).
        return {
            "ui": {"director_reference_status": [json.dumps({
                "summary": status_summary(picture_roles),
                "roles": picture_roles,
            }, ensure_ascii=False)]},
            "result": (composer_system, prompt, analysis_json, stamped_context, status),
        }


class H3DirectorResponseValidator:
    """Validate the external LLM response and expose optional repair instructions."""
    DESCRIPTION = "Validate the H3 prompt against the Director context and analysis. PASS or WARNING may proceed through Auto-Approve; FAIL blocks automatic generation."
    CATEGORY = "obvpm/director"
    FUNCTION = "validate"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING")
    # First three intentionally mirror H3DirectorShotState's live input order.
    RETURN_NAMES = (
        "current_direction",
        "h3_prompt",
        "analysis_json",
        "validation",
        "continuity_info",
        "repair_system",
        "repair_prompt",
    )

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "raw_response": ("STRING", {"forceInput": True, "multiline": True, "tooltip": "Connect Generate #2 response."}),
                "analysis_json": ("STRING", {"forceInput": True, "multiline": True, "tooltip": "Connect the normalized analysis_json from Analysis Compose."}),
                "director_context": ("STRING", {"forceInput": True, "multiline": True, "tooltip": "Connect director_context from Analysis Compose."}),
            }
        }

    def validate(self, raw_response, analysis_json, director_context):
        ctx = _context_load(director_context)
        prompt = str(raw_response or "").strip()
        picture_slots = list(ctx.get("picture_slots") or [])
        try:
            analysis_for_refs = _assert_analysis_contract(_extract_json_tolerant(analysis_json))
        except Exception as exc:
            raise ValueError(f"Response Validator requires a complete Director Analysis: {exc}") from exc
        # Re-assert the user-owned dialogue from Director Context at validation
        # time as well. A manually altered/stale analysis cannot weaken the
        # verbatim requirement or permit an incorrect speaker normalization.
        current_direction = str(ctx.get("direction") or "")
        incoming_speech = (analysis_for_refs.get("intent") or {}).get("speech_request")
        effective_speech = enforce_user_dialogue(analysis_for_refs, current_direction, ctx.get("analyst_speech_request"))
        effective_speech = bind_collective_dialogue(analysis_for_refs, effective_speech)
        # As with user dialogue, the physical actor/target roles originate in
        # the frozen user Direction, NOT in editable/generated Analysis fields.
        # A stale/manual analysis cannot silently change the user's assignment.
        incoming_actions = analysis_for_refs.get("action_contract")
        effective_actions = explicit_pin_roles(current_direction, _named_subjects(analysis_for_refs))
        if incoming_actions is not None or effective_actions:
            analysis_for_refs["action_contract"] = effective_actions
        # Preserve the original analysis string when no override was needed.
        # Corrected contracts go to the live Shot Editor; materialized user edits
        # remain independently frozen until explicitly recomposed.
        action_contract_changed = (
            (incoming_actions is not None or bool(effective_actions))
            and incoming_actions != effective_actions
        )
        forwarded_analysis_json = (
            json.dumps(analysis_for_refs, ensure_ascii=False, indent=2)
            if incoming_speech != effective_speech or action_contract_changed
            else str(analysis_json or "")
        )
        # Live output only: repair missing *unambiguous* vocal source markers
        # before validation and first-time materialization. Frozen Shot Editor
        # text is returned via its independent lazy gate, never through here.
        # dev10e: the authoritative Director Context operation determines the
        # actual H3 summary task prefix. Preserve all other task types and avoid
        # rewriting narrative content. The strict validator runs afterward.
        prompt, continuation_prefix_fixed = normalize_continuity_task_prefix(
            prompt,
            operation=ctx.get("operation", "new"),
            connected_picture_slots=picture_slots,
            required_picture_bindings=(analysis_for_refs.get("reference_contract") or {}).get("required_picture_bindings"),
        )
        prompt, retention_markers_fixed = normalize_single_shot_retention(prompt)
        # dev10c: repair only unambiguous, correctly assigned plain Picture
        # labels in subject_definitions. Never invent bindings or alter shot prose.
        prompt, reference_labels_added = normalize_reference_tokens(
            prompt,
            (analysis_for_refs.get("reference_contract") or {}).get("required_picture_bindings"),
        )
        prompt, shared_lines_added = normalize_shared_line_placeholder(prompt, effective_speech, analysis_for_refs)
        prompt, postfix_events_fixed = normalize_detached_postfix_events(prompt, analysis_for_refs)
        prompt, punctuation_fixed = normalize_authorized_terminal_punctuation(prompt, analysis_for_refs)
        prompt, dialogue_tags_added, speaker_ids_added = normalize_vocal_events(prompt, analysis_for_refs)
        prompt, nonlexical_ids_removed = normalize_nonlexical_speaker_ids(prompt, analysis_for_refs)
        allowed_subjects = {
            int(item.get("subject"))
            for item in ((analysis_for_refs.get("reference_contract") or {}).get("allowed_subjects") or [])
            if isinstance(item, dict) and str(item.get("subject", "")).isdigit()
        }
        current_direction = str(ctx.get("direction", "") or "")
        pov_viewer_mode = bool(re.search(r"\bpov\b", current_direction, flags=re.I) and re.search(r"\bviewer\b", current_direction, flags=re.I))
        # The viewer stays first-person/partial by default. Only explicit reveal language
        # disables the plural-visibility guard; ordinary viewer hands/arms do not.
        viewer_full_visibility = bool(re.search(
            r"\bviewer\b.{0,80}\b(?:fully visible|appears in (?:the )?frame|enters (?:the )?frame|face visible|body visible|seen in (?:a )?(?:mirror|reflection)|mirror|reflection|third[- ]person)\b",
            current_direction,
            flags=re.I | re.S,
        ))
        visible_person_subject_count = None
        try:
            visible_person_subject_count = sum(
                1 for item in (analysis_for_refs.get("subjects") or [])
                if isinstance(item, dict) and str(item.get("kind", "")).casefold() == "person"
            )
        except Exception:
            pass

        # The live rc22 delivery resolver already knows unique descriptive
        # speakers (e.g. "the younger man"). Supply the same grounded names to
        # the existing Validator's attribution check; never guess ambiguous
        # or unreferenced subjects. The Validator itself remains unchanged.
        speaker_subject_map = _named_subjects(analysis_for_refs)
        if isinstance(effective_speech, dict):
            for entry in effective_speech.get("utterances") or []:
                if isinstance(entry, dict):
                    speaker = str(entry.get("speaker") or entry.get("name") or "").strip()
                else:
                    value = str(entry or "")
                    speaker = value.split(":", 1)[0].strip() if ":" in value else ""
                if speaker and speaker.casefold() not in speaker_subject_map:
                    grounded = _delivery_speaker_subject(speaker, analysis_for_refs)
                    if grounded is not None:
                        speaker_subject_map[speaker.casefold()] = grounded

        problems = validate_h3_prompt(
            prompt,
            picture_slots,
            allowed_subjects=allowed_subjects,
            pov_viewer_mode=pov_viewer_mode,
            visible_person_subject_count=visible_person_subject_count,
            viewer_full_visibility=viewer_full_visibility,
            required_picture_bindings=(analysis_for_refs.get("reference_contract") or {}).get("required_picture_bindings"),
            picture_roles=(analysis_for_refs.get("reference_contract") or {}).get("picture_roles"),
            expected_speech=(analysis_for_refs.get("intent") or {}).get("speech_request"),
            speaker_subject_map=speaker_subject_map,
            operation=ctx.get("operation", "new"),
            required_actions=effective_actions,
        )

        problems.extend(validate_cast_definitions(prompt, analysis_for_refs, ctx.get("director_characters") or []))
        # Current user-selected retention is checked, not silently rewritten.
        for issue in retention_mismatches(prompt, analysis_for_refs, ctx.get("reference_roles")):
            problems.append(ValidationWarning(issue))
        validation = report(problems)
        if shared_lines_added:
            validation += (f"\nAUTO-NORMALIZED — expanded {shared_lines_added} verbatim, individually grounded "
                           "shared dialogue events at existing vocal placeholders.")
        if postfix_events_fixed:
            validation += (f"\nAUTO-NORMALIZED — canonicalized {postfix_events_fixed} detached dialogue event(s) "
                           "with postfix speaker IDs; original words and speaker order unchanged.")
        if punctuation_fixed:
            validation += (f"\nAUTO-NORMALIZED — restored exact user punctuation in {punctuation_fixed} "
                           "grounded dialogue event(s); no spoken words changed.")
        if nonlexical_ids_removed:
            validation += (f"\nAUTO-NORMALIZED — removed {nonlexical_ids_removed} redundant speaker marker(s) "
                           "from nonlexical vocalizations; action and sound unchanged.")
        if dialogue_tags_added:
            validation += (f"\nAUTO-NORMALIZED — restored {dialogue_tags_added} canonical dialogue tag(s) "
                           "for verbatim, locally grounded user speech.")
        if speaker_ids_added:
            validation += (f"\nAUTO-NORMALIZED — inserted {speaker_ids_added} "
                           "unambiguously grounded speaker marker(s); dialogue unchanged.")
        if reference_labels_added:
            validation += (f"\nAUTO-NORMALIZED — bracketed {reference_labels_added} "
                           "unambiguously grounded Picture label(s) in Subject definitions.")
        if continuation_prefix_fixed:
            validation += ("\nAUTO-NORMALIZED — corrected continuation summary task prefix "
                           "from authoritative Director operation and connected references.")
        if retention_markers_fixed:
            validation += (f"\nAUTO-NORMALIZED — inserted {retention_markers_fixed} "
                           "grounded single-shot retention appearance marker(s).")

        continuity = ctx.get("continuity") or {}
        notices = []
        operation = str(ctx.get("operation", "new")).casefold()
        if operation in {"extend", "prepend", "bridge"}:
            notices.append(f"{operation.upper()} CONTINUITY MODE")
            start_ep = continuity.get("start_endpoint") or {}
            target_ep = continuity.get("target_endpoint") or {}
            if operation in {"extend", "bridge"}:
                if not start_ep.get("frame_found"):
                    notices.append("WARNING — START BOUNDARY FRAME UNAVAILABLE")
                if not start_ep.get("prompt_found"):
                    notices.append("WARNING — START MATERIALIZED H3 PROMPT UNAVAILABLE")
                if not start_ep.get("analysis_found"):
                    notices.append("NOTICE — START DIRECTOR ANALYSIS UNAVAILABLE")
            if operation in {"prepend", "bridge"}:
                if not target_ep.get("frame_found"):
                    notices.append("WARNING — TARGET BOUNDARY FRAME UNAVAILABLE")
                if not target_ep.get("prompt_found"):
                    notices.append("WARNING — TARGET MATERIALIZED H3 PROMPT UNAVAILABLE")
                if not target_ep.get("analysis_found"):
                    notices.append("NOTICE — TARGET DIRECTOR ANALYSIS UNAVAILABLE")
        if notices:
            validation = "\n".join(notices) + "\n" + validation

        if problems:
            # The repair model otherwise sees only the failed output, which may
            # have omitted an entire requested utterance or source reference.
            # Supply only the current authoritative requirements; never send
            # the previous temporal analysis/endpoint history back into a pass.
            repair_authority = {
                "required_picture_bindings": (analysis_for_refs.get("reference_contract") or {}).get("required_picture_bindings") or [],
                "concrete_keyframe_pictures": (analysis_for_refs.get("reference_contract") or {}).get("concrete_keyframe_pictures") or [],
                "speech_request": (analysis_for_refs.get("intent") or {}).get("speech_request") or {},
                "operation": operation,
                "action_contract": analysis_for_refs.get("action_contract") or [],
            }
            repair_prompt = render_template(
                "repair",
                validation_header=render_message("shared", "repair_errors" if any(
                    not isinstance(p, ValidationWarning) for p in problems) else "repair_warnings"),
                problems="\n- ".join(problems),
                authority=json.dumps(repair_authority, ensure_ascii=False, indent=2),
                prompt=prompt,
            )
            repair_system = REPAIR_SYSTEM
        else:
            repair_system = ""
            repair_prompt = ""

        continuity_info = json.dumps(continuity, ensure_ascii=False, indent=2)
        return (
            str(ctx.get("direction", "")).strip(),
            prompt,
            forwarded_analysis_json,
            validation,
            continuity_info,
            repair_system,
            repair_prompt,
        )



class H3DirectorShotState:
    # H3-DIRECTOR-GEN2-TRACE-DEV5
    # H3-DIRECTOR-DEBUG-REPORT-DEV6
    """Materialized Director shot state for OBVPM Planned Clips.

    The Composer inputs are deliberately lazy. While ``materialized`` is false,
    this node requests the live Composer outputs, returns them, and asks the web
    extension to copy them into the persistent shot_* widgets and flip
    ``materialized`` to true. Once materialized is true, the Composer branch is
    not evaluated at all: the node returns only the stored widget values.

    Legacy/direct mode: this node can feed H3 directly, but OBVPM 0.5.2 may
    then record the prompt as 'computed'. Native Recipe MVP mode: keep this
    node OUTSIDE [restore], put H3DirectorRecipePrompt in its OWN [restore]
    group, and connect that prompt directly to H3. rc25b can automatically
    prepare an EMPTY purple NEXT RUN Recipe when a fresh Shot Editor completes.
    OBVPM still captures the literal prompt at queue time: use a separate
    H3 queue after Director preparation for accurate Recipe provenance.
    """
    DESCRIPTION = "DIRECT runs the required LLM passes according to the two materialization gates. Review and apply the result to Recipe, or enable Auto-Approve for native generation."
    CATEGORY = "obvpm/director"
    FUNCTION = "store"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("h3_prompt", "direction", "analysis_json", "gen2_thinking", "gen2_raw_json", "validation")
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "current_direction": ("STRING", {"forceInput": True, "lazy": True, "tooltip": "Connect the Core current_direction output. Lazy while materialized."}),
                "current_h3_prompt": ("STRING", {"forceInput": True, "lazy": True, "tooltip": "Connect the Core h3_prompt output. Lazy while materialized."}),
                "current_analysis": ("STRING", {"forceInput": True, "lazy": True, "tooltip": "Connect the Core analysis_json output. Lazy while materialized."}),
                "materialized": ("BOOLEAN", {
                    "default": False,
                    "tooltip": (
                        "OFF: DIRECT composes a fresh prompt, using the Core gate to decide whether to analyze again. "
                        "ON: reuse saved shot fields. DIRECT with Auto-Approve ON runs native generation using the existing Recipe; with Auto-Approve OFF it does not execute."
                    ),
                }),
                "shot_direction": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": "Saved shot direction in this editor; editable after capture.",
                }),
                "shot_h3_prompt": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": "Review or edit the composed H3 prompt here. Use Apply approved prompt to Recipe to transfer it; direct Recipe edits need no new LLM pass.",
                }),
                "shot_analysis": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": "Saved shot analysis JSON in this editor; editable after capture.",
                }),
                "shot_gen2_thinking": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": (
                        "Persisted Generate #2 thinking. Read-only by convention; "
                        "use the View saved Thinking button. Stored with the Shot Editor."
                    ),
                }),
                "shot_gen2_raw_json": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": (
                        "Persisted Generate #2 raw JSON including usage/finish_reason. "
                        "Read-only by convention; use View saved Raw JSON."
                    ),
                }),
                "shot_validation": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": (
                        "Captured Response Validator.validation for this shot. "
                        "Included in the materialized Debug Report; optional on older workflows."
                    ),
                }),
            },
            "optional": {
                "current_gen2_thinking": ("STRING", {
                    "forceInput": True, "lazy": True,
                    "tooltip": (
                        "OPTIONAL: connect Generate #2 thinking. Captured on the next live "
                        "Director run; never evaluated while Shot Editor is materialized."
                    ),
                }),
                "current_gen2_raw_json": ("STRING", {
                    "forceInput": True, "lazy": True,
                    "tooltip": (
                        "OPTIONAL: connect Generate #2 raw_json. Captured on the next "
                        "live Director run; never evaluated while materialized."
                    ),
                }),
                "current_validation": ("STRING", {
                    "forceInput": True, "lazy": True,
                    "tooltip": (
                        "OPTIONAL: connect H3 Director Response Validator.validation. "
                        "Captured once on DIRECT; never evaluated while frozen."
                    ),
                }),
            },
        }

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    @classmethod
    def check_lazy_status(cls, materialized=False, current_direction=None,
                          current_h3_prompt=None, current_analysis=None, **kwargs):
        # This is the crucial execution barrier. A restored Planned Clip stores
        # materialized=True, so none of the connected Composer outputs are
        # requested and the external LLM branch stays asleep.
        if bool(materialized):
            return []
        needed = []
        if current_direction is None:
            needed.append("current_direction")
        if current_h3_prompt is None:
            needed.append("current_h3_prompt")
        if current_analysis is None:
            needed.append("current_analysis")
        # Optional diagnostic sockets are only requested if actually connected.
        # Missing optional sockets are absent from kwargs; connected unresolved
        # lazy links are passed as None by ComfyUI.
        for key in ("current_gen2_thinking", "current_gen2_raw_json", "current_validation"):
            if key in kwargs and kwargs[key] is None:
                needed.append(key)
        return needed

    def store(self, materialized=False, shot_direction="", shot_h3_prompt="",
              shot_analysis="", current_direction=None, current_h3_prompt=None,
              current_analysis=None, shot_gen2_thinking="", shot_gen2_raw_json="",
              current_gen2_thinking=None, current_gen2_raw_json=None,
              shot_validation="", current_validation=None):
        if bool(materialized):
            direction = str(shot_direction or "")
            prompt = str(shot_h3_prompt or "")
            analysis = str(shot_analysis or "")
            return (
                prompt, direction, analysis,
                str(shot_gen2_thinking or ""), str(shot_gen2_raw_json or ""),
                str(shot_validation or ""),
            )

        # Capture mode: check_lazy_status has requested the three live values.
        direction = str(current_direction or "")
        prompt = str(current_h3_prompt or "")
        analysis = str(current_analysis or "")
        thinking = str(current_gen2_thinking or "")
        raw_json = str(current_gen2_raw_json or "")
        validation = str(current_validation or "")
        payload = {
            "schema": SHOT_STATE_SCHEMA,
            "schema_version": SHOT_STATE_SCHEMA_VERSION,
            "materialized": True,
            "shot_direction": direction,
            "shot_h3_prompt": prompt,
            "shot_analysis": analysis,
            "shot_gen2_thinking": thinking,
            "shot_gen2_raw_json": raw_json,
            "shot_validation": validation,
        }
        print(
            "[H3 Director Shot State] materialized Composer result: "
            f"direction={len(direction)} chars, prompt={len(prompt)} chars, "
            f"analysis={len(analysis)} chars, thinking={len(thinking)} chars, "
            f"raw_json={len(raw_json)} chars, validation={len(validation)} chars"
        )
        return {
            "ui": {"director_shot_state": [json.dumps(payload, ensure_ascii=False)]},
            "result": (prompt, direction, analysis, thinking, raw_json, validation),
        }


class H3DirectorRecipePrompt:
    """Persistent literal H3 prompt for OBVPM 0.5.2 Recipe/Sync.

    Deliberately has ONE input: an editable, unlinked STRING widget. The
    OBVPM Recipe resolver can resolve a single literal input feeding output 0
    at queue time; it cannot recover dynamically linked Shot Editor outputs.

    This node DOES NOT receive live Director values through a wire. Its
    prompt_text widget may be auto-prepared in a new, empty purple NEXT RUN
    reservation, explicitly set by the Shot Editor's Apply action, manually
    edited, or restored from historical OBVPM Recipes / next_draft.
    """
    DESCRIPTION = "Editable literal H3 prompt for native generation. Keep alone in its own [restore] group in OBVPM; no live wire from the Shot Editor is required."
    CATEGORY = "obvpm/director"
    FUNCTION = "emit"
    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("prompt",)

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "prompt_text": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "tooltip": (
                        "Editable literal H3 prompt. Connect prompt directly to H3. With the Shot Editor materialized, edit here and use native generation controls without rerunning the LLMs. For OBVPM, keep this node alone in its [restore] group."
                    ),
                }),
            },
        }

    def emit(self, prompt_text=""):
        value = str(prompt_text or "")
        if not value.strip():
            raise ValueError(
                "Director Recipe Prompt is empty. Prepare the new purple "
                "reservation by running the Director Shot Editor first, "
                "or enter/apply a prompt before queueing H3."
            )
        return (value,)


print(f"[H3 Prompt Composer] prompt skill loaded: {SKILL_VERSION}")


from .director_status import H3DirectorStatus
from .openai_generate import H3DirectorOpenAIGenerate

NODE_CLASS_MAPPINGS = {
    "H3DirectorOpenAIGenerate": H3DirectorOpenAIGenerate,
    "H3DirectorStatus": H3DirectorStatus,
    "H3DirectorFlavour": H3DirectorFlavour,
    "H3DirectorRequestBuilder": H3DirectorRequestBuilder,
    "H3DirectorContextRequestBuilder": H3DirectorContextRequestBuilder,
    "H3DirectorContextRequestBuilderVanilla": H3DirectorContextRequestBuilderVanilla,
    "H3DirectorContextRequestBuilderBundle": H3DirectorContextRequestBuilderBundle,
    "H3DirectorVRAMHandoff": H3DirectorVRAMHandoff,
    "H3DirectorVRAMCleanup": H3DirectorVRAMCleanup,
    "H3DirectorAnalysisSnapshot": H3DirectorAnalysisSnapshot,
    "H3DirectorContextReset": H3DirectorContextReset,
    "H3DirectorAnalysisCompose": H3DirectorAnalysisCompose,
    "H3DirectorResponseValidator": H3DirectorResponseValidator,
    "H3DirectorShotState": H3DirectorShotState,
    "H3DirectorRecipePrompt": H3DirectorRecipePrompt,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "H3DirectorOpenAIGenerate": "H3 Director OpenAI-Compatible Generate (obvpm)",
    "H3DirectorStatus": "H3 Director Status (obvpm)",
    "H3DirectorFlavour": "H3 Director Flavour (obvpm)",
    "H3DirectorRequestBuilder": "H3 Director Request Builder (obvpm)",
    "H3DirectorContextRequestBuilder": "H3 Director Context Request Builder · Legacy",
    "H3DirectorContextRequestBuilderVanilla": "H3 Director Context Request Builder",
    "H3DirectorContextRequestBuilderBundle": "H3 Director Context Request Builder · Bundle (obvpm)",
    "H3DirectorVRAMHandoff": "H3 Director VRAM Handoff (obvpm)",
    "H3DirectorVRAMCleanup": "H3 Director VRAM Cleanup (obvpm)",
    "H3DirectorAnalysisSnapshot": "H3 Director Analysis Snapshot (obvpm)",
    "H3DirectorContextReset": "H3 Director Reset Context (obvpm)",
    "H3DirectorAnalysisCompose": "H3 Director Analysis → Compose (obvpm)",
    "H3DirectorResponseValidator": "H3 Director Response Validator (obvpm)",
    "H3DirectorShotState": "H3 Director Shot Editor (obvpm)",
    "H3DirectorRecipePrompt": "H3 Director Recipe Prompt (obvpm)",
}
