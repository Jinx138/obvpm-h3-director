"""Character Context integration for the v0.6.6 Director.

All external Picture numbers are H3 global slot numbers. The LLM only sees
metadata and the original ordinary images, never embedded RefMod JPEGs.
"""
import json
import re


RETENTION_MARKERS = ('auto', 'fully_preserved', 'partially_preserved', 'attribute_transfer', 'weak_reference')


def normalize_retention(value):
    return value if isinstance(value, str) and value in RETENTION_MARKERS else 'auto'


def merge_character_inputs(indexed, contexts):
    pictures = {int(n):pic for n,pic in indexed if pic is not None}
    characters=[]; owners={}; names=set()
    for i, raw in enumerate(contexts,1):
        if raw is None: continue
        if not isinstance(raw,dict) or raw.get('schema_version')!=1:
            raise ValueError(f'Character {i}: invalid Character Context payload.')
        if raw.get('errors'):
            raise ValueError('Character Context: '+'; '.join(map(str,raw['errors'])))
        if not raw.get('active'): continue
        if raw.get('slot')!=i or raw.get('character_id')!=f'C{i}':
            raise ValueError(f'Connect character_{raw.get("slot")} to the matching Request Builder input character_{raw.get("slot")}, not character_{i}.')
        name=str(raw.get('name') or '').strip()
        if not name or name.casefold() in names:
            raise ValueError('Active Character Contexts need distinct non-empty names.')
        names.add(name.casefold())
        bindings=[]; imgs=raw.get('images') or {}
        for b in raw.get('picture_bindings') or []:
            n=int(b['picture'])
            if not 1<=n<=9 or n in owners:
                raise ValueError(f'Picture {n} has an invalid or duplicate Character Context assignment.')
            if n in pictures:
                raise ValueError(f'Picture {n} is connected both through Character Context and directly to Request Builder. Connect it to only one Director path (keep H3 connected separately).')
            image=imgs.get(n)
            if image is None:
                raise ValueError(f'Character {i}: assigned Picture {n} has no IMAGE.')
            owners[n]=name; pictures[n]=image
            bindings.append({'picture':n,'purpose':str(b.get('purpose') or 'general reference')})
        if len(bindings)>2: raise ValueError(f'Character {i}: at most two Pictures are supported.')
        visual=bool(raw.get('refmod_visual_active'))
        if not visual and not bindings: continue
        characters.append({'character_id':f'C{i}','name':name,
                           'description':str(raw.get('director_description') or '').strip(),
                           'refmod_visual':visual,'pictures':bindings})
    return sorted(pictures.items()),characters


def character_brief(brief, characters):
    """The Character Editor is the explicit owner of its assigned Pictures."""
    if not characters: return brief
    for c in characters:
        for b in c['pictures']:
            roles=brief.setdefault('user_overrides',{})
            old=roles.get(str(b['picture']),{})
            roles[str(b['picture'])]={'role':'character','label':old.get('label','') if c.get('name_is_placeholder') else c['name']}
    return brief


def analyst_context(prompt, characters):
    if not characters: return prompt
    return prompt+'\n\nCURRENT CAST (user-assigned; character IDs are Director-internal):\n'+json.dumps(characters,ensure_ascii=False,separators=(',',':'))


def analyst_system(system, characters):
    if not characters: return system
    system=system.replace('Each Subject denotes an identity backed by a connected Picture;',
        'Each Subject denotes an identity backed by a connected Picture or an active visual RefMod in CURRENT CAST;')
    system=system.replace('"source_pictures": [1], "kind":', '"source_pictures": [1], "character_id": null, "name": "", "kind":')
    system += ('\nFor explicitly selected cast retention, follow CURRENT REFERENCE RETENTION when deciding which visual traits remain. Keep cast identity assignments stable.\n' if any(normalize_retention(c.get('retention'))!='auto' for c in characters) else '')
    return system+'\nCAST: Use character_id C1/C2/C3 and any supplied non-placeholder name for each participating cast Subject. A placeholder Character N is only a slot label; use names grounded in Direction when available. Keep the assigned Pictures with that same Subject; a RefMod-only Subject has source_pictures: []. Treat its description as the identity core, with shot-specific appearance from Direction and assigned Pictures. Analyze ordinary Pictures as usual; RefMod previews are not vision inputs.\n'


