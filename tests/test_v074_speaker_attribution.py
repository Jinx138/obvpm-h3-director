"""v0.7.4: bounded, late marker attribution; synthetic dialogue only."""
import unittest
from test_rc17_speaker_ids import NAME, prompt
from importlib import import_module
checks = import_module(NAME + '.validator')._speech_checks

class LateSpeakerAttribution(unittest.TestCase):
    def check(self, body, quotes, ok=True):
        req = {'required':True,'mode':'preserve','authority':'user_direction',
               'utterances':quotes,'language_authority':'user_direction','language':'English'}
        findings=checks(prompt(body),req,{'aster':3,'bryn':7})
        if ok: self.assertEqual(findings,[])
        else: self.assertTrue(findings,body)

    def test_listener_not_speaker(self):
        self.check('<Subject 7> waits. At 04.000, <Subject 3> turns her head toward <Subject 7> with a relaxed, genuine smile and (S1) says, <d>[English] Finally.</d>', ['Aster: Finally.'])
    def test_stage_without_listener(self):
        self.check('<Subject 3> waits. At 2.0s, <Subject 7> turns her head slightly toward the cushion and (S1) says, <d>[English] Thanks.</d>', ['Bryn: Thanks.'])
    def test_repeated_speaker(self):
        self.check('<Subject 3> turns toward <Subject 7> and (S1) says, <d>[English] Hello.</d>. <Subject 7> smiles and (S2) replies, <d>[English] Hi.</d>. <Subject 3> looks up and (S1) asks, <d>[English] Ready?</d>', ['Aster: Hello.','Bryn: Hi.','Aster: Ready?'])
    def test_wrong_speaker(self):
        self.check('<Subject 3> turns toward <Subject 7> and (S1) says, <d>[English] Hi.</d>', ['Bryn: Hi.'],False)
    def test_ambiguity(self):
        for lead in ('<Subject 3> and <Subject 7> smile and (S1) say, ', '<Subject 3> looks at <Subject 7> who smiles and (S1) says, ', '<Subject 3> turns toward <Subject 7>. Then someone (S1) says, '):
            self.check(lead+'<d>[English] Hi.</d>', ['Aster: Hi.'],False)
    def test_speaker_id_collision(self):
        self.check('<Subject 3> turns toward <Subject 7> and (S1) says, <d>[English] Hello.</d>. <Subject 7> smiles and (S1) replies, <d>[English] Hi.</d>', ['Aster: Hello.','Bryn: Hi.'],False)
    def test_wording_and_order(self):
        self.check('<Subject 3> turns toward <Subject 7> and (S1) says, <d>[English] Changed.</d>', ['Aster: Original.'],False)
    def test_split_stays_strict(self):
        self.check('<Subject 3> smiles and (S1) says, <d>[English] First.</d>. <Subject 3> smiles and (S1) says, <d>[English] Second.</d>', ['Aster: First. Second.'],False)
