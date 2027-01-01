"""Exercise the installed helper at its command boundary, without a desktop."""
import json
import shutil
import sys
import uuid

from test_install import InstalledHome


TERN = '''import json, os, sys
args = sys.argv[1:]
with open('calls', 'a') as log:
    print(json.dumps(args), file=log)
if args == ['inspect', '--json']:
    socket = os.environ.get('TERN_DAEMON_SOCKET')
    if socket and not os.path.exists(socket):
        sys.exit('no Tern is running')
    print(os.environ['STATE'])
elif args[:2] == ['new', 'tab']:
    print('new-pane')
elif args[0] == os.environ['FAIL']:
    sys.exit('command failed')
elif args[0] not in ('focus', 'rename'):
    sys.exit('unexpected command')
'''
INSPECT = ['inspect', '--json']
SID = str(uuid.uuid5(uuid.NAMESPACE_URL, 'omp:lead:sample'))


class LeadTests(InstalledHome):
    def setUp(self):
        super().setUp()
        self.project = self.home / 'Projects/sample'
        self.tool('git', 'init', '-q', '--template=', self.project)
        self.bin = self.home / '.local/bin'
        (self.bin / 'git').symlink_to(shutil.which('git'))
        tern = self.bin / 'tern'
        tern.write_text(f'#!{sys.executable}\n' + TERN)
        tern.chmod(0o700)
        (self.bin / 'omp').symlink_to(tern)

    def lead(self, *args, panes=(), focused=('original',), expect=0, fail=''):
        blocks = [{'id': name, 'focused': True} for name in focused]
        tab = {'shown': True, 'blocks': blocks}
        state = {'panes': panes, 'sessions': [{'shown': True, 'tabs': [tab]}]}
        log = self.home / 'calls'
        log.write_text('')
        output = self.tool(sys.executable, '-I', '-B', self.bin / 'lead', *args, expect=expect,
                           PATH=str(self.bin), STATE=json.dumps(state), FAIL=fail)
        if expect:
            self.assertEqual(output, '')
        else:
            self.assertIn(f'sample: {self.project} | session {SID} | pane ', output)
        return [json.loads(line) for line in log.read_text().splitlines()]

    def test_handoff_restores_focus_unless_requested(self):
        root = str(self.project)
        launch = ['new', 'tab', '--cwd', root, '--', str(self.bin / 'omp'),
                  '--cwd', root, '--session-id', SID, '--config', str(self.home / '.omp/lead.yml'),
                  '--append-system-prompt', str(self.home / '.omp/lead.md')]
        for flags, target in [((), 'original'), (('--focus',), 'new-pane')]:
            with self.subTest(flags=flags):
                self.assertEqual(self.lead(*flags, 'sample'), [
                    INSPECT, launch, ['rename', 'new-pane', 'sample'], ['focus', target]])
        self.assertEqual(self.lead('sample', fail='rename', expect=1), [
            INSPECT, launch, ['rename', 'new-pane', 'sample'], ['focus', 'original']])

    def test_reuse_before_and_after_session_save(self):
        pane = {'pane': 'live', 'cwd': str(self.project / '../sample')}
        for identity in [{'args': ['omp', '--session-id', SID]},
                         {'args': ['omp', f'--session-id={SID}']},
                         {'omp_session_file': f'saved_{SID}.jsonl'}]:
            with self.subTest(identity=identity):
                live = [pane | identity]
                self.assertEqual(self.lead('sample', panes=live), [INSPECT])
                self.assertEqual(self.lead('--focus', 'sample', panes=live),
                                 [INSPECT, ['focus', 'live']])
        unrelated = [pane | {'args': ['omp', SID]},
                     pane | {'args': ['omp', '--session-id', SID], 'omp_session_file': 'other.jsonl'},
                     pane | {'omp_session_file': f'saved_{SID}.jsonl', 'exited': 0}]
        self.assertEqual(self.lead('sample', panes=unrelated)[1][:2], ['new', 'tab'])

    def test_refuse_wrong_directory_or_ambiguous_destination(self):
        pane = {'pane': 'one', 'cwd': str(self.project), 'omp_session_file': f'saved_{SID}.jsonl'}
        for panes in [[pane | {'cwd': str(self.home)}], [pane, pane | {'pane': 'two'}]]:
            self.assertEqual(self.lead('--focus', 'sample', panes=panes, expect=1), [INSPECT])
        for focused in [(), ('one', 'two')]:
            self.assertEqual(self.lead('sample', focused=focused, expect=1), [INSPECT])

    def test_linked_worktree_on_unborn_branch(self):
        main = self.project.rename(self.home / 'main')
        self.tool('git', 'worktree', 'add', '--orphan', '-b', 'linked', self.project, cwd=main)
        self.assertEqual(self.lead('sample')[1][:2], ['new', 'tab'])

    def test_refuse_invalid_checkout_before_inspection(self):
        projects = self.project.parent
        self.tool('git', 'init', '-q', '--template=', projects)
        (projects / 'link').symlink_to(self.project)
        (projects / 'plain').mkdir()
        (projects / 'empty/.git').mkdir(parents=True)
        (projects / 'broken').mkdir()
        (projects / 'broken/.git').write_text('gitdir: missing\n')
        (projects / 'alias').mkdir()
        (projects / 'alias/.git').symlink_to(self.project / '.git')
        for slug in ('../sample', 'missing', 'link', 'plain', 'empty', 'broken', 'alias', 'sample/subdir'):
            with self.subTest(slug=slug):
                self.assertEqual(self.lead(slug, expect=2), [])

    def test_biograph_manager_root_and_refuse_symlink(self):
        bio = self.home / 'biograph'
        bio_sid = str(uuid.uuid5(uuid.NAMESPACE_URL, 'omp:lead:biograph'))
        launch = ['new', 'tab', '--cwd', str(bio), '--', str(self.bin / 'omp'),
                  '--cwd', str(bio), '--session-id', bio_sid,
                  '--config', str(self.home / '.omp/lead.yml'),
                  '--append-system-prompt', str(self.home / '.omp/lead.md')]
        blocks = [{'id': 'original', 'focused': True}]
        state = {'panes': [], 'sessions': [{'shown': True, 'tabs': [{'shown': True, 'blocks': blocks}]}]}
        log = self.home / 'calls'
        log.write_text('')
        output = self.tool(sys.executable, '-I', '-B', self.bin / 'lead', 'biograph',
                           PATH=str(self.bin), STATE=json.dumps(state), FAIL='')
        self.assertIn(f'biograph: {bio} | session {bio_sid} | pane ', output)
        self.assertEqual([json.loads(line) for line in log.read_text().splitlines()], [
            INSPECT, launch, ['rename', 'new-pane', 'biograph'], ['focus', 'original']])
        # Refuse symlinked ~/biograph.
        moved = self.home / 'moved-biograph'
        bio.rename(moved)
        bio.symlink_to(moved)
        self.assertEqual(self.lead('biograph', expect=2), [])