def resolve_cast_subjects(analysis, characters):
    """Resolve explicit IDs (or exact unique names / unambiguous owned Pictures).

    Never invent a subject from an inactive reference. Preserve shot-local IDs,
    supplied identity and explicitly assigned Pictures. Conflicting claims are
    reported rather than silently remapped.
    """
    if not characters: return {},[]
    by_id={c['character_id']:c for c in characters}
    by_name={c['name'].casefold():c for c in characters}
    owners={b['picture']:c['character_id'] for c in characters for b in c['pictures']}
    resolved={}; used=set(); issues=[]
    for s in analysis.get('subjects') or []:
        if not isinstance(s,dict): continue
        try: sid=int(s.get('subject'))
        except (ValueError,TypeError): continue
        if sid<=0: continue
        raw_id=s.get('character_id')
        explicit=by_id.get(raw_id) if isinstance(raw_id,str) else None
        named=by_name.get(str(s.get('name') or '').strip().casefold())
        pics=set()
        for x in s.get('source_pictures') or []:
            try: pics.add(int(x))
            except (TypeError,ValueError): pass
        claimed={owners[x] for x in pics if x in owners}
        inferred=by_id[next(iter(claimed))] if len(claimed)==1 else None
        selected=explicit or named or inferred
        if not selected:
            if raw_id or len(claimed)>1: issues.append(f'Subject {sid}: unresolved Character Context claim.')
            continue
        cid=selected['character_id']
        if (named and named['character_id']!=cid) or (claimed-{cid}):
            issues.append(f'Subject {sid}: conflicting cast claims for {cid}; review Pass #1.')
            continue
        if cid in used or sid in resolved:
            issues.append(f'Subject {sid}: duplicate cast binding {cid}; review Pass #1.')
            continue
        # All explicitly assigned Pictures are attached once. Other ordinary
        # Pictures may still be inferred by the existing reference contract.
        pics.update(b['picture'] for b in selected['pictures'])
        actual_name=str(s.get('name') or '').strip() if selected.get('name_is_placeholder') else selected['name']
        s.update({'character_id':cid,'name':actual_name or selected['name'],'kind':'person',
                  'source_pictures':sorted(pics)})
        if selected['description']: s['director_description']=selected['description']
        resolved[sid]=selected; used.add(cid)
    return resolved,issues


def _positive_subject_id(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, int) and value > 0:
        return value
    if isinstance(value, str) and value.isdigit() and int(value) > 0:
        return int(value)
    return None


def participating_cast(analysis, characters):
    """Use explicit current cast IDs, not name substrings or track order.

    Loaded references are available assets, not an instruction to put every
    character in the shot. Exact actor IDs in current performance tracks are
    evidence of participation; a missing track is not proof of absence.
    """
    by_id = {c['character_id']: c for c in characters
             if c.get('refmod_visual') or c.get('pictures')}
    return {t['actor_id']: by_id[t['actor_id']]
            for t in analysis.get('performance_tracks') or []
            if isinstance(t, dict) and isinstance(t.get('actor_id'), str)
            and t['actor_id'] in by_id}


