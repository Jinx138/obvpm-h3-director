"""Neutral regressions for omitted participating cast identities."""
import copy
import json
import unittest
from test_rc16_contracts import nodes
from fixture_flavour import NEUTRAL_FLAVOUR, neutral_manifests


def fixture():
    cast = [
        {'character_id': 'C1', 'name': 'Alex', 'description': 'A person with curly hair',
         'refmod_visual': True, 'pictures': []},
        {'character_id': 'C2', 'name': 'Morgan', 'description': 'A person with short hair',
         'refmod_visual': True, 'pictures': [{'picture': 2, 'purpose': 'current outfit'}]},
        {'character_id': 'C3', 'name': 'Riley', 'description': 'A person wearing glasses',
         'refmod_visual': True, 'pictures': []},
    ]
    context = {'director_flavour': NEUTRAL_FLAVOUR, 'director_skill_manifests': neutral_manifests(),
               'direction': 'Alex and Morgan walk through a museum gallery.', 'duration_seconds': 7.0,
               'picture_slots': [1, 2], 'operation': 'new', 'continuity_states': {},
               'director_characters': cast,
               'reference_roles': {'direction_bindings': {}, 'user_overrides': {
                   '1': {'role': 'environment', 'label': 'gallery'},
                   '2': {'role': 'character', 'label': 'Morgan'}}}}
    analysis = {'asset_analysis': [{'picture': 1, 'primary_role': 'environment', 'label': 'gallery', 'description': 'A bright museum'},
                                  {'picture': 2, 'primary_role': 'character', 'label': 'Morgan', 'description': 'A blue jacket'}],
                'subjects': [{'subject': 1, 'kind': 'environment', 'name': 'Gallery', 'source_pictures': [1], 'description': 'A bright gallery'},
                             {'subject': 2, 'kind': 'person', 'character_id': 'C2', 'name': 'Morgan', 'source_pictures': [2], 'description': 'Blue jacket'}],
                'intent': {'shot_scale': 'medium', 'speech_request': {'mode': 'none', 'required': False}},
                'performance_tracks': [{'actor_id': 'C1', 'reference_subject': None, 'identity': 'Alex'},
                                       {'actor_id': 'C2', 'reference_subject': 2, 'identity': 'Morgan'}]}
    return analysis, context


def compose(analysis, context):
    _, prompt, normalized, stamped, _ = nodes.H3DirectorAnalysisCompose().compose_request(json.dumps(analysis), json.dumps(context))['result']
    return json.loads(normalized), stamped, prompt


def response(include_alex=True):
    defs = '<Subject 1> is the museum gallery from <Picture 1>.\n<Subject 2> is Morgan wearing the jacket from <Picture 2>.\n'
    ret = '<Subject 1> (appears in [Shot 1]): fully_preserved.\n<Subject 2> (appears in [Shot 1]): fully_preserved.\n'
    if include_alex:
        defs += '<Subject 3> is Alex, a person with curly hair.\n'
        ret += '<Subject 3> (appears in [Shot 1]): fully_preserved.\n'
    actor = '<Subject 3>' if include_alex else 'Alex'
    return f'''subject_definitions:
{defs}summary:
[reference generation] A museum visit.
retention_analysis:
{ret}detailed_description:
[Shot 1] In <Subject 1>, {actor} and <Subject 2> walk along the gallery.
overall_soundscape:
Quiet footsteps.
non_diegetic_music:
N/A'''


def validate(text, normalized, context):
    return nodes.H3DirectorResponseValidator().validate(text, json.dumps(normalized), context)[3]


