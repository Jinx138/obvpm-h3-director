"""Read-only character context. Real H3 Picture numbers are global, not slot-local."""
import json
from .refmod_context import inspect_stack, _parse_state

TYPE = 'H3_DIRECTOR_CHARACTER_CONTEXT'
PURPOSES = ('identity anchor', 'current outfit', 'styling', 'body proportions', 'general reference')


def _bindings(saved, pictures, warnings, name):
    out = []
    raw = saved.get('pictures', []) if isinstance(saved, dict) else []
    if not isinstance(raw, list):
        return out
    for item in raw[:2]:
        if not isinstance(item, dict): continue
        try: n = int(item.get('picture'))
        except (ValueError, TypeError): continue
        if n not in pictures:
            warnings.append(f'{name}: Picture {n} is assigned but not connected to Character Context.')
            continue
        if any(x['picture'] == n for x in out):
            warnings.append(f'{name}: duplicate Picture {n}; used once.')
            continue
        purpose = str(item.get('purpose') or 'general reference')
        out.append({'picture': n, 'purpose': purpose if purpose in PURPOSES else 'general reference'})
    return out


def build_characters(mods=None, prompt_hint='', editor_state='{}', use_refmods=True, pictures=None, previews=True):
    pictures = {int(k):v for k,v in (pictures or {}).items() if v is not None}
    state_warnings=[]
    state = _parse_state(editor_state, state_warnings)
    ctx, _, ui = inspect_stack([] if mods is None else mods, prompt_hint, editor_state, True, with_previews=previews)
    warnings = state_warnings + [w for w in ctx['warnings'] if w != 'No active RefMods in the input stack.']
    errors = list(ctx['errors'])
    rows = ui['references']
    # The validated identity override in inspect_stack also gates saved bindings.
    candidates=[]
    for r in rows:
        saved = state.get(r['reference_id'], {}) if r['override_applied'] else {}
        # Do not import a distinct audio-member description into visual casting.
        visual_text = '\n'.join(dict.fromkeys(m['description'] for m in r['members'] if m['kind'] != 'audio' and m['description']))
        if visual_text and r['visual_active']:
            r['original_description'] = visual_text
            if not r['override_applied']: r['director_description'] = visual_text
        r['picture_bindings'] = _bindings(saved, pictures, warnings, r['name'])
        requested = str(saved.get('character_slot', 'auto'))
        if requested not in ('auto','none','1','2','3'): requested='auto'
        r['character_slot'] = requested
        r['assigned_slot'] = None
        if use_refmods and r['visual_active'] and r['role']=='character' and requested!='none':
            candidates.append(r)
    # Explicit picture-only slots are available even without a loaded RefMod.
    for slot in range(1,4):
        rid=f'picture_character_{slot}'
        saved=state.get(rid,{})
        if not isinstance(saved,dict): saved={}
        name=str(saved.get('name') or f'Picture Character {slot}')
        r={'reference_id':rid,'name':name,'original_name':f'Picture Character {slot}',
           'director_description':str(saved.get('description','')),'original_description':'',
           'role':'character','default_role':'character','visual_active':False,'audio_active':False,
           'voice_reference':False,'members':[],'fingerprints':{},'preview_count':0,'previews':[],
           'stack_tokens':0,'override_applied':bool(saved),'picture_only':True,
           'character_slot':str(slot),'assigned_slot':None,
           'picture_bindings':_bindings(saved,pictures,warnings,name)}
        rows.append(r)
        if r['picture_bindings']: candidates.append(r)
    slots={}
    for r in candidates:
        request=r['character_slot']
        if request=='auto': continue
        slot=int(request)
        if slot in slots:
            errors.append(f'Character slot {slot} assigned to both {slots[slot]["name"]} and {r["name"]}.')
        else: slots[slot]=r
    # Stable default independent of Picker ordering; explicit selections win.
    for r in sorted((r for r in candidates if r['character_slot']=='auto'),key=lambda x:(x['name'].casefold(),x['reference_id'])):
        free=next((i for i in range(1,4) if i not in slots),None)
        if free is None:
            warnings.append(f'{r["name"]}: no free Director character slot; not included in semantic context.')
        else: slots[free]=r
    owners={}
    outputs=[]
    for i in range(1,4):
        r=slots.get(i)
        if r is None:
            outputs.append({'schema_version':1,'active':False,'slot':i,'errors':errors[:]})
            continue
        r['assigned_slot']=i
        for b in r['picture_bindings']:
            n=b['picture']
            if n in owners: errors.append(f'Picture {n} assigned to both {owners[n]} and {r["name"]}.')
            owners[n]=r['name']
        if r['visual_active'] and not r['director_description'].strip():
            warnings.append(f'{r["name"]}: add a distinguishing Director description.')
        meta={'schema_version':1,'active':True,'slot':i,'character_id':f'C{i}',
              'name':r['name'],'director_description':r['director_description'],
              'refmod_id':None if r.get('picture_only') else r['reference_id'],
              'refmod_visual_active':bool(r['visual_active']),
              'picture_bindings':r['picture_bindings']}
        outputs.append({**meta,'images':{b['picture']:pictures[b['picture']] for b in r['picture_bindings']}})
    names=[r['name'].casefold() for r in slots.values()]
    if len(set(names))!=len(names): errors.append('Duplicate active character names; use unique Director names.')
    for out in outputs: out['errors']=errors[:]
    unused=sorted(set(pictures)-set(owners))
    if unused: warnings.append('Unassigned Character Context Pictures: '+', '.join(map(str,unused))+'. Route scene Pictures directly to Request Builder.')
    status='\n'.join([f'{"ERROR" if errors else "READY WITH WARNINGS" if warnings else "READY"} | {len(slots)} character(s)' + (' | AUDIO REFMODS ACTIVE' if ui['audio_warning'] else ''),
        *[f'C{i} | {r["name"]} | RefMod={r["visual_active"]} | Pictures: '+(', '.join(str(b['picture']) for b in r['picture_bindings']) or 'none') for i,r in sorted(slots.items())],
        *['ERROR: '+x for x in errors],*['WARNING: '+x for x in warnings],*['INFO: '+x for x in ctx['info']]])
    ui.update({'references':rows,'status':status,'available_pictures':sorted(pictures),'enabled':bool(use_refmods)})
    return outputs,status,ui