def complete_participating_cast(analysis, characters, resolved):
    """Restore an omitted cast identity using current, explicit metadata only.

    Keep all existing Subject IDs. Do not invent a Picture, assign a loaded
    but unused character, or reinterpret a conflicting Subject claim.
    """
    required = participating_cast(analysis, characters)
    if not required:
        return []
    subjects = analysis.setdefault('subjects', [])
    rows = [s for s in subjects if isinstance(s, dict)]
    tracks = [t for t in analysis.get('performance_tracks') or [] if isinstance(t, dict)]
    occupied = {n for s in rows if (n := _positive_subject_id(s.get('subject'))) is not None}
    reserved = occupied | {n for t in tracks if (n := _positive_subject_id(t.get('reference_subject'))) is not None}
    restored = []
    for cid, c in required.items():
        own_tracks = [t for t in tracks if t.get('actor_id') == cid]
        existing = [n for n, owner in resolved.items() if owner['character_id'] == cid]
        if len(existing) == 1:
            # Fill a missing pointer; do not overwrite a contradictory one.
            for t in own_tracks:
                if t.get('reference_subject') is None:
                    t['reference_subject'] = existing[0]
            continue
        if existing:
            continue
        pics = {b['picture'] for b in c.get('pictures') or []}
        # If an unresolved row already claims this identity or owned Picture,
        # let the validator report ambiguity rather than invent a duplicate.
        if any(s.get('character_id') == cid
               or (not c.get('name_is_placeholder') and str(s.get('name') or '').strip().casefold() == c['name'].casefold())
               or pics.intersection(_positive_subject_id(p) for p in (s.get('source_pictures') or []))
               for s in rows):
            continue
        if any(_positive_subject_id(t.get('reference_subject')) in occupied for t in own_tracks):
            continue
        sid = max(reserved, default=0) + 1
        reserved.add(sid)
        occupied.add(sid)
        description = str(c.get('description') or '').strip()
        name = c['name']
        if c.get('name_is_placeholder'):
            # Placeholder slot names are not a person's canonical name.
            name = ''
        row = {'subject': sid, 'character_id': cid, 'kind': 'person',
               'name': name, 'source_pictures': sorted(pics),
               'description': description, 'importance': 'primary'}
        if description:
            row['director_description'] = description
        subjects.append(row)
        rows.append(row)
        resolved[sid] = c
        for t in own_tracks:
            t['reference_subject'] = sid
        restored.append(f'{cid} -> Subject {sid}')
    return restored


def cast_allowed_subjects(allowed_map, cast):
    out=[]
    for n,pics in sorted(allowed_map.items()):
        c=cast.get(n)
        if not pics and not (c and c['refmod_visual']): continue
        entry={'subject':n,'source_pictures':sorted(pics)}
        if c:
            entry['character_id']=c['character_id']
            entry['refmod_visual']=c['refmod_visual']
            if not c.get('name_is_placeholder'): entry['name']=c['name']
            if c['description']: entry['director_description']=c['description']
            if normalize_retention(c.get('retention'))!='auto': entry['retention']=c['retention']
        out.append(entry)
    return out


def composer_system(system, cast):
    if not cast: return system
    system=system.replace('one plain line per active reference `<Subject N> is ... from <Picture M>.`',
        'one plain line per active reference `<Subject N> is ...`. Use real Picture labels for Picture-backed sources and the supplied semantic identity for RefMod-only characters.')
    system=system.replace('no connected Picture/Video/Audio sources', 'no connected Picture/Video/Audio sources or visual RefMods')
    system += ('\nExplicit cast retention governs which visual traits are retained or changed; keep the Subject binding and name stable.\n' if any(normalize_retention(c.get('retention'))!='auto' for c in cast.values()) else '')
    return system+'\nCAST: For each allowed cast Subject, preserve its supplied non-placeholder name and director_description as the identity core; append current clothing, styling and accessories from Direction or assigned Pictures. Use its actual required Picture labels when present. RefMod-only characters use natural-language identity descriptions. C1/C2/C3 and RefMod IDs are internal context, not H3 reference labels.\n'


