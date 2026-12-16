"""Fixed reference sockets and deterministic native Picture mapping (dev06)."""
import base64
import hashlib
import io
import json
import math
import re
from PIL import Image
from .refmod_context import inspect_stack, _parse_state
from .character_contract import normalize_retention
from .vision_budget import TYPE as VISION_BUDGET_TYPE, PICTURE_MAX_PIXELS, normalize_vision_budget, limit_vision_image, normalize_vision_settings, deferred_vision_budget

TYPE='H3_DIRECTOR_REFERENCE_CONTEXT'
CAP=PICTURE_MAX_PIXELS
PURPOSES=('auto','identity anchor','current outfit','styling','body proportions','body detail','stance / pose','general reference')
SCENE_ROLES=('auto','environment','object','style','end_keyframe','target_perspective','storyboard','loose_reference','composition_anchor','first_frame','middle_frame')
BUNDLE_TYPE='OBVPM_BUNDLE'


def unpack_image_bundle(bundle):
    """Read the physical native ref_image_0..8 keys; never infer from dict order."""
    if not isinstance(bundle,dict):
        raise ValueError('Expected OBVPM h3_ref_images bundle (named dictionary).')
    if not bundle:
        return {}
    result={}
    for key,value in bundle.items():
        if not isinstance(key,str) or not re.fullmatch(r'ref_image_[0-8]',key):
            raise ValueError(f'Unexpected field {key!r} in h3_ref_images bundle. Connect the original image bundle, not extra_cond_in or a timeline bundle.')
        if value is not None:
            result[int(key[-1])+1]=value
    return result



def scale_picture(image, max_pixels=CAP):
    if not hasattr(image,'shape') or len(image.shape)!=4:
        raise ValueError('Expected ComfyUI IMAGE [B,H,W,C].')
    b,h,w,c=map(int,image.shape)
    if b!=1:
        raise ValueError(f'Each Picture socket expects one valid image, not a batch of {b} frames. Select one frame or make a composite image.')
    if min(h,w)<1 or c not in (1,3,4):
        raise ValueError('Each Picture socket expects a valid image with 1, 3 or 4 channels.')
    return limit_vision_image(image, max_pixels)


def preview(image):
    a=(image[0].detach().cpu().float().clamp(0,1)*255).byte().numpy()
    if a.shape[-1]==1: a=a[:,:,0]
    im=Image.fromarray(a).convert('RGB');im.thumbnail((256,256))
    buf=io.BytesIO();im.save(buf,format='JPEG',quality=78)
    return 'data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode('ascii')


# Targets are semantic groups, never derived from physical socket numbers in v2.
TARGET_PURPOSES={
    'auto':('auto',),
    **{f'C{i}':PURPOSES for i in range(1,4)},
    'scenery':('environment','spatial layout','lighting','scenery detail','general reference'),
    **{f'P{i}':('product identity','product detail','packaging','material / finish','general reference') for i in range(1,4)},
    'prop':('object identity','object detail','placement','general reference'),
    'composition':('composition_anchor','loose_reference','spatial arrangement','target_perspective'),
    'frame':('first_frame','middle_frame','end_keyframe','storyboard'),
    'style':('style','color palette','lighting','loose_reference'),
    'other':('general reference','custom','loose_reference'),
}
LEGACY_TARGETS={'environment':('scenery','environment'),'object':('prop','object identity'),
    'style':('style','style'),'end_keyframe':('frame','end_keyframe'),'target_perspective':('composition','target_perspective'),
    'storyboard':('frame','storyboard'),'loose_reference':('composition','loose_reference'),
    'composition_anchor':('composition','composition_anchor'),'first_frame':('frame','first_frame'),'middle_frame':('frame','middle_frame')}

def picture_fingerprint(image):
    # Hash original pixels (not JPEG previews or scaled LLM images). No pixels in state.
    a=image.detach().cpu().contiguous()
    import torch
    h=hashlib.sha256(str((tuple(a.shape),str(a.dtype))).encode())
    h.update(memoryview(a.view(torch.uint8).numpy()).cast('B'))
    return h.hexdigest()

def normalize_item(opts):
    opts=opts if isinstance(opts,dict) else {}
    target=opts.get('target','auto')
    if not isinstance(target,str) or target not in TARGET_PURPOSES:target='auto'
    purpose=opts.get('purpose','auto')
    if not isinstance(purpose,str) or purpose not in TARGET_PURPOSES[target]:purpose=TARGET_PURPOSES[target][0]
    result={'target':target,'purpose':purpose,'label':str(opts.get('label') or '').strip(), 'retention':normalize_retention(opts.get('retention'))}
    if purpose=='middle_frame':result['position_percent']=opts.get('position_percent',50)
    return result