class H3DirectorCharacterContext:
    CATEGORY='obvpm/director'
    FUNCTION='build'
    OUTPUT_NODE=True
    RETURN_TYPES=(TYPE,TYPE,TYPE,'STRING')
    RETURN_NAMES=('character_1','character_2','character_3','status')
    DESCRIPTION='Semantic casting manager. Assign up to two global H3 Picture slots per character. Read-only RefMod inspection; no generation output or changes to weights.'
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'use_refmods':('BOOLEAN',{'default':True,'tooltip':'Include active visual RefMods in Director casting. Does not change generation.'}),
            'editor_state':('STRING',{'default':'{}','multiline':False,'tooltip':'Serialized casting editor state.'})},
            'optional':{'mods':('H3_REF_MODS',{'tooltip':'Branch from the final RefMod Picker. Connect Apply separately.'}),
              'prompt_hint':('STRING',{'forceInput':True,'tooltip':'Optional fallback for one unnamed description.'}),
              **{f'picture_{i}':('IMAGE',{'tooltip':f'Global H3 Picture {i} (ref_image_{i-1}). Connect the same image as H3. Assign it to a character in the editor.'}) for i in range(1,10)}}}
    def build(self,use_refmods=True,editor_state='{}',mods=None,prompt_hint='',**kwargs):
        pics={i:kwargs.get(f'picture_{i}') for i in range(1,10)}
        outs,status,ui=build_characters(mods,prompt_hint,editor_state,use_refmods,pics)
        return {'ui':{'character_context_ui':[json.dumps(ui,ensure_ascii=False)]},'result':(*outs,status)}
