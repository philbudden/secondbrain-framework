import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import contextlib
import io
from datetime import date
from pathlib import Path
from unittest.mock import patch

root = Path(__file__).resolve().parents[1]
tool = root / 'tools' / 'dtm.py'
if not tool.exists(): tool = root / 'framework' / 'tools' / 'dtm.py'
spec = importlib.util.spec_from_file_location('dtm', tool)
dtm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dtm)

class Operations(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        (root / 'daily').mkdir()
        (root / 'dtm').mkdir()
        self.old = dtm.ROOT, dtm.DAILY, dtm.LOG
        dtm.ROOT, dtm.DAILY, dtm.LOG = root, root / 'daily', root / 'log.md'
        self.day = date(2026, 12, 12)
        self.note = dtm.note_path(self.day)
        self.note.write_text('''---\ntype: daily-note\ndate: 2026-12-12\nstatus: open\n---\n\n## Previous Day\n\n## Focus\n\n## Blockers\n\n## Personal To-Do\n\n- [ ] Parent\n  - [x] Done\n  - [ ] Final\n\n## Professional To-Do\n\n## Schedule & Recurring\n\n## Notes & Activity\n\n## Decisions\n\n## References\n\n## Open Questions\n''')
    def tearDown(self):
        dtm.ROOT, dtm.DAILY, dtm.LOG = self.old
        self.temp.cleanup()
    def patch(self, changes, **extra):
        return {'snapshot': dtm.snapshot(self.note.read_text()), 'changes': changes, **extra}
    def cli(self, *args):
        (dtm.ROOT/'tools').mkdir(exist_ok=True)
        shutil.copy2(tool, dtm.ROOT/'tools/dtm.py')
        return subprocess.run([sys.executable,str(dtm.ROOT/'tools/dtm.py'),*args],capture_output=True,text=True)
    def test_complete_exact_atomic_reconciliation_and_replay(self):
        original = self.note.read_text()
        expected = dtm.snapshot(original)
        self.assertEqual(dtm.complete_task(self.day,expected,'Final',None,None,'Finished checklist'),0)
        after = self.note.read_text()
        self.assertIn('- [x] Parent\n  - [x] Done\n  - [x] Final',after)
        self.assertIn('Finished checklist',after)
        with self.assertRaisesRegex(dtm.DTMError,'Stale snapshot'):
            dtm.complete_task(self.day,expected,'Final',None,None,'Finished checklist')
        self.assertEqual(self.note.read_text(),after)
        dtm.complete_task(self.day,dtm.snapshot(after),'Final',None,None,'Finished checklist')
        self.assertEqual(self.note.read_text(),after)
    def test_complete_duplicate_candidates_and_disambiguation(self):
        self.note.write_text(self.note.read_text().replace('## Professional To-Do\n\n','## Professional To-Do\n\n- [ ] Final\n\n'))
        before = self.note.read_bytes()
        result = self.cli('complete','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final')
        self.assertEqual(result.returncode,2)
        self.assertIn('Ambiguous task',result.stderr)
        self.assertIn('Personal To-Do',result.stderr)
        self.assertIn('Professional To-Do',result.stderr)
        self.assertEqual(self.note.read_bytes(),before)
        # A caller-chosen ancestor is no longer accepted silently: the command
        # lists the candidates, returns a confirmation token and writes nothing.
        result = self.cli('complete','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent')
        self.assertEqual(result.returncode,3,result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'],'disambiguation-required')
        self.assertEqual(response['wording'],'Final')
        self.assertEqual(sorted([candidate['section'] for candidate in response['candidates']]),['Personal To-Do','Professional To-Do'])
        self.assertTrue(response['confirm'])
        self.assertIn('Ask the user',response['instruction'])
        self.assertEqual(self.note.read_bytes(),before)
        bad = self.cli('complete','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent','--confirm','0'*32)
        self.assertEqual(bad.returncode,2)
        self.assertIn('invalid or stale',bad.stderr)
        self.assertEqual(self.note.read_bytes(),before)
        result = self.cli('complete','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent','--confirm',response['confirm'])
        self.assertEqual(result.returncode,0,result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['status'],'updated')
        self.assertEqual(written['ambiguous_selection']['chosen']['path'],['Parent','Final'])
        self.assertEqual(written['ambiguous_selection']['rejected'][0]['path'],['Final'])
        self.assertIn('  - [x] Final',self.note.read_text())
        self.assertIn('- [ ] Final',dtm.section(self.note.read_text(),'Professional To-Do'))
    def test_complete_disambiguation_token_is_bound_to_snapshot_and_candidates(self):
        self.note.write_text(self.note.read_text().replace('## Professional To-Do\n\n','## Professional To-Do\n\n- [ ] Final\n\n'))
        expected = dtm.snapshot(self.note.read_text())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(dtm.complete_task(self.day,expected,'Final','Personal To-Do',['Parent'],None),3)
        token = json.loads(out.getvalue())['confirm']
        # A different snapshot (note changed afterwards) invalidates the token.
        self.note.write_text(self.note.read_text().replace('## Focus\n\n','## Focus\n\nchanged\n\n'))
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError,'Stale snapshot'):
            dtm.complete_task(self.day,expected,'Final','Personal To-Do',['Parent'],None,confirm=token)
        self.assertEqual(self.note.read_bytes(),before)
        # With a fresh snapshot the old token no longer matches: candidates must be re-listed.
        fresh = dtm.snapshot(self.note.read_text())
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(dtm.complete_task(self.day,fresh,'Final','Personal To-Do',['Parent'],None),3)
        new_token = json.loads(out.getvalue())['confirm']
        self.assertNotEqual(token,new_token)
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError,'invalid or stale'):
            dtm.complete_task(self.day,fresh,'Final','Personal To-Do',['Parent'],None,confirm=token)
        self.assertEqual(self.note.read_bytes(),before)
        self.assertEqual(dtm.complete_task(self.day,fresh,'Final','Personal To-Do',['Parent'],None,confirm=new_token),0)
        self.assertIn('  - [x] Final',self.note.read_text())
    def test_complete_unambiguous_wording_skips_confirmation(self):
        expected = dtm.snapshot(self.note.read_text())
        self.assertEqual(dtm.complete_task(self.day,expected,'Final',None,None,None),0)
        self.assertIn('- [x] Final',self.note.read_text())
    def test_apply_duplicate_wording_requires_alternatives_considered(self):
        self.note.write_text(self.note.read_text().replace(
            '  - [ ] Final', '  - [ ] Final\n- [ ] Second checklist\n  - [ ] Final', 1))
        before = self.note.read_text()
        base = {'type':'complete-task','section':'Personal To-Do','path':['Parent','Final']}
        with self.assertRaisesRegex(dtm.DTMError,'alternatives_considered'):
            dtm.apply_changes(self.day,self.patch([dict(base)]))
        self.assertEqual(before,self.note.read_text())
        wrong = dict(base,alternatives_considered=[{'section':'Personal To-Do','path':['Wrong','Final']}])
        with self.assertRaisesRegex(dtm.DTMError,'does not list exactly'):
            dtm.apply_changes(self.day,self.patch([wrong]))
        malformed = dict(base,alternatives_considered=[{'section':'Personal To-Do','path':['Second checklist']}])
        with self.assertRaises(dtm.DTMError):
            dtm.apply_changes(self.day,self.patch([malformed]))
        self.assertEqual(before,self.note.read_text())
        confirmed = dict(base,alternatives_considered=[{'section':'Personal To-Do','path':['Second checklist','Final']}])
        dtm.apply_changes(self.day,self.patch([confirmed]))
        after = self.note.read_text()
        self.assertIn('- [x] Parent\n  - [x] Done\n  - [x] Final',after)
        self.assertIn('- [ ] Second checklist\n  - [ ] Final',after)
    def test_morning_narrow_partial_and_sparse_evidence(self):
        previous=dtm.note_path(self.day.replace(day=11))
        previous.write_text('## Notes & Activity\n\n<!-- Nothing recorded -->\n\n## Decisions\n')
        recap=dtm.previous_recap(previous.read_text())
        self.assertEqual(recap['sections']['Notes & Activity'],[])
        self.assertIn('not evidence that no work happened',recap['note'])
        self.note.write_text(self.note.read_text().replace('## Previous Day\n\n','## Previous Day\n\nPrevious note: [[daily/2026-12-11]]\n\n'))
        dtm.prepare_morning(self.day,dtm.snapshot(self.note.read_text()),'No substantive outcomes were recorded in the available recap.',None)
        self.assertEqual(dtm.morning_focus_state(self.note.read_text()),'unset')
        self.assertIn('No substantive outcomes were recorded',self.note.read_text())
        dtm.prepare_morning(self.day,dtm.snapshot(self.note.read_text()),None,[])
        self.assertEqual(dtm.morning_focus_state(self.note.read_text()),'intentionally-empty')
        before=self.note.read_bytes()
        dtm.prepare_morning(self.day,dtm.snapshot(self.note.read_text()),'Overwrite attempt',['Parent'])
        self.assertEqual(before,self.note.read_bytes())
    def test_morning_cli_recap_only_focus_only_and_stale(self):
        dtm.note_path(self.day.replace(day=11)).write_text('## Notes & Activity\n')
        self.note.write_text(self.note.read_text().replace('## Previous Day\n\n','## Previous Day\n\nPrevious note: [[daily/2026-12-11]]\n\n'))
        expected=dtm.snapshot(self.note.read_text())
        original=self.note.read_bytes()
        invalid=self.cli('morning','--date',str(self.day),'--snapshot',expected,'--summary','')
        self.assertEqual(invalid.returncode,2)
        self.assertIn('Invalid morning summary',invalid.stderr)
        self.assertEqual(original,self.note.read_bytes())
        recap='No substantive outcomes were recorded in the available recap.'
        result=self.cli('morning','--date',str(self.day),'--snapshot',expected,'--summary',recap)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn(recap,self.note.read_text())
        before=self.note.read_bytes()
        result=self.cli('morning','--date',str(self.day),'--snapshot',expected,'--empty-focus')
        self.assertEqual(result.returncode,2)
        self.assertIn('Stale snapshot',result.stderr)
        self.assertEqual(before,self.note.read_bytes())
        result=self.cli('morning','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--empty-focus')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(dtm.morning_focus_state(self.note.read_text()),'intentionally-empty')
        self.assertIn(recap,self.note.read_text())
    def test_morning_cli_accepts_exact_focus_only(self):
        self.note.write_text(self.note.read_text().replace('## Previous Day\n\n','## Previous Day\n\nPreviously completed work.\n\n'))
        result=self.cli('morning','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--focus','Parent')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(dtm.section(self.note.read_text(),'Focus'),'1. Parent')
        self.assertIn('Previously completed work.',self.note.read_text())
    def test_previous_recap_omits_whole_entries(self):
        text='## Notes & Activity\n\n- '+('x'*100)+'\n- Short complete entry\n\n## Decisions\n\n- Decision retained\n'
        recap=dtm.previous_recap(text,budget=45)
        self.assertEqual(recap['sections']['Notes & Activity'],['- Short complete entry'])
        self.assertEqual(recap['omitted_entries']['Notes & Activity'],1)
        self.assertEqual(recap['sections']['Decisions'],['- Decision retained'])
        multiline='## Notes & Activity\n\n- Start of a long record\n' + ('continuation '*12) + '\n- Entire short record\n'
        bounded=dtm.previous_recap(multiline,budget=30)
        self.assertEqual(bounded['sections']['Notes & Activity'],['- Entire short record'])
        self.assertEqual(bounded['omitted_entries']['Notes & Activity'],1)
        prose=dtm.previous_recap('## Notes & Activity\n\nStandalone activity recorded.\n\n- Other activity\n')
        self.assertEqual(prose['sections']['Notes & Activity'],['Standalone activity recorded.','- Other activity'])
    def test_apply_json_errors_are_actionable_and_atomic(self):
        path=dtm.ROOT/'patch.json'
        before=self.note.read_bytes()
        for content,expected in [('{bad','Invalid patch JSON'),(json.dumps({'apply':{'snapshot':dtm.snapshot(self.note.read_text()),'changes':[]}}),'remove the outer')]:
            path.write_text(content)
            result=self.cli('apply','--date',str(self.day),'--patch',str(path))
            self.assertEqual(result.returncode,2)
            self.assertIn(expected,result.stderr)
            self.assertNotIn('Traceback',result.stderr)
            self.assertEqual(self.note.read_bytes(),before)
        path.write_text(json.dumps(self.patch([{'type':'focus','items':['Parent']}])))
        result=self.cli('apply','--date',str(self.day),'--patch',str(path))
        self.assertEqual(result.returncode,2)
        self.assertIn('"tasks"',result.stderr)
        self.assertEqual(self.note.read_bytes(),before)
    def test_final_child_reconciles_parent(self):
        dtm.apply_changes(self.day, self.patch([{'type':'complete-task','section':'Personal To-Do','path':['Parent','Final']}]))
        self.assertIn('- [x] Parent\n  - [x] Done\n  - [x] Final', self.note.read_text())
    def test_remove_task_exact_path_deletes_only_the_target(self):
        dtm.apply_changes(self.day, self.patch([{'type':'remove-task','section':'Personal To-Do','path':['Parent','Final']}]))
        after = self.note.read_text()
        self.assertIn('- [ ] Parent\n  - [x] Done', after)
        self.assertNotIn('Final', after)
    def test_remove_task_deletes_whole_subtree(self):
        self.note.write_text(self.note.read_text().replace(
            '- [ ] Parent\n  - [x] Done\n  - [ ] Final',
            '- [ ] Root\n  - [ ] Mid\n    - [ ] Leaf\n  - [ ] Sibling\n- [ ] Other', 1))
        dtm.apply_changes(self.day, self.patch([{'type':'remove-task','section':'Personal To-Do','path':['Root']}]))
        self.assertEqual(dtm.section(self.note.read_text(), 'Personal To-Do'), '- [ ] Other')
    def test_remove_midlevel_task_keeps_unrelated_tasks(self):
        self.note.write_text(self.note.read_text().replace(
            '- [ ] Parent\n  - [x] Done\n  - [ ] Final',
            '- [ ] Root\n  - [ ] Mid\n    - [ ] Leaf\n  - [ ] Sibling\n- [ ] Other', 1))
        dtm.apply_changes(self.day, self.patch([{'type':'remove-task','section':'Personal To-Do','path':['Root','Mid']}]))
        self.assertEqual(dtm.section(self.note.read_text(), 'Personal To-Do'), '- [ ] Root\n  - [ ] Sibling\n- [ ] Other')
    def test_remove_completed_task_is_a_clean_deletion(self):
        dtm.apply_changes(self.day, self.patch([{'type':'remove-task','section':'Personal To-Do','path':['Parent','Done']}]))
        after = self.note.read_text()
        self.assertNotIn('Done', after)
        self.assertIn('- [ ] Parent\n  - [ ] Final', after)
    def test_remove_duplicate_wording_requires_alternatives_considered(self):
        self.note.write_text(self.note.read_text().replace(
            '  - [ ] Final', '  - [ ] Final\n- [ ] Second checklist\n  - [ ] Final', 1))
        before = self.note.read_text()
        base = {'type':'remove-task','section':'Personal To-Do','path':['Parent','Final']}
        with self.assertRaisesRegex(dtm.DTMError, 'alternatives_considered'):
            dtm.apply_changes(self.day, self.patch([dict(base)]))
        self.assertEqual(before, self.note.read_text())
        wrong = dict(base, alternatives_considered=[{'section':'Personal To-Do','path':['Wrong','Final']}])
        with self.assertRaisesRegex(dtm.DTMError, 'does not list exactly'):
            dtm.apply_changes(self.day, self.patch([wrong]))
        self.assertEqual(before, self.note.read_text())
        confirmed = dict(base, alternatives_considered=[{'section':'Personal To-Do','path':['Second checklist','Final']}])
        dtm.apply_changes(self.day, self.patch([confirmed]))
        after = self.note.read_text()
        self.assertIn('- [ ] Second checklist\n  - [ ] Final', after)
        self.assertEqual(after.count('  - [ ] Final'), 1)
    def test_apply_duplicate_wording_in_other_section_requires_alternatives(self):
        # Identity is (section, path): a task with the same wording and the
        # same path in another section is an alternative, not the target.
        self.note.write_text(self.note.read_text().replace(
            '## Professional To-Do\n\n', '## Professional To-Do\n\n- [ ] Parent\n  - [ ] Final\n\n'))
        before = self.note.read_text()
        base = {'type': 'complete-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final']}
        with self.assertRaisesRegex(dtm.DTMError, 'alternatives_considered'):
            dtm.apply_changes(self.day, self.patch([dict(base)]))
        self.assertEqual(before, self.note.read_text())
        confirmed = dict(base, alternatives_considered=[{'section': 'Professional To-Do', 'path': ['Parent', 'Final']}])
        dtm.apply_changes(self.day, self.patch([confirmed]))
        after = self.note.read_text()
        self.assertIn('- [x] Final', dtm.section(after, 'Personal To-Do'))
        self.assertIn('- [ ] Final', dtm.section(after, 'Professional To-Do'))
    def test_complete_cross_section_same_path_requires_disambiguation(self):
        # The rejected set is addressed by (section, path), so the other
        # section's identically pathed task is enumerated and must be confirmed.
        self.note.write_text(self.note.read_text().replace(
            '## Professional To-Do\n\n', '## Professional To-Do\n\n- [ ] Parent\n  - [ ] Final\n\n'))
        before = self.note.read_bytes()
        snapshot = dtm.snapshot(self.note.read_text())
        result = self.cli('complete', '--date', str(self.day), '--snapshot', snapshot, '--task', 'Final', '--section', 'Personal To-Do', '--ancestor', 'Parent')
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(
            [{'section': candidate['section'], 'path': candidate['path']} for candidate in response['candidates']],
            [{'section': 'Personal To-Do', 'path': ['Parent', 'Final']}, {'section': 'Professional To-Do', 'path': ['Parent', 'Final']}],
        )
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('complete', '--date', str(self.day), '--snapshot', snapshot, '--task', 'Final', '--section', 'Personal To-Do', '--ancestor', 'Parent', '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['ambiguous_selection']['chosen'], {'section': 'Personal To-Do', 'path': ['Parent', 'Final']})
        self.assertEqual(written['ambiguous_selection']['rejected'], [{'section': 'Professional To-Do', 'path': ['Parent', 'Final']}])
        self.assertIn('- [x] Final', dtm.section(self.note.read_text(), 'Personal To-Do'))
        self.assertIn('- [ ] Final', dtm.section(self.note.read_text(), 'Professional To-Do'))
    def test_remove_task_referenced_by_focus_is_rejected(self):
        # Focus references top-level tasks by wording: removal must not leave
        # a dangling Focus reference.
        self.note.write_text(self.note.read_text().replace('## Focus\n\n', '## Focus\n\n1. Parent\n\n'))
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Focus list'):
            dtm.apply_changes(self.day, self.patch([{'type': 'remove-task', 'section': 'Personal To-Do', 'path': ['Parent']}]))
        self.assertEqual(before, self.note.read_bytes())
    def test_remove_task_focus_change_in_same_patch_satisfies_guard(self):
        self.note.write_text(self.note.read_text().replace('## Focus\n\n', '## Focus\n\n1. Parent\n\n'))
        dtm.apply_changes(self.day, self.patch([
            {'type': 'focus', 'tasks': [], 'correct': True},
            {'type': 'remove-task', 'section': 'Personal To-Do', 'path': ['Parent']},
        ]))
        after = self.note.read_text()
        self.assertNotIn('Parent', dtm.section(after, 'Personal To-Do'))
        self.assertIn('<!-- DTM: focus intentionally empty -->', dtm.section(after, 'Focus'))
    def test_remove_descendant_not_focus_referenced_is_allowed(self):
        # The guard covers top-level removals: a descendant is not a Focus
        # reference target, so removing it keeps the Focus item valid.
        self.note.write_text(self.note.read_text().replace('## Focus\n\n', '## Focus\n\n1. Parent\n\n'))
        dtm.apply_changes(self.day, self.patch([{'type': 'remove-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final']}]))
        after = self.note.read_text()
        self.assertIn('- [ ] Parent\n  - [x] Done', after)
        self.assertNotIn('Final', after)
        self.assertIn('1. Parent', dtm.section(after, 'Focus'))
    def test_remove_descendant_count_is_section_scoped(self):
        # Descendant counts are scoped to the chosen task's section: an
        # identically pathed task in another section is not a descendant.
        self.note.write_text(self.note.read_text().replace(
            '- [ ] Parent\n  - [x] Done\n  - [ ] Final',
            '- [ ] Root\n  - [ ] Leaf\n', 1))
        self.note.write_text(self.note.read_text().replace(
            '## Professional To-Do\n\n',
            '## Professional To-Do\n\n- [ ] Root\n  - [ ] Other\n\n'))
        snapshot = dtm.snapshot(self.note.read_text())
        result = self.cli('remove', '--date', str(self.day), '--snapshot', snapshot, '--task', 'Root', '--section', 'Personal To-Do')
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        result = self.cli('remove', '--date', str(self.day), '--snapshot', snapshot, '--task', 'Root', '--section', 'Personal To-Do', '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['removed'], {'section': 'Personal To-Do', 'path': ['Root']})
        self.assertEqual(written['descendants_removed'], 1)
        after = self.note.read_text()
        self.assertNotIn('Leaf', after)
        self.assertIn('- [ ] Root\n  - [ ] Other', after)
    def test_remove_task_stale_snapshot_rejected(self):
        payload = self.patch([{'type':'remove-task','section':'Personal To-Do','path':['Parent','Final']}])
        self.note.write_text(self.note.read_text() + '\n')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(before, self.note.read_bytes())
    def test_remove_task_malformed_batch_leaves_note_byte_identical(self):
        before = self.note.read_bytes()
        for changes in (
            [{'type':'activity','text':'One'}, {'type':'remove-task','section':'Personal To-Do'}],
            [{'type':'activity','text':'One'}, {'type':'remove-task','section':'Nowhere','path':['Final']}],
            [{'type':'activity','text':'One'}, {'type':'remove-task','section':'Personal To-Do','path':['Missing']}],
            # The path exists but only in another section: removal is section-scoped.
            [{'type':'activity','text':'One'}, {'type':'remove-task','section':'Professional To-Do','path':['Parent','Final']}],
        ):
            with self.assertRaises(dtm.DTMError):
                dtm.apply_changes(self.day, self.patch(changes))
            self.assertEqual(before, self.note.read_bytes())
    def test_remove_last_uncompleted_child_leaves_parent_open_and_carries(self):
        recurrence = dtm.ROOT / 'dtm' / 'recurring-tasks.json'
        recurrence.write_text(json.dumps({'version':1,'tasks':[]}))
        dtm.apply_changes(self.day, self.patch([{'type':'remove-task','section':'Personal To-Do','path':['Parent','Final']}]))
        after = self.note.read_text()
        self.assertIn('- [ ] Parent\n  - [x] Done', after)
        self.assertNotIn('Final', after)
        with patch.object(dtm, 'RECURRENCE', recurrence):
            tomorrow = date(2026, 12, 13)
            dtm.rollover(tomorrow)
            carried = dtm.section(dtm.note_path(tomorrow).read_text(), 'Personal To-Do')
        self.assertEqual(carried, '- [ ] Parent')
    def test_remove_task_does_not_disturb_recurrence_or_carry_forward(self):
        recurrence = dtm.ROOT / 'dtm' / 'recurring-tasks.json'
        recurrence.write_text(json.dumps({'version':1,'tasks':[
            {'id':'daily-practice','task':'Standing practice','area':'personal','enabled':True,
             'schedule':{'frequency':'daily'}}]}))
        day_one, day_two = date(2030, 1, 7), date(2030, 1, 8)
        with patch.object(dtm, 'RECURRENCE', recurrence):
            dtm.open_day(day_one)
            first = dtm.note_path(day_one)
            first.write_text(first.read_text().replace(
                '- [ ] Standing practice <!-- recurring:daily-practice -->',
                '- [ ] Standing practice <!-- recurring:daily-practice -->\n- [ ] Manual chore'))
            config_before = recurrence.read_bytes()
            dtm.apply_changes(day_one, {'snapshot': dtm.snapshot(first.read_text()), 'changes':[
                {'type':'remove-task','section':'Personal To-Do','path':['Manual chore']},
                {'type':'remove-task','section':'Personal To-Do','path':['Standing practice <!-- recurring:daily-practice -->']}]})
            dtm.rollover(day_two)
            carried = dtm.section(dtm.note_path(day_two).read_text(), 'Personal To-Do')
        self.assertEqual(carried, '- [ ] Standing practice <!-- recurring:daily-practice -->')
        self.assertEqual(recurrence.read_bytes(), config_before)
    def test_remove_cli_records_activity_and_reports_removal(self):
        result = self.cli('remove','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--activity','Dropped as no longer tracked')
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['status'], 'updated')
        self.assertEqual(written['removed'], {'section':'Personal To-Do','path':['Parent','Final']})
        self.assertEqual(written['descendants_removed'], 0)
        after = self.note.read_text()
        self.assertIn('- [ ] Parent\n  - [x] Done', after)
        self.assertNotIn('Final', after)
        self.assertIn('Dropped as no longer tracked', after)
    def test_remove_cli_duplicate_wording_requires_confirmation(self):
        self.note.write_text(self.note.read_text().replace('## Professional To-Do\n\n','## Professional To-Do\n\n- [ ] Final\n\n'))
        before = self.note.read_bytes()
        result = self.cli('remove','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Ambiguous task', result.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('remove','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent')
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(response['wording'], 'Final')
        self.assertEqual(sorted([candidate['section'] for candidate in response['candidates']]), ['Personal To-Do','Professional To-Do'])
        self.assertTrue(response['confirm'])
        self.assertIn('Ask the user', response['instruction'])
        self.assertEqual(self.note.read_bytes(), before)
        bad = self.cli('remove','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent','--confirm','0'*32)
        self.assertEqual(bad.returncode, 2)
        self.assertIn('invalid or stale', bad.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('remove','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent','--confirm',response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['ambiguous_selection']['chosen']['path'], ['Parent','Final'])
        self.assertEqual(written['ambiguous_selection']['rejected'][0]['path'], ['Final'])
        self.assertNotIn('  - [ ] Final', dtm.section(self.note.read_text(), 'Personal To-Do'))
        self.assertIn('- [ ] Final', dtm.section(self.note.read_text(), 'Professional To-Do'))
    def test_remove_cli_stale_snapshot_writes_nothing(self):
        expected = dtm.snapshot(self.note.read_text())
        self.note.write_text(self.note.read_text() + '\n')
        before = self.note.read_bytes()
        result = self.cli('remove','--date',str(self.day),'--snapshot',expected,'--task','Final')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Stale snapshot', result.stderr)
        self.assertEqual(self.note.read_bytes(), before)
    def test_update_task_exact_reword_records_audit_activity(self):
        expected = dtm.snapshot(self.note.read_text())
        self.assertEqual(dtm.update_task(self.day, expected, 'Final', None, ['Parent'], 'Finish'), 0)
        after = self.note.read_text()
        self.assertIn('- [ ] Parent\n  - [x] Done\n  - [ ] Finish', after)
        self.assertIn('Task wording corrected in Personal To-Do (Parent > Finish): "Final" → "Finish"', after)
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.update_task(self.day, expected, 'Final', None, ['Parent'], 'Finish')
        self.assertEqual(self.note.read_text(), after)
    def test_update_task_mid_tree_reword_keeps_child_paths_coherent(self):
        self.note.write_text(self.note.read_text().replace(
            '- [ ] Parent\n  - [x] Done\n  - [ ] Final',
            '- [ ] Root\n  - [x] Done\n  - [ ] Mid\n    - [ ] Leaf', 1))
        self.assertEqual(dtm.update_task(self.day, dtm.snapshot(self.note.read_text()), 'Mid', None, ['Root'], 'Middle'), 0)
        after = self.note.read_text()
        self.assertIn('- [ ] Root\n  - [x] Done\n  - [ ] Middle\n    - [ ] Leaf', after)
        paths = [item['path'] for item in dtm.tasks(after) if item['section'] == 'Personal To-Do']
        self.assertIn(['Root', 'Middle', 'Leaf'], paths)
    def test_update_task_duplicate_wording_requires_alternatives_considered(self):
        self.note.write_text(self.note.read_text().replace(
            '  - [ ] Final', '  - [ ] Final\n- [ ] Second checklist\n  - [ ] Final', 1))
        before = self.note.read_text()
        base = {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': 'Finish'}
        with self.assertRaisesRegex(dtm.DTMError, 'alternatives_considered'):
            dtm.apply_changes(self.day, self.patch([dict(base)]))
        self.assertEqual(before, self.note.read_text())
        wrong = dict(base, alternatives_considered=[{'section': 'Personal To-Do', 'path': ['Wrong', 'Final']}])
        with self.assertRaisesRegex(dtm.DTMError, 'does not list exactly'):
            dtm.apply_changes(self.day, self.patch([wrong]))
        self.assertEqual(before, self.note.read_text())
        confirmed = dict(base, alternatives_considered=[{'section': 'Personal To-Do', 'path': ['Second checklist', 'Final']}])
        dtm.apply_changes(self.day, self.patch([confirmed]))
        after = self.note.read_text()
        self.assertIn('- [ ] Parent\n  - [x] Done\n  - [ ] Finish', after)
        self.assertIn('- [ ] Second checklist\n  - [ ] Final', after)
        self.assertEqual(after.count('  - [ ] Finish'), 1)
    def test_update_task_stale_snapshot_rejected(self):
        payload = self.patch([{'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': 'Finish'}])
        self.note.write_text(self.note.read_text() + '\n')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(before, self.note.read_bytes())
    def test_update_task_malformed_batch_leaves_note_byte_identical(self):
        before = self.note.read_bytes()
        for changes in (
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do'}],
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Nowhere', 'path': ['Final'], 'new': 'Finish'}],
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Missing'], 'new': 'Finish'}],
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final']}],
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': '   '}],
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': 'Final'}],
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': 'two\nlines'}],
            # 'Done' and 'Final' are siblings under Parent: the new path collides.
            [{'type': 'activity', 'text': 'One'}, {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Done'], 'new': 'Final'}],
        ):
            with self.assertRaises(dtm.DTMError):
                dtm.apply_changes(self.day, self.patch(changes))
            self.assertEqual(before, self.note.read_bytes())
    def test_update_task_empty_wording_rejected(self):
        before = self.note.read_bytes()
        for value in ('', '   ', '\t'):
            with self.assertRaisesRegex(dtm.DTMError, 'non-empty single-line'):
                dtm.apply_changes(self.day, self.patch([{'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': value}]))
            self.assertEqual(before, self.note.read_bytes())
    def test_update_task_focus_reference_rejected_until_handled(self):
        self.note.write_text(self.note.read_text().replace(
            '## Focus\n\n', '## Focus\n\n1. Parent\n\n', 1))
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Focus list'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent'], 'new': 'Overseer'}]))
        self.assertEqual(before, self.note.read_bytes())
        # A child task the Focus does not reference rewords freely.
        dtm.apply_changes(self.day, self.patch([{'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new': 'Finish'}]))
        self.assertIn('1. Parent', self.note.read_text())
        # One patch may handle Focus: clear it, reword, then re-add the new wording.
        dtm.apply_changes(self.day, self.patch([
            {'type': 'focus', 'tasks': [], 'correct': True},
            {'type': 'update-task', 'section': 'Personal To-Do', 'path': ['Parent'], 'new': 'Overseer'},
            {'type': 'focus', 'tasks': ['Overseer'], 'correct': True}]))
        after = self.note.read_text()
        self.assertEqual(dtm.section(after, 'Focus'), '1. Overseer')
        self.assertIn('- [ ] Overseer\n  - [x] Done\n  - [ ] Finish', after)
    def test_update_task_recurring_instance_rejected(self):
        recurrence = dtm.ROOT / 'dtm' / 'recurring-tasks.json'
        recurrence.write_text(json.dumps({'version': 1, 'tasks': [
            {'id': 'daily-practice', 'task': 'Standing practice', 'area': 'personal', 'enabled': True,
             'schedule': {'frequency': 'daily'}}]}))
        day_one = date(2030, 1, 7)
        with patch.object(dtm, 'RECURRENCE', recurrence):
            dtm.open_day(day_one)
            note = dtm.note_path(day_one)
            note.write_text(note.read_text().replace('## Personal To-Do\n\n', '## Personal To-Do\n\n- [ ] Manual chore\n\n'))
            before = note.read_bytes()
            config_before = recurrence.read_bytes()
            with self.assertRaisesRegex(dtm.DTMError, 'dtm/recurring-tasks.json'):
                dtm.apply_changes(day_one, {'snapshot': dtm.snapshot(note.read_text()), 'changes': [
                    {'type': 'update-task', 'section': 'Personal To-Do',
                     'path': ['Standing practice <!-- recurring:daily-practice -->'], 'new': 'Daily practice session'}]})
            self.assertEqual(note.read_bytes(), before)
            with self.assertRaisesRegex(dtm.DTMError, 'generated from'):
                dtm.apply_changes(day_one, {'snapshot': dtm.snapshot(note.read_text()), 'changes': [
                    {'type': 'update-task', 'section': 'Personal To-Do',
                     'path': ['Manual chore'], 'new': 'x <!-- recurring:fake -->'}]})
            self.assertEqual(note.read_bytes(), before)
            self.assertEqual(recurrence.read_bytes(), config_before)
    def test_update_task_cli_rewords_and_reports(self):
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Final', '--ancestor', 'Parent', '--new', 'Finish')
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['status'], 'updated')
        self.assertEqual(written['updated'], {'section': 'Personal To-Do', 'path': ['Parent', 'Final'], 'new_wording': 'Finish'})
        self.assertEqual(written['descendants_repathed'], 0)
        after = self.note.read_text()
        self.assertIn('  - [ ] Finish', after)
        self.assertIn('Task wording corrected in Personal To-Do (Parent > Finish): "Final" → "Finish"', after)
    def test_update_task_cli_reports_descendants_repathed(self):
        self.note.write_text(self.note.read_text().replace(
            '- [ ] Parent\n  - [x] Done\n  - [ ] Final',
            '- [ ] Root\n  - [x] Done\n  - [ ] Mid\n    - [ ] Leaf', 1))
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Mid', '--ancestor', 'Root', '--new', 'Middle')
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['descendants_repathed'], 1)
        self.assertIn('- [ ] Middle\n    - [ ] Leaf', self.note.read_text())
    def test_update_task_cli_identical_wording_is_a_noop(self):
        before = self.note.read_bytes()
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Final', '--ancestor', 'Parent', '--new', 'Final')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['task'], 'unchanged')
        self.assertEqual(self.note.read_bytes(), before)
    def test_update_task_cli_duplicate_wording_requires_confirmation(self):
        self.note.write_text(self.note.read_text().replace('## Professional To-Do\n\n', '## Professional To-Do\n\n- [ ] Final\n\n'))
        before = self.note.read_bytes()
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Final', '--new', 'Finish')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Ambiguous task', result.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Final', '--section', 'Personal To-Do', '--ancestor', 'Parent', '--new', 'Finish')
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(response['wording'], 'Final')
        self.assertEqual(sorted([candidate['section'] for candidate in response['candidates']]), ['Personal To-Do', 'Professional To-Do'])
        self.assertTrue(response['confirm'])
        self.assertEqual(self.note.read_bytes(), before)
        bad = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Final', '--section', 'Personal To-Do', '--ancestor', 'Parent', '--new', 'Finish', '--confirm', '0' * 32)
        self.assertEqual(bad.returncode, 2)
        self.assertIn('invalid or stale', bad.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--task', 'Final', '--section', 'Personal To-Do', '--ancestor', 'Parent', '--new', 'Finish', '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['ambiguous_selection']['chosen']['path'], ['Parent', 'Final'])
        self.assertEqual(written['ambiguous_selection']['rejected'][0]['path'], ['Final'])
        self.assertIn('  - [ ] Finish', dtm.section(self.note.read_text(), 'Personal To-Do'))
        self.assertIn('- [ ] Final', dtm.section(self.note.read_text(), 'Professional To-Do'))
    def test_update_task_cli_stale_snapshot_writes_nothing(self):
        expected = dtm.snapshot(self.note.read_text())
        self.note.write_text(self.note.read_text() + '\n')
        before = self.note.read_bytes()
        result = self.cli('update-task', '--date', str(self.day), '--snapshot', expected, '--task', 'Final', '--new', 'Finish')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Stale snapshot', result.stderr)
        self.assertEqual(self.note.read_bytes(), before)
    def seed_references(self, *entries):
        self.note.write_text(self.note.read_text().replace(
            '## References\n\n', '## References\n\n' + '\n'.join(entries) + '\n\n', 1))
    def seed_decisions(self, *entries):
        self.note.write_text(self.note.read_text().replace(
            '## Decisions\n\n', '## Decisions\n\n' + '\n'.join(entries) + '\n\n', 1))
    def test_update_reference_repoints_target_preserving_label_and_position(self):
        (dtm.ROOT/'wiki'/'sources').mkdir(parents=True)
        (dtm.ROOT/'wiki'/'sources'/'integrated.md').write_text('integrated')
        self.seed_references('- [[projects/old|Old Label]] — first description',
                             '- [[projects/other]] — second description')
        dtm.apply_changes(self.day, self.patch([{'type': 'update-reference',
            'old': '[[projects/old|Old Label]] — first description',
            'target': 'wiki/sources/integrated'}]))
        after = self.note.read_text()
        self.assertEqual(dtm.section(after, 'References'),
            '- [[wiki/sources/integrated|Old Label]] — first description\n- [[projects/other]] — second description')
        self.assertIn('Reference re-pointed in References: "[[projects/old|Old Label]] — first description" → "[[wiki/sources/integrated|Old Label]] — first description"', after)
        self.assertFalse(dtm.LOG.exists())
    def test_update_reference_can_replace_description_and_rejects_identical(self):
        (dtm.ROOT/'projects').mkdir()
        (dtm.ROOT/'projects/example.md').write_text('example')
        self.seed_references('- [[projects/example]] — first description')
        dtm.apply_changes(self.day, self.patch([{'type': 'update-reference',
            'old': '[[projects/example]] — first description',
            'target': 'projects/example', 'text': '  new description  '}]))
        self.assertEqual(dtm.section(self.note.read_text(), 'References'), '- [[projects/example]] — new description')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'identical'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-reference',
                'old': '[[projects/example]] — new description',
                'target': 'projects/example'}]))
        self.assertEqual(before, self.note.read_bytes())
    def test_update_reference_requires_existing_target_and_widens_only_the_amend_allowlist(self):
        (dtm.ROOT/'projects').mkdir()
        (dtm.ROOT/'projects/example.md').write_text('example')
        (dtm.ROOT/'wiki'/'sources').mkdir(parents=True)
        (dtm.ROOT/'wiki'/'sources'/'integrated.md').write_text('integrated')
        (dtm.ROOT/'raw'/'processed').mkdir(parents=True)
        (dtm.ROOT/'raw'/'processed'/'archived.md').write_text('archived')
        self.seed_references('- [[projects/example]] — description')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'does not exist'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-reference', 'old': '[[projects/example]] — description', 'target': 'projects/missing'}]))
        for target in ('projects/missing', 'raw/unprocessed', '../escape'):
            with self.assertRaises(dtm.DTMError):
                dtm.apply_changes(self.day, self.patch([{'type': 'update-reference', 'old': '[[projects/example]] — description', 'target': target}]))
        self.assertEqual(before, self.note.read_bytes())
        # The amend path permits wiki/ and archived raw/processed/ targets.
        dtm.apply_changes(self.day, self.patch([{'type': 'update-reference', 'old': '[[projects/example]] — description', 'target': 'wiki/sources/integrated'}]))
        self.assertIn('[[wiki/sources/integrated]] — description', self.note.read_text())
        dtm.apply_changes(self.day, self.patch([{'type': 'update-reference', 'old': '[[wiki/sources/integrated]] — description', 'target': 'raw/processed/archived'}]))
        self.assertIn('[[raw/processed/archived]] — description', self.note.read_text())
        # The append allowlist is unchanged: new References entries still reject wiki/.
        with self.assertRaisesRegex(dtm.DTMError, 'Invalid reference target'):
            dtm.apply_changes(self.day, self.patch([{'type': 'reference', 'target': 'wiki/sources/integrated', 'text': 'new entry'}]))
        # A re-pointed live-area target gets the same-day log entry an append would.
        dtm.apply_changes(self.day, self.patch([{'type': 'update-reference', 'old': '[[raw/processed/archived]] — description', 'target': 'projects/example'}]))
        self.assertIn('[[projects/example]] — description', dtm.LOG.read_text())
    def test_update_reference_missing_entry_and_stale_snapshot_rejected(self):
        (dtm.ROOT/'projects').mkdir()
        (dtm.ROOT/'projects/example.md').write_text('example')
        self.seed_references('- [[projects/example]] — description')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'No References entry matches'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-reference', 'old': '[[projects/absent]] — description', 'target': 'projects/example'}]))
        self.assertEqual(before, self.note.read_bytes())
        payload = self.patch([{'type': 'update-reference', 'old': '[[projects/example]] — description', 'target': 'projects/example'}])
        self.note.write_text(self.note.read_text() + '\n')
        stale_before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(stale_before, self.note.read_bytes())
    def test_update_reference_duplicate_entries_require_alternatives_considered(self):
        (dtm.ROOT/'projects').mkdir()
        (dtm.ROOT/'projects/example.md').write_text('example')
        (dtm.ROOT/'projects/target.md').write_text('target')
        entry = '[[projects/example]] — description'
        self.seed_references('- ' + entry, '- ' + entry)
        before = self.note.read_text()
        base = {'type': 'update-reference', 'old': entry, 'target': 'projects/target'}
        with self.assertRaisesRegex(dtm.DTMError, 'alternatives_considered'):
            dtm.apply_changes(self.day, self.patch([dict(base)]))
        self.assertEqual(before, self.note.read_text())
        wrong = dict(base, alternatives_considered=['[[projects/other]] — description'])
        with self.assertRaisesRegex(dtm.DTMError, 'does not list exactly'):
            dtm.apply_changes(self.day, self.patch([wrong]))
        self.assertEqual(before, self.note.read_text())
        confirmed = dict(base, alternatives_considered=[entry])
        dtm.apply_changes(self.day, self.patch([confirmed]))
        self.assertEqual(dtm.section(self.note.read_text(), 'References'),
            '- [[projects/target]] — description\n- ' + entry)
    def test_update_reference_cli_requires_confirmation_for_duplicates(self):
        (dtm.ROOT/'projects').mkdir()
        (dtm.ROOT/'projects/example.md').write_text('example')
        (dtm.ROOT/'projects/target.md').write_text('target')
        entry = '[[projects/example]] — description'
        self.seed_references('- ' + entry, '- ' + entry)
        before = self.note.read_bytes()
        expected = dtm.snapshot(self.note.read_text())
        result = self.cli('update-reference', '--date', str(self.day), '--snapshot', expected, '--old', entry, '--target', 'projects/target')
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(response['matches'], 2)
        self.assertTrue(response['confirm'])
        self.assertIn('Ask the user', response['instruction'])
        self.assertEqual(self.note.read_bytes(), before)
        bad = self.cli('update-reference', '--date', str(self.day), '--snapshot', expected, '--old', entry, '--target', 'projects/target', '--confirm', '0' * 32)
        self.assertEqual(bad.returncode, 2)
        self.assertIn('invalid or stale', bad.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('update-reference', '--date', str(self.day), '--snapshot', expected, '--old', entry, '--target', 'projects/target', '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['status'], 'updated')
        self.assertEqual(written['ambiguous_selection']['rejected'], [entry])
        self.assertEqual(dtm.section(self.note.read_text(), 'References'),
            '- [[projects/target]] — description\n- ' + entry)
        self.assertIn('Reference re-pointed in References:', self.note.read_text())
    def test_remove_reference_removes_entry_and_records_audit(self):
        self.seed_references('- [[projects/example]] — description', '- [[projects/other]] — other description')
        dtm.apply_changes(self.day, self.patch([{'type': 'remove-reference', 'text': '[[projects/example]] — description'}]))
        after = self.note.read_text()
        self.assertEqual(dtm.section(after, 'References'), '- [[projects/other]] — other description')
        self.assertIn('Reference removed from References: "[[projects/example]] — description"', after)
        self.assertFalse(dtm.LOG.exists())
    def test_remove_reference_missing_duplicate_and_stale_rejected(self):
        entry = '[[projects/example]] — description'
        self.seed_references('- ' + entry, '- ' + entry)
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'No References entry matches'):
            dtm.apply_changes(self.day, self.patch([{'type': 'remove-reference', 'text': '[[projects/absent]] — description'}]))
        with self.assertRaisesRegex(dtm.DTMError, 'alternatives_considered'):
            dtm.apply_changes(self.day, self.patch([{'type': 'remove-reference', 'text': entry}]))
        self.assertEqual(before, self.note.read_bytes())
        payload = self.patch([{'type': 'remove-reference', 'text': entry}])
        self.note.write_text(self.note.read_text() + '\n')
        stale_before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(stale_before, self.note.read_bytes())
    def test_remove_reference_cli_requires_confirmation_for_duplicates(self):
        entry = '[[projects/example]] — description'
        self.seed_references('- ' + entry, '- ' + entry)
        before = self.note.read_bytes()
        expected = dtm.snapshot(self.note.read_text())
        result = self.cli('remove-reference', '--date', str(self.day), '--snapshot', expected, '--text', entry)
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(response['matches'], 2)
        self.assertTrue(response['confirm'])
        self.assertEqual(self.note.read_bytes(), before)
        bad = self.cli('remove-reference', '--date', str(self.day), '--snapshot', expected, '--text', entry, '--confirm', '0' * 32)
        self.assertEqual(bad.returncode, 2)
        self.assertIn('invalid or stale', bad.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('remove-reference', '--date', str(self.day), '--snapshot', expected, '--text', entry, '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['removed'], {'section': 'References', 'text': entry})
        self.assertEqual(dtm.section(self.note.read_text(), 'References'), '- ' + entry)
        self.assertIn('Reference removed from References:', self.note.read_text())
    def test_remove_decision_removes_bullet_and_records_audit(self):
        superseded = 'Focus stays clear until 3 January 2027; work during the pause is voluntary.'
        self.seed_decisions('- ' + superseded, '- Supersedes the earlier decision: Focus remains empty until 3 January 2027.')
        dtm.apply_changes(self.day, self.patch([{'type': 'remove-decision', 'text': superseded}]))
        after = self.note.read_text()
        self.assertEqual(dtm.section(after, 'Decisions'), '- Supersedes the earlier decision: Focus remains empty until 3 January 2027.')
        self.assertIn(f'Decision removed from Decisions: "{superseded}"', after)
    def test_remove_decision_missing_duplicate_and_stale_rejected(self):
        entry = 'Focus stays clear until 3 January 2027'
        self.seed_decisions('- ' + entry, '- ' + entry)
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'No Decisions entry matches'):
            dtm.apply_changes(self.day, self.patch([{'type': 'remove-decision', 'text': 'Absent decision'}]))
        with self.assertRaisesRegex(dtm.DTMError, 'alternatives_considered'):
            dtm.apply_changes(self.day, self.patch([{'type': 'remove-decision', 'text': entry}]))
        self.assertEqual(before, self.note.read_bytes())
        dtm.apply_changes(self.day, self.patch([{'type': 'remove-decision', 'text': entry, 'alternatives_considered': [entry]}]))
        self.assertEqual(dtm.section(self.note.read_text(), 'Decisions'), '- ' + entry)
        payload = self.patch([{'type': 'remove-decision', 'text': entry}])
        self.note.write_text(self.note.read_text() + '\n')
        stale_before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(stale_before, self.note.read_bytes())
    def test_remove_decision_cli_requires_confirmation_for_duplicates(self):
        entry = 'Focus stays clear until 3 January 2027'
        self.seed_decisions('- ' + entry, '- ' + entry)
        before = self.note.read_bytes()
        expected = dtm.snapshot(self.note.read_text())
        result = self.cli('remove-decision', '--date', str(self.day), '--snapshot', expected, '--text', entry)
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(response['matches'], 2)
        self.assertTrue(response['confirm'])
        self.assertEqual(self.note.read_bytes(), before)
        bad = self.cli('remove-decision', '--date', str(self.day), '--snapshot', expected, '--text', entry, '--confirm', '0' * 32)
        self.assertEqual(bad.returncode, 2)
        self.assertIn('invalid or stale', bad.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('remove-decision', '--date', str(self.day), '--snapshot', expected, '--text', entry, '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['removed'], {'section': 'Decisions', 'text': entry})
        self.assertEqual(dtm.section(self.note.read_text(), 'Decisions'), '- ' + entry)
        self.assertIn('Decision removed from Decisions:', self.note.read_text())
    def test_update_decision_amends_in_place_with_audit(self):
        self.seed_decisions('- Focus stays clear until 3 January 2027', '- Second decision stands')
        dtm.apply_changes(self.day, self.patch([{'type': 'update-decision',
            'old': 'Focus stays clear until 3 January 2027',
            'new': 'Focus remains empty until 3 January 2027 without exception'}]))
        after = self.note.read_text()
        self.assertEqual(dtm.section(after, 'Decisions'),
            '- Focus remains empty until 3 January 2027 without exception\n- Second decision stands')
        self.assertIn('Decision corrected in Decisions: "Focus stays clear until 3 January 2027" → "Focus remains empty until 3 January 2027 without exception"', after)
    def test_update_decision_rejects_noop_collision_and_multiline(self):
        self.seed_decisions('- First decision', '- Second decision')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'identical'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-decision', 'old': 'First decision', 'new': 'First decision'}]))
        with self.assertRaisesRegex(dtm.DTMError, 'already carries'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-decision', 'old': 'First decision', 'new': 'Second decision'}]))
        with self.assertRaises(dtm.DTMError):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-decision', 'old': 'First decision', 'new': 'two\nlines'}]))
        self.assertEqual(before, self.note.read_bytes())
    def test_update_decision_missing_and_stale_rejected(self):
        self.seed_decisions('- First decision')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'No Decisions entry matches'):
            dtm.apply_changes(self.day, self.patch([{'type': 'update-decision', 'old': 'Absent decision', 'new': 'Replacement'}]))
        self.assertEqual(before, self.note.read_bytes())
        payload = self.patch([{'type': 'update-decision', 'old': 'First decision', 'new': 'Replacement'}])
        self.note.write_text(self.note.read_text() + '\n')
        stale_before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(stale_before, self.note.read_bytes())
    def test_update_decision_cli_requires_confirmation_for_duplicates(self):
        entry = 'Focus stays clear until 3 January 2027'
        self.seed_decisions('- ' + entry, '- ' + entry)
        before = self.note.read_bytes()
        expected = dtm.snapshot(self.note.read_text())
        result = self.cli('update-decision', '--date', str(self.day), '--snapshot', expected, '--old', entry, '--new', 'Corrected wording')
        self.assertEqual(result.returncode, 3, result.stderr)
        response = json.loads(result.stdout)
        self.assertEqual(response['status'], 'disambiguation-required')
        self.assertEqual(response['matches'], 2)
        self.assertTrue(response['confirm'])
        self.assertEqual(self.note.read_bytes(), before)
        bad = self.cli('update-decision', '--date', str(self.day), '--snapshot', expected, '--old', entry, '--new', 'Corrected wording', '--confirm', '0' * 32)
        self.assertEqual(bad.returncode, 2)
        self.assertIn('invalid or stale', bad.stderr)
        self.assertEqual(self.note.read_bytes(), before)
        result = self.cli('update-decision', '--date', str(self.day), '--snapshot', expected, '--old', entry, '--new', 'Corrected wording', '--confirm', response['confirm'])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(dtm.section(self.note.read_text(), 'Decisions'),
            '- Corrected wording\n- ' + entry)
        self.assertIn('Decision corrected in Decisions:', self.note.read_text())
    def test_update_decision_cli_amends_and_reports(self):
        self.seed_decisions('- Earlier wording', '- Second decision stands')
        result = self.cli('update-decision', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--old', 'Earlier wording', '--new', 'Corrected wording')
        self.assertEqual(result.returncode, 0, result.stderr)
        written = json.loads(result.stdout)
        self.assertEqual(written['updated'], {'section': 'Decisions', 'old': 'Earlier wording', 'new': 'Corrected wording'})
        self.assertEqual(dtm.section(self.note.read_text(), 'Decisions'), '- Corrected wording\n- Second decision stands')
        self.assertIn('Decision corrected in Decisions: "Earlier wording" → "Corrected wording"', self.note.read_text())
    def test_fix_activity_typo_correction_preserves_entry_shape(self):
        self.note.write_text(self.note.read_text().replace(
            '## Notes & Activity\n\n',
            '## Notes & Activity\n\n- 09:14 — DTM — Reported misrepresent ed result\n- 09:20 — DTM — Other note\n\n', 1))
        expected = dtm.snapshot(self.note.read_text())
        self.assertEqual(dtm.fix_activity(self.day, expected, 'Reported misrepresent ed result', 'Reported misrepresented result'), 0)
        after = self.note.read_text()
        self.assertIn('- 09:14 — DTM — Reported misrepresented result', after)
        self.assertIn('- 09:20 — DTM — Other note', after)
        self.assertNotIn('misrepresent ed', after)
    def test_fix_activity_ambiguous_or_missing_rejected(self):
        self.note.write_text(self.note.read_text().replace(
            '## Notes & Activity\n\n',
            '## Notes & Activity\n\n- 09:14 — DTM — Same typo\n- 09:20 — DTM — Same typo\n\n', 1))
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'unambiguous'):
            dtm.apply_changes(self.day, self.patch([{'type': 'fix-activity', 'old': 'Same typo', 'new': 'Fixed typo', 'correct': True}]))
        self.assertEqual(before, self.note.read_bytes())
        with self.assertRaisesRegex(dtm.DTMError, 'No activity entry'):
            dtm.apply_changes(self.day, self.patch([{'type': 'fix-activity', 'old': 'Absent text', 'new': 'Fixed typo', 'correct': True}]))
        self.assertEqual(before, self.note.read_bytes())
    def test_fix_activity_requires_correction_and_valid_text(self):
        self.note.write_text(self.note.read_text().replace(
            '## Notes & Activity\n\n', '## Notes & Activity\n\n- 09:14 — DTM — Broken [[link\n\n', 1))
        before = self.note.read_bytes()
        for operation in (
            {'type': 'fix-activity', 'old': 'Broken [[link', 'new': 'Broken [[link]]'},
            {'type': 'fix-activity', 'old': 'Broken [[link', 'new': '', 'correct': True},
            {'type': 'fix-activity', 'old': '', 'new': 'Fixed link', 'correct': True},
            {'type': 'fix-activity', 'old': 'Broken [[link', 'new': 'two\nlines', 'correct': True},
        ):
            with self.assertRaises(dtm.DTMError):
                dtm.apply_changes(self.day, self.patch([operation]))
            self.assertEqual(before, self.note.read_bytes())
    def test_fix_activity_preserves_handoff_marker_independently(self):
        self.note.write_text(self.note.read_text().replace(
            '## Notes & Activity\n\n',
            '## Notes & Activity\n\n- 09:14 — DTM — Captured the packet <!-- handoff:task-1 -->\n\n', 1))
        # The marker is machine-managed and independent of the editable text:
        # "old" addresses the text without the marker, and the matched marker
        # is preserved verbatim onto the replacement.
        dtm.apply_changes(self.day, self.patch([{'type': 'fix-activity', 'old': 'Captured the packet', 'new': 'Captured the packet correctly', 'correct': True}]))
        self.assertIn('- 09:14 — DTM — Captured the packet correctly <!-- handoff:task-1 -->', self.note.read_text())
        # A replacement may not inject a handoff marker by hand.
        self.note.write_text(self.note.read_text().replace(
            'Captured the packet correctly <!-- handoff:task-1 -->',
            'Captured the packet <!-- handoff:task-1 -->', 1))
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'must not contain a handoff marker'):
            dtm.apply_changes(self.day, self.patch([{'type': 'fix-activity', 'old': 'Captured the packet', 'new': 'Spoofed <!-- handoff:task-9 -->', 'correct': True}]))
        self.assertEqual(before, self.note.read_bytes())
    def test_fix_activity_stale_snapshot_rejected(self):
        self.note.write_text(self.note.read_text().replace(
            '## Notes & Activity\n\n', '## Notes & Activity\n\n- 09:14 — DTM — Reported misrepresent ed result\n\n', 1))
        expected = dtm.snapshot(self.note.read_text())
        self.note.write_text(self.note.read_text() + '\n')
        before = self.note.read_bytes()
        with self.assertRaisesRegex(dtm.DTMError, 'Stale snapshot'):
            dtm.fix_activity(self.day, expected, 'Reported misrepresent ed result', 'Reported misrepresented result')
        self.assertEqual(before, self.note.read_bytes())
    def test_fix_activity_cli_corrects_typo(self):
        self.note.write_text(self.note.read_text().replace(
            '## Notes & Activity\n\n', '## Notes & Activity\n\n- 09:14 — DTM — Reported misrepresent ed result\n\n', 1))
        result = self.cli('fix-activity', '--date', str(self.day), '--snapshot', dtm.snapshot(self.note.read_text()), '--old', 'Reported misrepresent ed result', '--new', 'Reported misrepresented result')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['status'], 'updated')
        self.assertIn('- 09:14 — DTM — Reported misrepresented result', self.note.read_text())
    def test_mixed_indentation_direct_children(self):
        original = self.note.read_text().replace('  - [x] Done\n  - [ ] Final', '    - [ ] Four spaces\n  - [ ] Two spaces')
        self.note.write_text(original)
        self.assertEqual([t['path'] for t in dtm.tasks(original) if t['wording'] in ('Four spaces','Two spaces')], [['Parent','Four spaces'],['Parent','Two spaces']])
        dtm.apply_changes(self.day, self.patch([{'type':'complete-task','section':'Personal To-Do','path':['Parent','Four spaces']}]))
        self.assertIn('- [ ] Parent\n    - [x] Four spaces\n  - [ ] Two spaces', self.note.read_text())
        dtm.apply_changes(self.day, self.patch([{'type':'complete-task','section':'Personal To-Do','path':['Parent','Two spaces']}]))
        self.assertIn('- [x] Parent\n    - [x] Four spaces\n  - [x] Two spaces', self.note.read_text())
    def test_create_nested_task_under_existing_parent(self):
        dtm.apply_changes(self.day, self.patch([{'type':'create-task','section':'Personal To-Do','parent':['Parent'],'text':'Another child'}]))
        self.assertIn('  - [ ] Another child',self.note.read_text())
    def test_invalid_batch_leaves_note_unchanged(self):
        before = self.note.read_text()
        payload = self.patch([{'type':'activity','text':'One'}, {'type':'complete-task','section':'Personal To-Do','path':['Missing']}])
        with self.assertRaises(dtm.DTMError): dtm.apply_changes(self.day,payload)
        self.assertEqual(before,self.note.read_text())
    def test_duplicate_task_path_is_rejected(self):
        self.note.write_text(self.note.read_text().replace(
            '- [ ] Parent\n', '- [ ] Parent\n  - [ ] Final\n- [ ] Parent\n', 1))
        before = self.note.read_text()
        payload = self.patch([{'type':'complete-task','section':'Personal To-Do','path':['Parent','Final']}])
        with self.assertRaises(dtm.DTMError):
            dtm.apply_changes(self.day, payload)
        self.assertEqual(before, self.note.read_text())
    def test_replay_does_not_apply_activity_twice(self):
        payload=self.patch([{'type':'activity','text':'Captured'}],handoff_id='packet-1')
        dtm.apply_changes(self.day,payload)
        dtm.apply_changes(self.day,payload)
        self.assertEqual(self.note.read_text().count('<!-- handoff:packet-1 -->'),1)
    def test_handoff_replay_on_another_day(self):
        payload=self.patch([{'type':'activity','text':'Captured'}],handoff_id='cross-day')
        dtm.apply_changes(self.day,payload)
        tomorrow = self.day.replace(day=13)
        another = dtm.note_path(tomorrow)
        another.write_text(self.note.read_text().replace('<!-- handoff:cross-day -->',''))
        original=another.read_text()
        replay={'snapshot':dtm.snapshot(original),'handoff_id':'cross-day','changes':[{'type':'activity','text':'Replay'}]}
        dtm.apply_changes(tomorrow,replay)
        self.assertEqual(original,another.read_text())
    def test_handoff_preflight_prevents_related_work_on_replay(self):
        project = dtm.ROOT / 'project.md'
        project.write_text('original')
        self.assertFalse(dtm.handoff_captured('cross-day'))
        project.write_text('captured')
        dtm.apply_changes(self.day,self.patch([{'type':'activity','text':'Captured'}],handoff_id='cross-day'))
        tomorrow = self.day.replace(day=13)
        another = dtm.note_path(tomorrow)
        another.write_text(self.note.read_text().replace('<!-- handoff:cross-day -->',''))
        before = another.read_bytes(), project.read_bytes()
        if not dtm.handoff_captured('cross-day'):
            project.write_text('duplicate')
            dtm.apply_changes(tomorrow, {'snapshot':dtm.snapshot(another.read_text()),'handoff_id':'cross-day','changes':[{'type':'activity','text':'Replay'}]})
        self.assertEqual(before, (another.read_bytes(), project.read_bytes()))
        self.assertFalse(dtm.handoff_captured('cross'))
    def test_handoff_preflight_cli_replay_keeps_work_and_note(self):
        (dtm.ROOT/'tools').mkdir()
        shutil.copy2(tool,dtm.ROOT/'tools/dtm.py')
        work = dtm.ROOT/'work'
        work.mkdir()
        item = work/'result.md'
        item.write_text('Captured outcome')
        dtm.apply_changes(self.day,self.patch([{'type':'activity','text':'Captured'}],handoff_id='packet-id'))
        later = dtm.note_path(self.day.replace(day=13))
        later.write_text(self.note.read_text().replace('<!-- handoff:packet-id -->',''))
        before = item.read_bytes(), later.read_bytes()
        result = subprocess.run([sys.executable,str(dtm.ROOT/'tools/dtm.py'),'handoff-status','packet-id'],capture_output=True,text=True,check=True)
        self.assertEqual(json.loads(result.stdout),{'handoff':'already-captured'})
        if json.loads(result.stdout)['handoff'] == 'not-captured':
            item.write_text('Incorrect repeat')
        self.assertEqual(before,(item.read_bytes(),later.read_bytes()))
    def test_reference_writes_log_and_deduplicates(self):
        (dtm.ROOT/'projects').mkdir()
        (dtm.ROOT/'projects/example.md').write_text('example')
        item={'type':'reference','target':'projects/example','text':'Updated'}
        dtm.apply_changes(self.day,self.patch([item]))
        dtm.apply_changes(self.day,self.patch([item]))
        self.assertEqual(self.note.read_text().count('[[projects/example]]'),1)
        self.assertEqual(dtm.LOG.read_text().count('[[projects/example]]'),1)
    def test_reference_exact_target_and_lint(self):
        (dtm.ROOT/'projects').mkdir()
        for name in ('example-long','example'):
            (dtm.ROOT/f'projects/{name}.md').write_text('example')
            dtm.apply_changes(self.day,self.patch([{'type':'reference','target':f'projects/{name}','text':'Updated'}]))
        self.assertEqual(dtm.LOG.read_text().count('[[projects/example]]'),1)
        self.assertEqual(dtm.LOG.read_text().count('[[projects/example-long]]'),1)
        with patch.object(dtm,'validate_recurrence',return_value=([],[])), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(dtm.lint(self.day),0)
            dtm.LOG.write_text(dtm.LOG.read_text().replace('[[projects/example]]','[[projects/example-other]]'))
            self.assertEqual(dtm.lint(self.day),1)
        self.assertIn('Reference [[projects/example]] lacks',out.getvalue())
    def test_morning_readiness_and_empty_focus_persist(self):
        self.note.write_text(self.note.read_text().replace('## Previous Day\n\n','## Previous Day\n\nPrevious note: [[daily/2026-12-11]]\n\n<!-- DTM: replace this comment with a concise synthesis of the previous day. -->\n\n'))
        def readiness():
            with contextlib.redirect_stdout(io.StringIO()) as out:
                dtm.context(self.day,[],None,False,10,0)
            return json.loads(out.getvalue())['morning_readiness']
        self.assertEqual(readiness()['summary'],'no-previous-note')
        dtm.note_path(self.day.replace(day=11)).write_text('previous')
        self.assertEqual(readiness(),{'summary':'pending','focus':'unset'})
        dtm.apply_changes(self.day,self.patch([{'type':'morning-summary','text':'Recorded work.'},{'type':'focus','tasks':[]}]))
        self.assertEqual(readiness(),{'summary':'complete','focus':'intentionally-empty'})
        with self.assertRaises(dtm.DTMError):
            dtm.apply_changes(self.day,self.patch([{'type':'focus','tasks':['Parent']}]))
    def test_pending_summary_without_placeholder_can_be_prepared(self):
        dtm.note_path(self.day.replace(day=11)).write_text('previous')
        self.note.write_text(self.note.read_text().replace('## Previous Day\n\n','## Previous Day\n\nPrevious note: [[daily/2026-12-11]]\n\n<!-- Awaiting recap -->\n\n'))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            dtm.context(self.day,[],None,False,10,0)
        self.assertEqual(json.loads(out.getvalue())['morning_readiness']['summary'],'pending')
        dtm.apply_changes(self.day,self.patch([{'type':'morning-summary','text':'Previous work completed.'}]))
        self.assertIn('Previous work completed.',self.note.read_text())
    def test_pending_summary_preserves_existing_and_intentionally_empty_focus(self):
        dtm.note_path(self.day.replace(day=11)).write_text('previous')
        base = self.note.read_text().replace('## Previous Day\n\n', '## Previous Day\n\nPrevious note: [[daily/2026-12-11]]\n\n<!-- DTM: replace this comment with a concise synthesis of the previous day. -->\n\n')
        for focus_body, state in (('1. Parent', 'set'), ('<!-- DTM: focus intentionally empty -->', 'intentionally-empty')):
            with self.subTest(focus=state):
                self.note.write_text(base.replace('## Focus\n\n', f'## Focus\n\n{focus_body}\n\n'))
                before_focus = re.search(r'^## Focus\n.*?(?=^## |\Z)', self.note.read_text(), re.M | re.S).group()
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    dtm.context(self.day, [], None, True, 10, 0)
                context = json.loads(out.getvalue())
                self.assertEqual(context['morning_readiness'], {'summary':'pending', 'focus':state})
                patch_data = context['morning_patch_example']
                self.assertEqual([change['type'] for change in patch_data['changes']], ['morning-summary'])
                patch_data['changes'][0]['text'] = 'Previous work completed.'
                dtm.apply_changes(self.day, patch_data)
                after_focus = re.search(r'^## Focus\n.*?(?=^## |\Z)', self.note.read_text(), re.M | re.S).group()
                self.assertEqual(after_focus, before_focus)
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    dtm.context(self.day, [], None, False, 10, 0)
                self.assertEqual(json.loads(out.getvalue())['morning_readiness'], {'summary':'complete', 'focus':state})
                self.assertNotIn('morning_patch_example', json.loads(out.getvalue()))
    def test_morning_example_contains_only_pending_parts(self):
        dtm.note_path(self.day.replace(day=11)).write_text('previous')
        self.note.write_text(self.note.read_text().replace('## Previous Day\n\n', '## Previous Day\n\nPrevious note: [[daily/2026-12-11]]\n\n<!-- DTM: replace this comment with a concise synthesis of the previous day. -->\n\n'))
        def context():
            with contextlib.redirect_stdout(io.StringIO()) as out:
                dtm.context(self.day, [], None, False, 10, 0)
            return json.loads(out.getvalue())
        self.assertEqual([item['type'] for item in context()['morning_patch_example']['changes']], ['morning-summary', 'focus'])
        dtm.apply_changes(self.day, self.patch([{'type':'morning-summary','text':'Recorded work.'}]))
        self.assertEqual(context()['morning_readiness'], {'summary':'complete','focus':'unset'})
        self.assertEqual([item['type'] for item in context()['morning_patch_example']['changes']], ['focus'])
        dtm.apply_changes(self.day, self.patch([{'type':'focus','tasks':[]}]))
        self.assertNotIn('morning_patch_example', context())
    def test_stale_snapshot_does_not_write(self):
        payload=self.patch([{'type':'activity','text':'Stale'}])
        self.note.write_text(self.note.read_text()+'\n')
        before=self.note.read_text()
        with self.assertRaises(dtm.DTMError): dtm.apply_changes(self.day,payload)
        self.assertEqual(before,self.note.read_text())

    def test_dated_recurrence_does_not_carry_off_day(self):
        recurrence = dtm.ROOT / 'dtm' / 'recurring-tasks.json'
        recurrence.write_text(json.dumps({'version':1,'tasks':[
            {'id':f'monday-{area}','task':f'{area} generated','area':area,'enabled':True,
             'schedule':{'frequency':'weekly','weekdays':['Monday']}}
            for area in ('personal','professional','schedule')]}))
        monday = date(2030,1,7)
        tuesday = date(2030,1,8)
        next_monday = date(2030,1,14)
        with patch.object(dtm,'RECURRENCE',recurrence):
            dtm.rollover(monday)
            monday_path = dtm.note_path(monday)
            monday_text = monday_path.read_text().replace('- [ ] personal generated <!-- recurring:monday-personal -->', '- [ ] personal generated <!-- recurring:monday-personal -->\n  - [ ] Ordinary unfinished child')
            monday_path.write_text(monday_text)
            dtm.rollover(tuesday)
            dtm.rollover(tuesday)
            carried = dtm.note_path(tuesday).read_text()
            for area in ('personal','professional','schedule'):
                self.assertNotIn(f'<!-- recurring:monday-{area} -->',carried)
            self.assertIn('- [ ] Ordinary unfinished child',carried)
            self.assertIn('<!-- recurring:monday-personal -->',monday_path.read_text())
            dtm.rollover(next_monday)
            dtm.rollover(next_monday)
            later = dtm.note_path(next_monday).read_text()
            for area in ('personal','professional','schedule'):
                self.assertEqual(later.count(f'<!-- recurring:monday-{area} -->'),1)

    def test_rollover_carries_unresolved_blockers(self):
        recurrence = dtm.ROOT / 'dtm' / 'recurring-tasks.json'
        recurrence.write_text(json.dumps({'version':1,'tasks':[]}))
        self.note.write_text(self.note.read_text().replace(
            '## Blockers\n\n',
            '## Blockers\n\n- Waiting on vendor response\n- Staging cluster out of memory\n\n'))
        with patch.object(dtm,'RECURRENCE',recurrence):
            tomorrow = date(2026,12,13)
            dtm.rollover(tomorrow)
            carried = dtm.section(dtm.note_path(tomorrow).read_text(),'Blockers')
            self.assertIn('- Waiting on vendor response',carried)
            self.assertIn('- Staging cluster out of memory',carried)
            dtm.apply_changes(tomorrow,{'snapshot':dtm.snapshot(dtm.note_path(tomorrow).read_text()),
                'changes':[{'type':'remove-blocker','text':'Waiting on vendor response'}]})
            dtm.rollover(date(2026,12,14))
            later = dtm.section(dtm.note_path(date(2026,12,14)).read_text(),'Blockers')
            self.assertIn('- Staging cluster out of memory',later)
            self.assertNotIn('Waiting on vendor response',later)
            dtm.apply_changes(date(2026,12,14),{'snapshot':dtm.snapshot(dtm.note_path(date(2026,12,14)).read_text()),
                'changes':[{'type':'remove-blocker','text':'Staging cluster out of memory'}]})
            dtm.rollover(date(2026,12,15))
            cleared = dtm.section(dtm.note_path(date(2026,12,15)).read_text(),'Blockers')
            self.assertIn('list only genuine blockers',cleared)
            self.assertNotIn('vendor response',cleared)
            self.assertNotIn('Staging cluster',cleared)

class FocusConsistencyLint(unittest.TestCase):
    """Focus consistency lint: numbered Focus items must match a top-level
    task wording in the same note from the rollout date. Matches completed
    tasks too (Focus is not trimmed when items complete); placeholder and
    intentionally empty morning Focus states are ignored; arbitrary numbered
    text is stale because apply's focus change only accepts exact outstanding
    top-level task wordings."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        (root / 'daily').mkdir()
        (root / 'dtm').mkdir()
        self.old = dtm.ROOT, dtm.DAILY, dtm.LOG
        dtm.ROOT, dtm.DAILY, dtm.LOG = root, root / 'daily', root / 'log.md'

    def tearDown(self):
        dtm.ROOT, dtm.DAILY, dtm.LOG = self.old
        self.temp.cleanup()

    def note(self, day, focus, tasks='- [ ] Parent\n  - [ ] Nested detail\n- [x] Shipped feature\n'):
        dtm.note_path(day).write_text(
            f'---\ntype: daily-note\ndate: {day.isoformat()}\nstatus: open\n---\n\n'
            f'## Previous Day\n\n## Focus\n\n{focus}\n\n## Blockers\n\n'
            f'## Personal To-Do\n\n{tasks}\n## Professional To-Do\n\n## Schedule & Recurring\n\n'
            '## Notes & Activity\n\n## Decisions\n\n## References\n\n## Open Questions\n')

    def lint(self, day=None):
        with patch.object(dtm, 'validate_recurrence', return_value=([], [])), contextlib.redirect_stdout(io.StringIO()) as out:
            return dtm.lint(day), out.getvalue()

    def test_open_and_completed_task_wordings_satisfy_check(self):
        self.note(date(2026, 12, 12), '1. Parent\n2. Shipped feature')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 0, out)

    def test_removed_task_wording_flagged(self):
        self.note(date(2026, 12, 12), '1. Parent\n2. Investigate the abandoned deploy failure')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 1)
        self.assertIn("daily/2026-12-12.md: stale Focus item does not match any top-level task wording: 'Investigate the abandoned deploy failure'", out)
        self.assertNotIn("'Parent'", out)

    def test_reworded_task_wording_flagged(self):
        self.note(date(2026, 12, 12), '1. Roll out the pipeline update',
                  tasks='- [x] Shipped feature\n- [ ] Roll out the simplified pipeline update\n')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 1)
        self.assertIn("stale Focus item does not match any top-level task wording: 'Roll out the pipeline update'", out)

    def test_nested_task_reference_flagged(self):
        self.note(date(2026, 12, 12), '1. Nested detail')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 1)
        self.assertIn("stale Focus item does not match any top-level task wording: 'Nested detail'", out)

    def test_placeholder_and_empty_morning_focus_states_ignored(self):
        day = date(2026, 12, 12)
        for body in ('',
                     '<!-- DTM: focus intentionally empty -->',
                     '<!-- Each numbered focus item must match a top-level To-Do item, never a nested subtask, and cover one distinct project or task only. -->',
                     'No prescribed focus: work is entirely optional and at the user\'s discretion.'):
            with self.subTest(focus=body[:40]):
                self.note(day, body)
                code, out = self.lint(day)
                self.assertEqual(code, 0, out)

    def test_arbitrary_numbered_text_is_stale_because_apply_never_permits_it(self):
        # apply's focus change only accepts exact outstanding top-level task
        # wordings, so a numbered item matching no task can only have arrived
        # out of band: it is stale, not a permitted prose entry.
        self.note(date(2026, 12, 12), '1. Rest day; no professional work planned.')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 1)
        self.assertIn("stale Focus item does not match any top-level task wording: 'Rest day; no professional work planned.'", out)

    def test_pre_rollout_notes_are_exempt(self):
        self.note(date(2026, 12, 6), '1. Shorthand focus that matches nothing')
        self.note(date(2026, 12, 7), '1. Parent')
        code, out = self.lint(date(2026, 12, 6))
        self.assertEqual(code, 0, out)

    def test_whole_vault_and_date_scoped_modes_report_the_same_stale_item(self):
        self.note(date(2026, 12, 8), '1. Roll out the simplified build templates from `ingest` to all other pipelines.')
        self.note(date(2026, 12, 9), '1. Parent')
        expected = ("daily/2026-12-08.md: stale Focus item does not match any top-level task wording: "
                    "'Roll out the simplified build templates from `ingest` to all other pipelines.'")
        code, scoped = self.lint(date(2026, 12, 8))
        self.assertEqual(code, 1)
        self.assertIn(expected, scoped)
        code, whole = self.lint()
        self.assertEqual(code, 1)
        self.assertIn(expected, whole)
        self.assertIn('Checked 2 Daily Note(s): 1 error(s)', whole)
        code, clean = self.lint(date(2026, 12, 9))
        self.assertEqual(code, 0, clean)

    def test_match_ignores_surrounding_whitespace_only(self):
        self.note(date(2026, 12, 12), '1. Parent ')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 0, out)
        self.note(date(2026, 12, 12), '1. parent')
        code, out = self.lint(date(2026, 12, 12))
        self.assertEqual(code, 1)
        self.assertIn("stale Focus item does not match any top-level task wording: 'parent'", out)


if __name__ == '__main__': unittest.main()