def legacy_item(slot,opts):
    opts=opts if isinstance(opts,dict) else {}
    if slot<=6:target,purpose=f'C{(slot+1)//2}',opts.get('purpose','auto')
    else:
        role=opts.get('role','environment' if slot==7 else 'auto')
        role={'keyframe':'end_keyframe','composition':'storyboard','generic':'auto'}.get(role,role)
        target,purpose=LEGACY_TARGETS.get(role,('auto','auto'))
    return normalize_item({**opts,'target':target,'purpose':purpose})

def item_role(target,purpose):
    if target in ('C1','C2','C3'):return 'character'
    if purpose in SCENE_ROLES and purpose!='auto':return purpose
    if target=='scenery':return 'environment'
    if target.startswith('P') or target=='prop':return 'object'
    if target=='style':return 'style'
    if target=='composition':return 'composition_anchor'
    return 'auto'


def build_context(mods=None,prompt_hint='',editor_state='{}',use_refmods=True,pictures=None,previews=True,vision_budget=None):
    budget=normalize_vision_settings(vision_budget)
    deferred=deferred_vision_budget(budget)
    warnings=[];errors=[];state=_parse_state(editor_state,warnings)
    ctx,_,ui=inspect_stack([] if mods is None else mods,prompt_hint,editor_state,True,with_previews=previews and use_refmods)
    warnings.extend(w for w in ctx['warnings'] if w!='No active RefMods in the input stack.')
    if use_refmods: errors.extend(ctx['errors'])
    else: warnings.extend(ctx['errors'])
    if not use_refmods and any(r['visual_active'] for r in ui['references']):
        warnings.append('Visual RefMods are still active in the generation stack; use_refmods only disables Director semantics.')
    # Raw stack inspection supplies diagnostics only when Director RefMods are OFF.
    # Keep overrides in editor_state; never export disabled RefMods as effective UI rows.
    rows=ui['references'] if use_refmods else []; assigned={}; auto=[]
    for r in rows:
        saved=state.get(r['reference_id'],{}) if r['override_applied'] else {}
        text='\n'.join(dict.fromkeys(m['description'] for m in r['members'] if m['kind']!='audio' and m['description']))
        if r['visual_active'] and text:
            r['original_description']=text
            if not r['override_applied']:r['director_description']=text
        slot=str(saved.get('character_slot','auto'));slot=slot if slot in ('auto','none','1','2','3') else 'auto'
        r.update(character_slot=slot,assigned_slot=None,retention=normalize_retention(saved.get('retention')))
        if not(use_refmods and r['visual_active'] and r['role']=='character' and slot!='none'):continue
        if slot=='auto':auto.append(r);continue
        n=int(slot)
        if n in assigned:errors.append(f'Character {n} has two explicitly assigned RefMods.')
        else:assigned[n]=r
    for r in sorted(auto,key=lambda x:(x['name'].casefold(),x['reference_id'])):
        n=next((i for i in range(1,4) if i not in assigned),None)
        if n is None:warnings.append(f'{r["name"]}: no free character slot; not included in Director casting.')
        else:assigned[n]=r
    # Non-character visual RefMods remain visible; dev06 does not invent H3 labels for them.
    if use_refmods:
        for r in rows:
            if r['visual_active'] and r['role']!='character':warnings.append(f'{r["name"]}: non-character RefMod is not included in the Director cast.')
    pictures={int(k):v for k,v in (pictures or {}).items() if v is not None}
    if any(n<1 or n>9 for n in pictures):raise ValueError('Picture slots must be 1–9.')
    images={};mapping=[];sizing=[];ui_map=[]
    legacy=state.get('_picture_schema')!=2
    slot_options=state.get('_picture_options',{})
    if not isinstance(slot_options,dict):slot_options={}
    items=state.get('_picture_items',{}) if not legacy else {}
    if not isinstance(items,dict):items={}
    items=dict(items); occurrences={}
    for label,slot in enumerate(sorted(pictures),1):
        try:im,dim=scale_picture(pictures[slot], 0 if deferred else budget['picture_max_pixels'])
        except ValueError as e:raise ValueError(f'picture_{slot}: {e}') from e
        images[label]=im
        fp=picture_fingerprint(pictures[slot]);occurrences[fp]=occurrences.get(fp,0)+1
        identity=fp+':'+str(occurrences[fp])
        opts=legacy_item(slot,slot_options.get(str(slot),{})) if legacy else normalize_item(items.get(identity,{}))
        if legacy:items[identity]=opts
        target=opts['target'];purpose=opts['purpose']
        char=int(target[1]) if target in ('C1','C2','C3') else None
        role=item_role(target,purpose)
        if purpose=='auto' and char:purpose='general reference' if char in assigned else ('identity anchor' if not any(x['character_slot']==char for x in mapping) else 'general reference')
        row={'input_slot':slot,'picture':label,'character_slot':char,'role':role,'purpose':purpose,'label':opts['label'] if not char else '',
             'target':target,'reference_key':identity,'retention':opts['retention']}
        if opts['label']:row['hint']=opts['label']
        if purpose=='body detail' and not opts['label']:warnings.append(f'Picture {label}: body detail needs a description of the body part and relevant features.')
        if role=='middle_frame':
            value=opts.get('position_percent',50)
            if value is not None:
                try: value=float(value)
                except (ValueError,TypeError): raise ValueError(f'picture_{slot}: Middle frame position must be 10–90 percent or Auto.')
                if not math.isfinite(value) or not 10<=value<=90:raise ValueError(f'picture_{slot}: Middle frame position must be 10–90 percent or Auto.')
            row['position_percent']=value
        mapping.append(row);sizing.append({'source':f'picture_{label}','input_slot':slot,**dim})
        u={**row,**dim,'editor_options':opts}
        if previews:
            try:u['preview']=preview(im)
            except Exception as e:warnings.append(f'picture_{slot}: preview unavailable ({e}).')
        ui_map.append(u)
    if auto and any(r['character_slot'] for r in mapping) and len({r['character_slot'] for r in mapping if r['character_slot']}|set(assigned))>1:
        warnings.append('Automatic RefMod assignment uses free Character slots, not image recognition. Use Edit RefMods to confirm mixed-character ownership.')
    if any(n>1 for n in occurrences.values()):warnings.append('Identical Pictures are distinguished by occurrence order; use different images if their individual roles must survive reordering.')
    if legacy and mapping:warnings.append('Legacy Picture roles migrated. Save the workflow after execution to persist image-based assignments.')
    characters=[];names=set()
    for n in range(1,4):
        refs=[r for r in mapping if r['character_slot']==n];r=assigned.get(n)
        key=f'picture_character_{n}';saved=state.get(key,{});saved=saved if isinstance(saved,dict) else {}
        if r:r['assigned_slot']=n
        fallback={'reference_id':key,'name':str(saved.get('name') or f'Character {n}'),'original_name':f'Character {n}',
          'director_description':str(saved.get('description','')),'original_description':'','role':'character','default_role':'character',
          'visual_active':False,'audio_active':False,'voice_reference':False,'members':[],'fingerprints':{},'preview_count':0,'previews':[],
          'stack_tokens':0,'override_applied':bool(saved),'retention':normalize_retention(saved.get('retention')),'picture_only':True,'character_slot':str(n),'assigned_slot':n if refs and not r else None}
        rows.append(fallback)
        active=r or (fallback if refs else None)
        if active is None:continue
        name=active['name']
        if name.casefold() in names:errors.append('Duplicate character names; choose distinct names.')
        names.add(name.casefold())
        for x in refs:
            x['label']=name
            next(y for y in ui_map if y['input_slot']==x['input_slot'])['label']=name
        characters.append({'character_id':f'C{n}','name':name,'description':active['director_description'],'refmod_visual':bool(r),
                           'pictures':[{'picture':x['picture'],'purpose':x['purpose'],**({'hint':x['hint']} if x.get('hint') else {}),**({'retention':x['retention']} if x['retention']!='auto' else {})} for x in refs],
                           'name_is_placeholder':not r and name==f'Character {n}'})
        marker=normalize_retention(active.get('retention'))
        selected={x['retention'] for x in refs if x['retention']!='auto'}
        if marker!='auto':characters[-1]['retention']=marker
        elif len(selected)==1:characters[-1]['retention']=next(iter(selected))
        elif len(selected)>1:warnings.append(f'{name}: mixed Picture retention; Director combines trait-level instructions in one Subject marker.')
    status='\n'.join([f'{"ERROR" if errors else "READY WITH WARNINGS" if warnings else "READY"} | {len(characters)} character(s) | {len(mapping)} picture(s)',
        *[f'picture_{r["input_slot"]} -> <Picture {r["picture"]}> | {r["label"] or r["role"]} | {r["purpose"]}' for r in mapping],
        *(['INFO: Vision profile resolved with all boundary frames at Request Builder.'] if deferred else []),
        *['ERROR: '+x for x in errors],*['WARNING: '+x for x in warnings],*['INFO: '+x for x in ctx['info']]])
    payload={'schema':'h3_director_reference_context','schema_version':1,'images':images,'characters':characters,'reference_map':mapping,'vision_sizing':sizing,'vision_budget':budget,'errors':errors,'warnings':warnings}
    ui.update(status=status,enabled=bool(use_refmods),references=rows,reference_map=ui_map,characters=characters,picture_options=slot_options, picture_schema=2, migrated_items=items if legacy else None, migration_source=editor_state if legacy else None)
    return payload,status,ui