def validate_cast_definitions(prompt, analysis, characters=()):
    entries=(analysis.get('reference_contract') or {}).get('allowed_subjects') or []
    cast=[x for x in entries if isinstance(x,dict) and x.get('character_id')]
    required = participating_cast(analysis, characters)
    issues = []
    for cid, character in required.items():
        matches = [x for x in cast if x.get('character_id') == cid]
        if len(matches) != 1:
            issues.append(f'Active cast {cid} ({character["name"]}) requires exactly one allowed Subject; found {len(matches)}.')
            continue
        sid = matches[0].get('subject')
        rows = [s for s in analysis.get('subjects') or [] if isinstance(s, dict)
                and s.get('character_id') == cid and _positive_subject_id(s.get('subject')) == sid]
        if len(rows) != 1:
            issues.append(f'Active cast {cid} ({character["name"]}) has no unique normalized Subject {sid}.')
        for t in analysis.get('performance_tracks') or []:
            if isinstance(t, dict) and t.get('actor_id') == cid and _positive_subject_id(t.get('reference_subject')) != sid:
                issues.append(f'Active cast {cid} ({character["name"]}) has inconsistent performance Subject binding.')
                break
    if not cast: return issues
    definitions=re.search(r'(?ims)^subject_definitions:\s*(.*?)^summary:',prompt)
    body=definitions.group(1) if definitions else ''
    for entry in cast:
        n=entry['subject']
        if not re.search(rf'(?im)^\s*<Subject\s+{n}>\s+',body):
            issues.append(f'Missing cast Subject {n} ({entry.get("name", "")}) definition.')
    return issues


def unpack_prepared_context(payload):
    if not isinstance(payload,dict) or payload.get('schema')!='h3_director_reference_context' or payload.get('schema_version')!=1:
        raise ValueError('Connect H3 Director Context Prepare to reference_context.')
    if payload.get('errors'):raise ValueError('Context Prepare: '+'; '.join(map(str,payload['errors'])))
    images=payload['images'];mapping=payload['reference_map'];characters=payload['characters']
    slots=[r['input_slot'] for r in mapping];labels=[r['picture'] for r in mapping]
    if slots!=sorted(set(slots)) or any(not 1<=n<=9 for n in slots) or labels!=list(range(1,len(slots)+1)) or sorted(images)!=labels:
        raise ValueError('Invalid Reference Map: expected consecutive Picture labels in physical slot order.')
    seen=set()
    for c in characters:
        n=int(c['character_id'][1:]); refs=[b['picture'] for b in c['pictures']]
        if n not in (1,2,3) or n in seen or refs!=[r['picture'] for r in mapping if r['character_slot']==n]:raise ValueError('Inconsistent character assignment in Reference Map.')
        seen.add(n)
    if any(r['character_slot'] and r['character_slot'] not in seen for r in mapping):raise ValueError('Unowned character Picture.')
    return sorted(images.items()),characters,mapping


# New semantic roles reuse the existing contract vocabulary. This does not
# create a native keyframe or add a new reference token type.
SCENE_GUIDANCE = {
    'loose_reference': ('unknown', 'Loose visual reference: use only the relevant visual cues; keep the shot and identity flexible. Use weak_reference retention if the Picture is tracked; a separate Subject is unnecessary unless it defines a separately tracked identity.'),
    'composition_anchor': ('storyboard', 'Composition anchor: use the image to guide framing, staging and spatial arrangement. Define the Picture as a composition anchor for the relevant shot.'),
    'first_frame': ('storyboard', 'First-frame reference: define the Picture as the intended opening image of the relevant shot and direct the action from that state.'),
    'middle_frame': ('storyboard', 'Middle-frame reference: define the Picture as the intended intermediate image of the relevant shot; choreograph the approach and departure.'),
}


