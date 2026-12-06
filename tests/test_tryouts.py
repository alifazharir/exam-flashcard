"""Regresi tryout. Jalankan python -m unittest discover -s tests dari folder proyek."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import library, tryouts


class TryoutTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        database = patch.object(library, 'DB', Path(temp.name) / 'exam.sqlite3')
        database.start()
        self.addCleanup(database.stop)
        clock = patch.object(tryouts, 'now_ms', return_value=1_800_000_000_000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)

        # Create a deck and progress with the original schema before the upgrade.
        library.initialize()
        questions = [dict(number=n, page=1, key=key, image='image') for n, key in enumerate(['A','B','C',''], 1)]
        self.deck = library.create('student', 'Latihan PAI', 'pdf', questions)
        self.progress = library.initial(4)
        self.progress.update(position=2, seen=[0,1])
        library.save('student', self.deck, dict(revision=0, progress=self.progress))
        tryouts.initialize()

    def start(self, **config):
        return tryouts.start('student', self.deck, config)['id']

    def test_manual_result_review_and_existing_flashcards(self):
        exam = self.start(minutes=None)
        initial = tryouts.get('student', exam)
        self.assertIsNone(initial['deadline'])
        self.assertNotIn('result', initial)
        self.assertNotIn('keys', initial)
        self.assertTrue(all('key' not in q for q in initial['questions']))
        payload = dict(revision=0, position=2, answers=['A','A','','E'])
        saved = tryouts.update('student', exam, payload)
        self.assertNotIn('result', saved)
        self.assertEqual(tryouts.update('student', exam, payload)['revision'], saved['revision'])
        # Correct the original package after the exam begins.
        library.save('student', self.deck, dict(revision=1, progress=self.progress, keys=['E','E','E','E']))
        done = tryouts.update('student', exam, {'revision':saved['revision']}, submit=True)
        self.assertEqual(done['result'], dict(correct=1,wrong=1,blank=1,excluded=1,graded=3,score=33.33))
        self.assertEqual(done['keys'], ['A','B','C',''])
        self.assertEqual(done['reason'], 'submitted')
        again = tryouts.update('student', exam, dict(revision=0,position=0,answers=['E']*4))
        self.assertEqual(again['answers'], payload['answers'])
        self.assertEqual(again['result'], done['result'])
        tryouts.initialize()
        self.assertEqual(tryouts.get('student', exam)['result'], done['result'])
        self.assertEqual(library.get('student', self.deck)['progress'], self.progress)
        self.assertEqual(len(tryouts.modes('student', self.deck)['history']), 1)
        self.assertNotEqual(self.start(minutes=None), exam)

    def test_template_deadline_survives_reopen_and_rejects_late_answers(self):
        template = tryouts.save_template('student', dict(name='Ujian PAI', minutes=180))
        exam = self.start(templateId=template['id'])
        state = tryouts.get('student', exam)
        self.assertEqual(state['deadline']-state['started'], 3*60*60*1000)
        self.assertEqual(state['templateName'], 'Ujian PAI')
        self.clock.return_value += 30_000
        self.assertEqual(self.start(minutes=60), exam)
        tryouts.save_template('student', dict(name='Ujian PAI', minutes=5))
        self.assertEqual(len(tryouts.templates('student')), 1)
        tryouts.update('student', exam, dict(revision=0,position=1,answers=['A','','','']))
        self.clock.return_value = state['deadline']
        result = tryouts.update('student', exam, dict(revision=1,position=1,answers=['A','B','C','']))
        self.assertEqual((result['minutes'],result['finished'],result['reason']), (180,state['deadline'],'expired'))
        self.assertEqual(result['result']['correct'], 1)
        self.assertEqual(result['result']['blank'], 2)
        next_exam = self.start(templateId=template['id'])
        self.assertEqual(tryouts.get('student', next_exam)['minutes'], 5)

    def test_history_finalizes_closed_timed_exam(self):
        exam = self.start(minutes=1)
        self.clock.return_value += 65_000
        mode = tryouts.modes('student', self.deck)
        self.assertIsNone(mode['active'])
        self.assertEqual(mode['history'][0]['id'], exam)
        self.assertEqual(mode['history'][0]['score'], 0)
        self.assertEqual(mode['history'][0]['reason'], 'expired')

    def test_validation_conflicts_and_profiles(self):
        template = tryouts.save_template('student', dict(name='PAI', minutes=180))
        for minutes in (0, True, -1, 1441, '180'):
            with self.subTest(minutes=minutes), self.assertRaises(ValueError):
                self.start(minutes=minutes)
        exam = self.start(minutes=60)
        tryouts.update('student', exam, dict(revision=0,position=1,answers=['B','','','']))
        with self.assertRaises(library.Conflict):
            tryouts.update('student', exam, dict(revision=0,position=1,answers=['C','','','']))
        with self.assertRaises(library.Conflict):
            tryouts.update('student', exam, dict(revision=0), submit=True)
        with self.assertRaises(ValueError):
            tryouts.update('student', exam, dict(revision=1,position=1,answers=['F','','','']))
        self.assertEqual(tryouts.templates('other'), [])
        with self.assertRaises(KeyError):
            tryouts.get('other', exam)
        with self.assertRaises(KeyError):
            tryouts.modes('other', self.deck)
        other = library.create('other','Paket','pdf',[dict(number=1, key='A')])
        with self.assertRaises(ValueError):
            tryouts.start('other', other, dict(templateId=template['id']))

    def test_unkeyed_package(self):
        library.save('student', self.deck, dict(revision=1, progress=self.progress, keys=['']*4))
        self.assertEqual(tryouts.modes('student', self.deck, count_keys=True)['gradable'], 0)
        with self.assertRaises(ValueError):
            self.start(minutes=60)
        self.assertIsNone(tryouts.modes('student', self.deck)['active'])


if __name__ == '__main__':
    unittest.main()