class H3DirectorContextPrepare:
    CATEGORY='obvpm/director';FUNCTION='build';OUTPUT_NODE=True
    RETURN_TYPES=(TYPE,'STRING');RETURN_NAMES=('reference_context','status')
    DESCRIPTION='Prepare Picture and optional RefMod references for Director vision, without requiring OBVPM. Assign roles in Edit Pictures or Edit RefMods; branch identical references to native H3. Empty slots compact to consecutive Picture labels.'
    @classmethod
    def INPUT_TYPES(cls):
        return {'required':{'use_refmods':('BOOLEAN',{'default':True,'tooltip':'Use visual RefMods for Director casting only. This does not enable, disable or alter native H3 RefMod weights.'}),
            'editor_state':('STRING',{'default':'{"_picture_schema":2}','multiline':False,'tooltip':'Saved reference roles, hints, purposes and retention. Use the Edit Pictures / Edit RefMods dialogs rather than editing this JSON manually.'})},
            'optional':{'mods':('H3_REF_MODS',{'tooltip':'Optional final RefMod Picker stack. In the portable OBVPM workspace use Set_mods / Get_mods; keep the native H3 Apply branch connected. Prefer audio_weight = 0.'}),
             'prompt_hint':('STRING',{'forceInput':True,'tooltip':'Optional fallback description for a single RefMod when its own hint is missing.'}),
             **{f'picture_{i}':('IMAGE',{'tooltip':f'Physical input {i}. Assign its role in Edit Pictures; branch the same image to the matching native H3 reference slot. Check the compact Picture label in Reference Map.'}) for i in range(1,10)},
             'ref_images_bundle':(BUNDLE_TYPE,{'tooltip':'Optional legacy OBVPM h3_ref_images input. Leave disconnected in Vanilla. Use either the bundle or manual Pictures, never both. For a compact OBVPM node use Context Prepare · Bundle.'}),
             'vision_budget':(VISION_BUDGET_TYPE,{'tooltip':'Optional H3 Director Vision Budget. Disconnected preserves the original 1 MP Picture / 0.25 MP boundary limits. Not a model vision-token budget.'})}}
    def build(self,use_refmods=True,editor_state='{}',mods=None,prompt_hint='',ref_images_bundle=None,vision_budget=None,**kwargs):
        pictures={i:kwargs.get(f'picture_{i}') for i in range(1,10)}
        source='Manual Pictures'
        if ref_images_bundle is not None:
            if any(v is not None for v in pictures.values()):
                raise ValueError('Choose one reference source: disconnect manual Picture inputs when using ref_images_bundle.')
            pictures=unpack_image_bundle(ref_images_bundle);source='OBVPM Bundle'
        p,s,u=build_context(mods,prompt_hint,editor_state,use_refmods,pictures,vision_budget=vision_budget)
        u['reference_source']=source
        return {'ui':{'context_prepare_ui':[json.dumps(u,ensure_ascii=False)]},'result':(p,s)}


class H3DirectorContextPrepareBundle(H3DirectorContextPrepare):
    """Compact fixed-socket alternative: no manual IMAGE sockets."""
    DESCRIPTION='Prepare the same h3_ref_images bundle as native H3. Fixed compact sockets; the Reference Map uses consecutive native Picture labels.'
    @classmethod
    def INPUT_TYPES(cls):
        spec=super().INPUT_TYPES()
        bundle=spec['optional'].pop('ref_images_bundle')
        spec['required']={'ref_images_bundle':(bundle[0], {'tooltip':'Connect Get_h3_ref_images directly. Use the same native H3 picture bundle; execute Prepare and check the Reference Map after edits.'}),**spec['required']}
        spec['optional']={k:v for k,v in spec['optional'].items() if not k.startswith('picture_')}
        return spec
    def build(self,ref_images_bundle=None,**kwargs):
        if ref_images_bundle is None:raise ValueError('Connect the OBVPM h3_ref_images bundle.')
        return super().build(ref_images_bundle=ref_images_bundle,**kwargs)