def prepared_brief(brief, characters, mapping):
    roles=brief.setdefault('user_overrides',{})
    original_overrides=set(roles)
    guidance=[]
    for r in mapping:
        if r['character_slot'] is not None:continue
        role=r['role']; key=str(r['picture'])
        if role in SCENE_GUIDANCE and key not in roles:
            base, instruction=SCENE_GUIDANCE[role]
            if role=='loose_reference' and normalize_retention(r.get('retention'))!='auto':
                instruction='Loose visual reference: use the relevant visual cues with the user-selected retention; keep unrelated details flexible.'
            entry={'picture':r['picture'],'role':role,'instruction':instruction}
            if role=='middle_frame' and r.get('position_percent') is not None:
                entry['position_percent']=r['position_percent']
            if r.get('label'):entry['hint']=r['label']
            guidance.append(entry)
            roles[key]={'role':base,'label':r['label']}
        elif role not in ('auto','generic') or r['label']:
            base=role if role not in ('auto','generic') else 'unknown'
            if base=='unknown' and key in (brief.get('direction_bindings') or {}):continue
            roles.setdefault(key,{'role':base,'label':r['label']})
    if guidance:brief['director_scene_guidance']=guidance
    # Grouping and purpose are distinct from native Picture numbers. No extra
    # Subject is created for a detail image; the analyst determines H3 subjects.
    purposes=[]
    for r in mapping:
        target=r.get('target','auto');key=str(r['picture'])
        if r.get('character_slot'):
            if r.get('hint') or normalize_retention(r.get('retention'))!='auto' or r['purpose'] in ('body detail','stance / pose'):
                purposes.append({'picture':r['picture'],'target':target,'purpose':r['purpose'],'hint':r.get('hint',''),'retention':normalize_retention(r.get('retention'))})
        elif key not in original_overrides and (target in ('P1','P2','P3') or (target=='scenery' and normalize_retention(r.get('retention'))!='auto' and sum(1 for x in mapping if x.get('target')=='scenery')>1) or (target!='auto' and r['purpose'] not in ('environment','object identity','style','end_keyframe','storyboard','target_perspective','loose_reference','composition_anchor','first_frame','middle_frame','auto'))):
            if target in ('P1','P2','P3') and key in roles:
                # Explicit Direction label wins; use the group only for our own override.
                if roles[key].get('role')=='object' and roles[key].get('label')==r['label']:
                    roles[key]={'role':'object','label':'Product '+target[1:]}
            purposes.append({'picture':r['picture'],'target':target,'purpose':r['purpose'],'hint':r.get('hint',r.get('label','')),'retention':normalize_retention(r.get('retention'))})
    if purposes:brief['director_picture_purposes']=purposes
    # Cast is keyed by stable Director ID, scenes by compact native Picture number.
    # Explicit selection is independent of reference role and does not change conditioning.
    retention=[]
    for c in characters:
        retention.append({'character_id':c['character_id'], 'name':c['name'],
                          'marker':normalize_retention(c.get('retention')), 'default':'fully_preserved'})
    defaults={'environment':'fully_preserved','object':'fully_preserved','style':'weak_reference',
              'loose_reference':'weak_reference','composition_anchor':'fully_preserved',
              'first_frame':'fully_preserved','middle_frame':'fully_preserved','end_keyframe':'fully_preserved'}
    group_markers={}
    for r in mapping:
        if r.get('target') in ('P1','P2','P3','scenery') and normalize_retention(r.get('retention'))!='auto':
            group_markers.setdefault(r['target'],set()).add(r['retention'])
    for r in mapping:
        if r['character_slot'] is not None:continue
        marker=normalize_retention(r.get('retention'))
        if len(group_markers.get(r.get('target'),set()))>1:
            # Different source traits cannot each demand a marker on one shared Subject.
            # The per-picture purpose block already specifies the requested traits.
            continue
        default=defaults.get(r['role'])
        if marker!='auto' or default:
            retention.append({'picture':r['picture'],'marker':marker,'default':default})
    if retention:brief['director_retention']=retention
    return character_brief(brief,characters)