class ParticipatingCastTests(unittest.TestCase):
    def test_missing_refmod_only_actor_restored_before_contract(self):
        a, c = fixture()
        original = copy.deepcopy(a)
        n, ctx, _ = compose(a, c)
        self.assertEqual(a, original)
        subjects = n['reference_contract']['allowed_subjects']
        self.assertEqual([(x['subject'], x.get('character_id'), x['source_pictures']) for x in subjects],
                         [(1, None, [1]), (2, 'C2', [2]), (3, 'C1', [])])
        self.assertEqual(n['performance_tracks'][0]['reference_subject'], 3)
        self.assertEqual(n['performance_tracks'][1]['reference_subject'], 2)
        self.assertEqual(n['subjects'][2]['director_description'], c['director_characters'][0]['description'])
        self.assertIn('Restored participating cast: C1 -> Subject 3', json.loads(ctx)['reference_binding_issues'])
        self.assertEqual(n['reference_contract']['required_picture_bindings'], [
            {'picture': 1, 'role': 'environment', 'subjects': [1]}, {'picture': 2, 'role': 'character', 'subjects': [2]}])
        self.assertTrue(validate(response(), n, ctx).startswith('PASS'))
        self.assertIn('Missing cast Subject 3 (Alex) definition', validate(response(False), n, ctx))

    def test_stale_analysis_without_cast_still_fails(self):
        a, c = fixture()
        n, ctx, _ = compose(a, c)
        n['subjects'] = [s for s in n['subjects'] if s.get('character_id') != 'C1']
        n['reference_contract']['allowed_subjects'] = [s for s in n['reference_contract']['allowed_subjects'] if s.get('character_id') != 'C1']
        n['performance_tracks'][0]['reference_subject'] = None
        self.assertIn('Active cast C1 (Alex) requires exactly one allowed Subject', validate(response(False), n, ctx))

    def test_existing_subject_and_missing_pointer_reused(self):
        a, c = fixture()
        a['subjects'].append({'subject': 7, 'kind': 'person', 'character_id': 'C1', 'name': 'Alex', 'source_pictures': []})
        n, _, _ = compose(a, c)
        self.assertEqual(n['performance_tracks'][0]['reference_subject'], 7)
        self.assertEqual([x['subject'] for x in n['subjects']], [1, 2, 7])

    def test_conflicting_track_does_not_invent_or_overwrite(self):
        a, c = fixture()
        a['performance_tracks'][0]['reference_subject'] = 1
        n, ctx, _ = compose(a, c)
        self.assertEqual([x['subject'] for x in n['subjects']], [1, 2])
        self.assertEqual(n['performance_tracks'][0]['reference_subject'], 1)
        self.assertIn('Active cast C1 (Alex) requires exactly one allowed Subject', validate(response(False), n, ctx))

    def test_unknown_actor_does_not_force_available_character(self):
        a, c = fixture()
        a['performance_tracks'][0]['actor_id'] = 'generic_actor'
        n, _, _ = compose(a, c)
        self.assertEqual([x['subject'] for x in n['subjects']], [1, 2])

    def test_dangling_subject_number_reserved(self):
        a, c = fixture()
        a['performance_tracks'][0]['reference_subject'] = 4
        n, _, _ = compose(a, c)
        self.assertEqual(n['performance_tracks'][0]['reference_subject'], 5)

    def test_reverse_asymmetry(self):
        a, c = fixture()
        c['director_characters'][0]['pictures'] = [{'picture': 2, 'purpose': 'current outfit'}]
        c['director_characters'][1]['pictures'] = []
        a['subjects'][1].update(character_id='C1', name='Alex')
        a['asset_analysis'][1]['label'] = 'Alex'
        c['reference_roles']['user_overrides']['2']['label'] = 'Alex'
        a['performance_tracks'][0]['reference_subject'] = 2
        a['performance_tracks'][1]['reference_subject'] = None
        n, _, _ = compose(a, c)
        self.assertEqual([(x.get('character_id'), x['source_pictures']) for x in n['reference_contract']['allowed_subjects']],
                         [(None, [1]), ('C1', [2]), ('C2', [])])

    def test_missing_picture_backed_cast(self):
        a, c = fixture()
        a['subjects'].pop()
        a['performance_tracks'][1]['reference_subject'] = None
        n, _, _ = compose(a, c)
        self.assertEqual([(x.get('character_id'), x['source_pictures']) for x in n['reference_contract']['allowed_subjects']],
                         [(None, [1]), ('C1', []), ('C2', [2])])


if __name__ == '__main__':
    unittest.main()
