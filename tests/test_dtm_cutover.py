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
        result = self.cli('complete','--date',str(self.day),'--snapshot',dtm.snapshot(self.note.read_text()),'--task','Final','--section','Personal To-Do','--ancestor','Parent')
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertIn('  - [x] Final',self.note.read_text())
        self.assertIn('- [ ] Final',dtm.section(self.note.read_text(),'Professional To-Do'))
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

if __name__ == '__main__': unittest.main()