def scene_guidance_prompt(prompt, brief):
    guidance=(brief or {}).get('director_scene_guidance') or []
    purposes=(brief or {}).get('director_picture_purposes') or []
    if not guidance and not purposes:return prompt
    lines=['CURRENT SCENE REFERENCE PURPOSES (user-selected, semantic guidance only):']
    for item in guidance:
        line=f'<Picture {item["picture"]}>: {item["instruction"]}'
        if 'position_percent' in item:line+=f' Intended position approximately {item["position_percent"]:g}% through the shot.'
        if item.get('hint'):line+=' User hint: '+item['hint']
        lines.append(line)
    if purposes:
        lines.append('PICTURE ASSIGNMENTS: Use the specified purpose and target. Images assigned to the same Character or Product support the same tracked identity; combine their complementary traits. Other references may guide the shot without creating a separate Subject.')
        for item in purposes:
            target=item['target']
            target=('Character '+target[1:]) if target in ('C1','C2','C3') else ('Product '+target[1:]) if target in ('P1','P2','P3') else target
            line=f'<Picture {item["picture"]}>: {target}; {item["purpose"]}.'
            if item.get('hint'):line+=' User hint: '+item['hint']
            if item.get('retention')!='auto':line+=' Requested trait retention: '+item['retention']+'.'
            lines.append(line)
        lines.append('When source Pictures of a shared Subject request different retention, express the per-source traits in that Subject definition and retention explanation. Use one coherent H3 marker for the Subject (an explicit Subject marker takes precedence). For an independently tracked Picture, apply its explicit marker directly. Do not invent extra Subjects to encode per-image weights.')
    return prompt+'\n\n'+'\n'.join(lines)


def retention_guidance_prompt(prompt, brief, analysis=None):
    entries=(brief or {}).get('director_retention') or []
    if not entries:return prompt
    allowed=((analysis or {}).get('reference_contract') or {}).get('allowed_subjects') or []
    lines=[]
    for e in entries:
        marker=normalize_retention(e.get('marker'))
        if e.get('character_id'):
            ids=[x['subject'] for x in allowed if x.get('character_id')==e['character_id']]
            if analysis is not None and not ids:continue
            target=', '.join(f'<Subject {n}>' for n in ids) if ids else f"cast {e['character_id']} ({e['name']})"
        else:target=f'<Picture {e["picture"]}>'
        if marker=='auto':
            if e.get('default'):lines.append(f"{target}: prefer {e['default']} where appropriate; adapt to Direction.")
        else:
            instruction={'fully_preserved':'Preserve the defined reference characteristics.',
                         'partially_preserved':'Describe the selected changes while retaining the other relevant characteristics.',
                         'attribute_transfer':'Identify the receiving subject and the specific transferred traits; derive them from Direction and reference.',
                         'weak_reference':'Retain only broad relevant similarity; allow creative variation.'}[marker]
            lines.append(f'{target}: use the exact retention_analysis marker {marker} when used. {instruction}')
    if not lines:return prompt
    return prompt+'\n\nCURRENT REFERENCE RETENTION (explicit selections take precedence over inferred retention; Auto is a preference):\n'+'\n'.join(lines)+"\nApply each marker to the corresponding defined Subject or independently defined Picture. When a Picture only sources a Subject, put retention on that Subject rather than duplicating the Picture definition. Explain the retained or changed traits consistently. Shot visibility remains governed by Direction."


def retention_mismatches(prompt, analysis, brief):
    """Check only unambiguous, explicitly selected, actually defined references.
    No speculative replacement of creative prose or additional Subject creation.
    """
    entries=(brief or {}).get('director_retention') or []
    defined=re.search(r'(?ims)^subject_definitions:\s*(.*?)^summary:',prompt)
    retention=re.search(r'(?ims)^retention_analysis:\s*(.*?)^(?:detailed_description|sound|music):',prompt)
    defs={x.casefold() for x in re.findall(r'(?im)^\s*(<(?:Subject|Picture)\s+\d+>)',defined.group(1))} if defined else set()
    found={}
    for line in (retention.group(1).splitlines() if retention else []):
        m=re.match(r'^\s*(<(?:Subject|Picture)\s+\d+>)\s*(?:\([^\n]*?\))?\s*:\s*(fully_preserved|partially_preserved|attribute_transfer|weak_reference)\b',line,re.I)
        if m:found[m[1].casefold()]=m[2].casefold()
    allowed=(analysis.get('reference_contract') or {}).get('allowed_subjects') or []
    issues=[]
    for e in entries:
        marker=normalize_retention(e.get('marker'))
        if marker=='auto':continue
        if e.get('character_id'):
            labels=[f'<Subject {a["subject"]}>' for a in allowed if a.get('character_id')==e['character_id']]
        else:
            picture=e['picture']; label=f'<Picture {picture}>'
            labels=[label] if label.casefold() in defs else [f'<Subject {a["subject"]}>' for a in allowed if picture in (a.get('source_pictures') or [])]
            # Multiple sources may have different retention; no guessed owner.
            if len(labels)!=1:continue
        for label in labels:
            if label.casefold() in defs and found.get(label.casefold())!=marker:
                issues.append(f'{label}: requested retention {marker}, found {found.get(label.casefold(), "no recognized marker")}.')
    return list(dict.fromkeys(issues))

