"""Run against an installed Director, using its real parser and validator.

PYTHONPATH=/path/to/h3-prompt-composer/tests python test_nonlexical_dev12f.py
All scenes and identities are synthetic.
"""
import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from test_rc18_dialogue_authority import NAME, nodes, analyst, context

vocal = importlib.import_module(NAME + '.vocal_events')
validator = importlib.import_module(NAME + '.validator')
normalize = vocal.normalize_nonlexical_speaker_ids
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def data(**speech):
    a = analyst(speech_mode='none')
    a['intent']['speech_request'] = dict(mode='none', required=False, language='', intent='', utterances=[])
    a['intent']['speech_request'].update(speech)
    a['subjects'][0].update(character_id='C1', source_pictures=[1, 2])
    a['subjects'][1].update(character_id='C2', source_pictures=[])
    a['subjects'].append(dict(subject=3, kind='environment', source_pictures=[3], name='Room'))
    a['reference_contract'] = {'allowed_subjects': [
        dict(subject=1, source_pictures=[1, 2], character_id='C1', refmod_visual=True),
        dict(subject=2, source_pictures=[], character_id='C2', refmod_visual=True),
        dict(subject=3, source_pictures=[3])],
        'required_picture_bindings': []}
    return a


def prompt(body, sound='Quiet room tone.', summary='The shot continues.'):
    return ('subject_definitions:\n<Subject 1> is Aster from <Picture 1> and <Picture 2>.\n'
            '<Subject 2> is Bryn.\n<Subject 3> is the room from <Picture 3>.\n'
            'summary:\n[video continuation + reference generation] '+summary+'\n'
            'retention_analysis:\n<Subject 1> (appears in [Shot 1]): fully_preserved - known.\n'
            '<Subject 2> (appears in [Shot 1]): fully_preserved - known.\n'
            '<Subject 3> (appears in [Shot 1]): fully_preserved - known.\n'
            'detailed_description:\n[Shot 1] '+body+'\n'
            'overall_soundscape:\n'+sound+'\nnon_diegetic_music:\nN/A')


def run_live(p, a=None, direction='Aster sneezes and Bryn smiles.'):
    c = json.loads(context(direction))
    c.update(operation='extend', continuity={'start_endpoint': dict(frame_found=True, prompt_found=True, analysis_found=True)})
    return nodes.H3DirectorResponseValidator().validate(p, json.dumps(a or data()), json.dumps(c))


class StructuralTests(unittest.TestCase):
    def assert_fixed(self, body, expected=None, **kw):
        p = prompt(body, **kw)
        wanted = expected if expected is not None else p.replace(' (S1)', '')
        fixed, n = normalize(p, data())
        self.assertEqual(fixed, wanted)
        self.assertGreater(n, 0)
        self.assertEqual(normalize(fixed, data()), (fixed, 0))
        self.assertEqual(validator._speech_checks(fixed, data()['intent']['speech_request']), [])
        result = run_live(p)
        self.assertEqual(result[1], wanted)
        self.assertIn('PASS', result[3], result[3])
        self.assertNotIn('FAIL', result[3], result[3])
        self.assertIn('AUTO-NORMALIZED', result[3])

    def test_extend_possessive_and_subordinate_clause(self):
        self.assert_fixed("She looks at <Subject 1>'s face, which is off-screen. At 3 seconds, upon hearing <Subject 1> (S1) sneeze, <Subject 2>'s expression softens and she responds with a smile.")

    def test_no_vocabulary_dependency(self):
        for predicate in ('sneezes', 'clears his throat', 'coughs twice', 'makes an audible sound', 'breathes in', 'hums'):
            with self.subTest(predicate=predicate):
                self.assert_fixed('<Subject 1> (S1) '+predicate+'.')

    def test_other_section_marker(self):
        self.assert_fixed('<Subject 1> (S1) coughs.', sound='<Subject 1> (S1) audible cough.', summary='<Subject 1> (S1) reacts.')

    def test_unrelated_quotes_and_words(self):
        self.assert_fixed('A poster reads "Welcome". <Subject 1> (S1) sighs. The camera reveals a sign with words on it.')

    def test_multiple_orphans(self):
        body='<Subject 1> (S1) coughs. <Subject 2> (S2) smiles.'
        self.assert_fixed(body, prompt(body).replace(' (S1)', '').replace(' (S2)', ''))

    def test_valid_explicit_event_untouched(self):
        p=prompt('<Subject 1> (S1) gasps <d>[English] Ah...</d>.')
        self.assertEqual(normalize(p, data()), (p, 0))
        self.assertIn('PASS', run_live(p)[3])

    def test_no_marker_untouched(self):
        p=prompt('<Subject 1> sneezes.')
        self.assertEqual(normalize(p, data()), (p, 0))

    def test_explicit_and_orphan(self):
        body='<Subject 1> (S1) coughs. <Subject 2> (S1) gasps <d>[English] Ah...</d>.'
        self.assert_fixed(body, prompt(body).replace(' (S1)', '', 1))

    def test_trailing_orphan(self):
        body='<Subject 1> (S1) gasps <d>[English] Ah...</d>. <Subject 2> (S2) coughs.'
        self.assert_fixed(body, prompt(body).replace(' (S2)', ''))

    def test_same_clause_multiple_ids_stay_fail(self):
        p=prompt('<Subject 1> (S1) watches <Subject 2> (S2) say <d>[English] Hi.</d>.')
        self.assertEqual(normalize(p, data()), (p, 0))
        self.assertIn('FAIL', run_live(p)[3])

    def test_single_candidate_even_across_sentence_is_preserved(self):
        p=prompt('<Subject 1> (S1) takes a breath. <d>[English] Ah...</d>.')
        self.assertEqual(normalize(p, data()), (p, 0))

    def test_malformed_tags_remain_error(self):
        for body in ('<Subject 1> (S1) coughs. <d>Ah', '<Subject 1> (S1) coughs. <d>Ah</d>', '<Subject 1> (S1) coughs. <d>[English] <d>[English] Ah</d></d>'):
            p=prompt(body)
            self.assertEqual(normalize(p, data()), (p, 0))

    def test_local_quote_and_literal_marker_preserved(self):
        for body in ('<Subject 1> (S1) whispers "Wait."', 'The sign reads "(S1)".'):
            p=prompt(body)
            self.assertEqual(normalize(p, data()), (p, 0))

    def test_required_contracts_preserved(self):
        p=prompt('<Subject 1> (S1) coughs.')
        for a in (data(mode='preserve', required=True, utterances=['Aster: Wait.']), data(mode='invent', required=True), data(authority='user_direction'), data(unresolved_dialogue_events=[1])):
            self.assertEqual(normalize(p,a), (p,0))

    def test_actual_authority_reasserted_in_live_validator(self):
        p=prompt('<Subject 1> (S1) coughs.')
        res=run_live(p, data(), 'Aster says: "Wait."')
        self.assertIn('FAIL', res[3])
        self.assertIn('required speech has no canonical', res[3])
        self.assertIn('(S1)', res[1])

    def test_authorized_valid_event(self):
        p=prompt('<Subject 1> (S1) says <d>[English] Wait.</d>.')
        res=run_live(p,data(), 'Aster says: "Wait."')
        self.assertIn('PASS',res[3],res[3]); self.assertEqual(res[1],p)


if __name__=='__main__':unittest.main()