def align_endpoint_reference_map(state, current_map):
    """Keep endpoint facts, translating labels only from a captured map.

    This is new-context-only. A sparse current layout with an unknown old
    layout does not authorize inheriting numeric ownership. Raw provenance
    (the old prompt/analysis) stays intact.
    """
    if not isinstance(state,dict):return None
    try:old=json.loads(state.get('analysis') or '{}').get('director_reference_map')
    except (ValueError,TypeError,AttributeError):old=None
    def slotmap(rows):
        if not isinstance(rows,list):return None
        try:
            pairs=[(int(r['input_slot']),int(r['picture'])) for r in rows]
            if [x[0] for x in pairs]!=sorted(set(x[0] for x in pairs)) or any(not 1<=x[0]<=9 for x in pairs) or [x[1] for x in pairs]!=list(range(1,len(pairs)+1)):return None
            return dict(pairs)
        except (KeyError,ValueError,TypeError):return None
    now=slotmap(current_map)
    if now is None:return None
    prior=slotmap(old)
    if prior is not None:
        if all(r.get('reference_key') for r in old) and all(r.get('reference_key') for r in current_map):
            current_ids={r['reference_key']:r['picture'] for r in current_map}
            translations={r['picture']:current_ids[r['reference_key']] for r in old if r['reference_key'] in current_ids}
            if len(translations)==len(old) and all(k==v for k,v in translations.items()):return None
            notice='Endpoint Picture labels reconciled by image identity.'
        else:
            if prior==now:return None
            translations={n:now[s] for s,n in prior.items() if s in now}
            notice='Endpoint Picture labels reconciled by captured Reference Map (physical slots).'
    elif any(s!=n for s,n in now.items()):
        translations={}
        notice='Endpoint Reference Map unavailable; prior numeric Picture ownership not inherited into sparse current context.'
    else:return None
    def text_relabel(t):
        return re.sub(r'<Picture\s+(\d+)>',lambda m:f'<Picture {translations[int(m[1])]}>' if int(m[1]) in translations else 'the prior reference',str(t),flags=re.I)
    def subjects(rows):
        out=[]
        for r in rows or []:
            if not isinstance(r,dict):continue
            v=dict(r);pics=[]
            for x in v.get('source_pictures') or []:
                try:n=int(x)
                except (TypeError,ValueError):continue
                if n in translations:pics.append(translations[n])
            v['source_pictures']=sorted(set(pics))
            for k in ('definition','description'):
                if k in v:v[k]=text_relabel(v[k])
            out.append(v)
        return out
    scene=dict(state.get('scene_contract') or {})
    for key in ('subjects','environment_subjects'):
        scene[key]=subjects(scene.get(key))
    for key in ('picture_roles','environment_references'):
        out=[]
        for r in scene.get(key) or []:
            if not isinstance(r,dict):continue
            try:n=int(r.get('picture'))
            except (TypeError,ValueError):continue
            if n in translations:
                v={**r,'picture':translations[n]}
                if 'description' in v:v['description']=text_relabel(v['description'])
                out.append(v)
        scene[key]=out
    state['scene_contract']=scene
    state['subject_contract']=subjects(state.get('subject_contract'))
    return notice
