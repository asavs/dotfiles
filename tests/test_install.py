"""Linux integration tests: Python 3.11+, libseccomp, chezmoi, Git and OMP."""
import ctypes
import errno
import json
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
WORKERS = ('advised', 'candidate', 'patch-trial', 'research')
REPO_ONLY = {'.gitignore', 'README.md', 'LICENSE', 'scripts', 'tests'}
BIN_FILES = {'.local/bin/lead', '.local/bin/backup-workspace', '.local/bin/harden-vm-memory'}
FILES = {
    'AGENTS.md', *BIN_FILES, '.omp/config.yml', '.omp/lead.md', '.omp/lead.yml',
    '.omp/agent/extensions/arity.ts', '.omp/agent/extensions/compute.ts',
    '.omp/agent/config.yml', '.omp/agent/RULES.md', '.omp/shell.sh', '.bashrc',
    *(f'.omp/agent/agents/{name}.md' for name in WORKERS),
}
DIRS = {str(p) for file in FILES for p in Path(file).parents if p != Path('.')} | {'biograph'}


def deny_network():
    # Offline flags alone do not prevent provider discovery. Fail closed before exec.
    lib = ctypes.CDLL('libseccomp.so.2')
    lib.seccomp_init.restype = ctypes.c_void_p
    ctx = ctypes.c_void_p(lib.seccomp_init(0x7fff0000))  # SCMP_ACT_ALLOW
    if not ctx:
        raise RuntimeError('seccomp_init failed')
    for name in (b'socket', b'connect', b'io_uring_setup'):
        nr = lib.seccomp_syscall_resolve_name(name)
        if nr < 0 or lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, nr, 0):
            raise RuntimeError(f'cannot block {name}')
    if lib.seccomp_load(ctx):
        raise RuntimeError('cannot install network filter')


class InstalledHome(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        self.home = self.tmp / 'home'
        self.home.mkdir(mode=0o700)
        self.source = self.home / '.local/share/chezmoi'
        self.source.mkdir(parents=True)
        # Copy the public checkout exactly, without Git state or ignored local files.
        listed = self.tool('git', 'ls-files', '-z', '--cached', '--others',
                           '--exclude-standard', cwd=ROOT)
        for name in filter(None, listed.split('\0')):
            src = ROOT / name
            if not src.exists() and not src.is_symlink():
                continue  # Removed from the worktree but still in the index.
            self.assertFalse(src.is_symlink(), f'symlink in {name}')
            self.assertEqual(src.resolve(strict=True), src, f'path escapes checkout: {name}')
            self.assertTrue(src.is_file(), name)
            dest = self.source / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src, dest)
        for name in REPO_ONLY:
            self.assertTrue((self.source / name).exists(), name)
        self.assertFalse((self.source / '.git').exists())
        self.assertFalse((self.source / 'home').exists())
        self.prepare_install()
        self.chez('init')  # No repository argument: use only the local source.
        self.chez('apply', '--error-on-conflict')

    def prepare_install(self):
        pass

    def assert_install_paths(self):
        self.assertEqual(set(json.loads(self.chez('dump', '--format=json'))), DIRS | FILES)
        for name in REPO_ONLY | {'home', '.chezmoiroot', '.git'}:
            self.assertFalse((self.home / name).exists(), name)

    def tool(self, name, *args, cwd=None, expect=0, **env):
        exe = shutil.which(name)
        self.assertIsNotNone(exe, f'{name} is required')
        result = subprocess.run(
            [exe, *args], cwd=cwd or self.home, umask=0, preexec_fn=deny_network,
            env={'HOME': str(self.home), 'TMPDIR': str(self.tmp), 'XDG_RUNTIME_DIR': str(self.tmp),
                 'PATH': '/usr/bin:/bin', 'GIT_CONFIG_NOSYSTEM': '1', 'PI_DISABLE_LSPMUX': '1',
                 'AWS_EC2_METADATA_DISABLED': 'true', **env},
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, expect, result.stderr)
        return result.stdout

    def chez(self, *args, **kwargs):
        return self.tool('chezmoi', '--refresh-externals=never', '--no-tty', *args, **kwargs)


class ExistingBoardInstall(InstalledHome):
    contents = '# My board\n'
    mode = 0o640

    def prepare_install(self):
        self.home.joinpath('TODO.md').write_text(self.contents)
        self.home.joinpath('TODO.md').chmod(self.mode)

    def test_existing_board_not_modified(self):
        board = self.home / 'TODO.md'
        self.assertEqual(board.read_text(), self.contents)
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), self.mode)
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')


class EmptyBoardInstall(ExistingBoardInstall):
    contents = ''


class ExistingBiographInstall(InstalledHome):
    readme = '# Custom node 0\n'
    agents = 'Custom biographer.\n'

    def prepare_install(self):
        bio = self.home / 'biograph'
        bio.mkdir(mode=0o700)
        (bio / 'README.md').write_text(self.readme)
        (bio / 'README.md').chmod(0o640)
        (bio / 'AGENTS.md').write_text(self.agents)
        (bio / 'AGENTS.md').chmod(0o640)

    def test_existing_biograph_not_modified(self):
        bio = self.home / 'biograph'
        self.assertEqual((bio / 'README.md').read_text(), self.readme)
        self.assertEqual((bio / 'AGENTS.md').read_text(), self.agents)
        self.assertEqual(stat.S_IMODE((bio / 'README.md').stat().st_mode), 0o640)
        self.assertEqual(stat.S_IMODE((bio / 'AGENTS.md').stat().st_mode), 0o640)
        self.assertTrue((bio / '.git').is_dir())
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')


class LinkedBiographInstall(InstalledHome):
    def prepare_install(self):
        self.other = self.tmp / 'outside'
        self.other.mkdir()
        (self.home / 'biograph').symlink_to(self.other)

    def test_install_never_writes_through_a_link(self):
        self.assertTrue((self.home / 'biograph').is_symlink())
        self.assertEqual(list(self.other.iterdir()), [])


class PersonalBiographInstall(InstalledHome):
    def prepare_install(self):
        self.tool('git', 'config', '--global', 'user.name', 'Local Author')
        self.tool('git', 'config', '--global', 'user.email', 'author@example.org')
        bio = self.home / 'biograph'
        bio.mkdir(mode=0o700)
        (bio / 'README.md').touch(mode=0o600)
        (bio / 'AGENTS.md').symlink_to('missing.md')

    def test_keep_personal_identity_empty_page_and_dangling_link(self):
        bio = self.home / 'biograph'
        self.chez('apply', '--error-on-conflict')
        self.assertEqual((bio / 'README.md').read_bytes(), b'')
        self.assertEqual(str((bio / 'AGENTS.md').readlink()), 'missing.md')
        self.assertFalse((bio / 'missing.md').exists())
        self.assertEqual(self.tool('git', 'config', 'user.name', cwd=bio).strip(), 'Local Author')
        self.assertEqual(self.tool('git', 'config', 'user.email', cwd=bio).strip(), 'author@example.org')


class BoardSymlinkInstall(InstalledHome):
    def prepare_install(self):
        target = self.home / 'my-board.md'
        target.write_text('# Private board\n')
        target.chmod(0o640)
        (self.home / 'TODO.md').symlink_to(target.name)

    def test_symlink_and_target_not_modified(self):
        board = self.home / 'TODO.md'
        target = self.home / 'my-board.md'
        self.assertTrue(board.is_symlink())
        self.assertEqual(board.readlink(), Path(target.name))
        self.assertEqual(target.read_text(), '# Private board\n')
        self.assertEqual(stat.S_IMODE(target.stat().st_mode), 0o640)
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')


class DanglingBoardSymlinkInstall(InstalledHome):
    def prepare_install(self):
        (self.home / 'TODO.md').symlink_to('missing-board.md')

    def test_dangling_symlink_not_modified(self):
        board = self.home / 'TODO.md'
        self.assertTrue(board.is_symlink())
        self.assertEqual(board.readlink(), Path('missing-board.md'))
        self.assertFalse((self.home / 'missing-board.md').exists())
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')


class UpgradeInstall(InstalledHome):
    def prepare_install(self):
        nested = self.source / 'home'
        nested.mkdir()
        for path in self.source.iterdir():
            if path != nested and path.name not in REPO_ONLY:
                path.rename(nested / path.name)
        (self.source / '.chezmoiroot').write_text('home\n')

    def test_upgrade_from_nested_source(self):
        self.assert_install_paths()
        board = self.home / 'TODO.md'
        personal = {board: board.read_text() + '\nMy private board edit.\n',
                    self.home / '.omp/agent/notes.md': 'My private notes.\n'}
        for path, text in personal.items():
            path.write_text(text)
            path.chmod(0o640)

        # Change only the checkout layout, preserving the existing chezmoi state.
        nested = self.source / 'home'
        for path in nested.iterdir():
            path.rename(self.source / path.name)
        nested.rmdir()
        (self.source / '.chezmoiroot').unlink()
        self.chez('apply', '--error-on-conflict')
        self.assert_install_paths()
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')
        for path, text in personal.items():
            self.assertEqual(path.read_text(), text)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)


class ShellSetup(InstalledHome):
    def prepare_install(self):
        self.home.joinpath('.bashrc').write_text('MINE=kept\n')

    def test_plain_omp_opens_donna_only_at_home(self):
        fake = self.home / '.local/bin/omp'
        fake.write_text('#!/bin/sh\necho "$@"\n')
        fake.chmod(0o700)
        (self.home / 'Projects').mkdir()
        donna = f'--allow-home --config {self.home}/.omp/config.yml'
        for cwd, command, expected in [
                ('~', 'omp', donna), ('~', 'omp -c', donna + ' -c'), ('~', 'omp login', 'login'),
                ('~/Projects', 'omp', ''), ('~/Projects', 'omp -c', '-c')]:
            with self.subTest(cwd=cwd, command=command):
                out = self.tool('bash', '-ic', f'cd {cwd} && echo "$MINE" && {command}')
                self.assertEqual(out.splitlines()[-2:], ['kept', expected])  # Ubuntu may greet first.

    def test_rc_line_added_once(self):
        rc = self.home / '.bashrc'
        installed = rc.read_text()
        rc.write_text(installed + 'LATER=1\n')
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(rc.read_text(), installed + 'LATER=1\n')


class OmpSettings(InstalledHome):
    def test_update_keeps_settings_saved_by_omp(self):
        config = self.home / '.omp/agent/config.yml'
        saved = config.read_text() + 'setupVersion: 3\n'
        config.write_text(saved)
        seed = self.source / 'dot_omp/private_agent/create_private_config.yml'
        seed.write_text(seed.read_text() + '# Upstream change.\n')
        role = self.source / 'private_AGENTS.md'
        role.write_text(role.read_text() + 'Upstream change.\n')
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(config.read_text(), saved)
        self.assertIn('Upstream change.', (self.home / 'AGENTS.md').read_text())
        self.assertEqual(self.chez('status'), '')


class ExistingSetup(InstalledHome):
    def test_first_init_refuses_an_existing_setup(self):
        self.chez('init')  # Our own earlier install is fine.
        (self.home / '.config/chezmoi/chezmoi.toml').unlink()
        role = self.home / 'AGENTS.md'
        role.write_text('Mine.\n')
        self.chez('init', '--apply', expect=1)
        self.assertEqual(role.read_text(), 'Mine.\n')


class InstallTests(InstalledHome):
    def test_clean_install_and_guarded_update(self):
        self.assert_install_paths()
        self.chez('verify')
        for name in DIRS | FILES:
            mode = 0o700 if name in DIRS or name in BIN_FILES else 0o600
            self.assertEqual(stat.S_IMODE((self.home / name).stat().st_mode), mode, name)
        board = self.home / 'TODO.md'
        seed = self.source / 'create_private_TODO.md'
        self.assertEqual(board.read_text(), seed.read_text())
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o600)
        bio = self.home / 'biograph'
        self.assertTrue((bio / '.git').is_dir())
        for name in ('README.md', 'AGENTS.md'):
            seeded = bio / name
            self.assertEqual(seeded.read_text(),
                             (self.source / f'private_biograph/create_private_{name}').read_text())
            self.assertEqual(stat.S_IMODE(seeded.stat().st_mode), 0o600)
        # Biographer commits must succeed on a fresh account with no global Git identity.
        self.tool('git', '-C', bio, 'add', 'README.md', 'AGENTS.md')
        self.tool('git', '-C', bio, 'commit', '-q', '-m', 'Initial biograph seed')
        self.assertEqual(self.tool('git', '-C', bio, 'log', '-1', '--format=%an <%ae>').strip(),
                         'Biographer <biographer@localhost>')
        self.assertFalse((self.home / '.gitconfig').exists())
        # Verify harden-vm-memory writes system-wide user drop-in and scales by RAM.
        harden_out = self.tool('bash', str(self.home / '.local/bin/harden-vm-memory'), '--dry-run',
                               TOTAL_MB_OVERRIDE='4096')
        self.assertIn('tern_dropin=/etc/systemd/user/tern-remote.service.d/50-memory.conf', harden_out)
        # Verify setup-vm-user.sh dry-run accepts everyday usernames and refuses reserved/admin names.
        setup_script = str(ROOT / 'scripts/setup-vm-user.sh')
        setup_out = self.tool('sh', setup_script, '--dry-run', 'asa')
        self.assertIn('user=asa home=/home/asa sudo=no', setup_out)
        self.assertIn('/etc/systemd/user/tern-remote.service.d/50-memory.conf', setup_out)
        for bad in ('admin', 'root', 'Asa', 'bad name'):
            self.tool('sh', setup_script, '--dry-run', bad, expect=2)

        personal = ['.omp/agent/models.yml', '.omp/agent/sessions/local.jsonl']
        for name in personal:
            path = self.home / name
            path.parent.mkdir(mode=0o700, exist_ok=True)
            path.touch(mode=0o600)
            path.write_text('{}\n')
        role = self.home / 'AGENTS.md'
        original = role.stat().st_mtime_ns
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(role.stat().st_mtime_ns, original)
        self.assertEqual(self.chez('status'), '')

        completed = board.read_text().replace('[ ]', '[x]', 1)
        self.assertNotEqual(completed, board.read_text())
        board.write_text(completed)
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(board.read_text(), completed)
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o600)
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')

        seed.write_text(seed.read_text() + '\nUpstream seed change.\n')
        source = self.source / 'private_AGENTS.md'
        updated = role.read_text() + '\nUpdated role.\n'
        source.write_text(updated)
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(role.read_text(), updated)
        self.assertEqual(board.read_text(), completed)
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o600)
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')

        board.write_text('')
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(board.read_text(), '')
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o600)
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')

        board.unlink()
        # Deleting a seeded path is a conflict with chezmoi's recorded entry state.
        self.chez('apply', '--error-on-conflict', expect=1)
        self.assertFalse(board.exists())
        self.chez('apply', '--force', board)
        self.assertEqual(board.read_text(), seed.read_text())
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o600)
        self.assertEqual(self.chez('status'), '')
        self.chez('verify')

        role.write_text('Local edit.\n')
        source.write_text(updated + 'Another update.\n')
        self.chez('apply', '--error-on-conflict', expect=1)
        self.assertEqual(role.read_text(), 'Local edit.\n')
        self.assertEqual(board.read_text(), seed.read_text())
        self.assertEqual(stat.S_IMODE(board.stat().st_mode), 0o600)
        for name in personal:
            path = self.home / name
            self.assertEqual(path.read_text(), '{}\n', name)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600, name)

    def test_native_omp_scopes(self):
        agent = self.home / '.omp/agent'
        (agent / 'models.yml').write_text('''providers:
  fixture:
    baseUrl: file:///dev/null
    auth: none
    api: openai-responses
    models: [{id: offline, name: Offline}, {id: claude-opus-4-6, name: Alternative}, {id: gemini-3-flash, name: Third}]
''')
        probe = self.tmp / 'startup.mjs'
        probe.write_text('''import {writeFileSync, mkdirSync, symlinkSync, unlinkSync} from 'node:fs';
import assert from 'node:assert/strict';
import arity, {expand, lineup, localEdit, permitsEdit} from 'file://EXTENSION';
export default pi => {
  // OMP scopes flag values to their registering extension.
  arity(pi);
  pi.on('session_start', async (_, ctx) => {
  try {
    const task = pi.getAllTools().find(tool => tool.name === 'task');
    const item = {name:'Operator', task:'Use the assigned private tab', solutionSpace:'Plan a meeting'};
    const input = {context:'Scheduling: Find a time in UTC.', tasks:[item]};
    const dispatch = (params, extra = {}) => expand(pi, {toolName:'task', input:params, ...extra}, ctx);
    const result = await dispatch(input);
    const web = {context:'Analysis: compare public sources', tasks:[{agent:'research', task:'Check the evidence'}]};
    const coding = {context:'Coding: repair the parser', tasks:[{task:'Fix the parser'}]};
    const count = Number(process.env.EXPECTED);
    if (process.env.SCOPE === 'lead_apply') {
        for (const agent of ['task', 'patch-trial']) {
            const run = await dispatch({context:'Coding: fix the parser', tasks:[{agent, task:'Fix it', isolated:true}]});
            assert.equal(run.block, true);
        }
    }
    if (count === 1) {
        for (const topic of ['Analysis','Scheduling','Drafting','General','Coding','Troubleshooting']) {
            assert.equal(await dispatch({...input, context:topic + ': do the work'}), undefined);
        }
        assert.equal(await dispatch(web), undefined);
        assert.equal(await dispatch(coding), undefined);
        assert.equal((await dispatch({...coding, tasks:[{agent:'patch-trial',task:'Fix it'}]})).block, true);
    } else if (process.env.SCOPE === 'project') {
        assert.equal(result, undefined);
        assert.equal(await dispatch(web), undefined);
    } else {
        const reports = (await dispatch(web)).input.tasks;
        assert.equal(reports.length, count);
        assert.equal(new Set(reports.map(t => t.model)).size, count);
        assert(reports.every(t => t.agent === 'research' && t.task === web.tasks[0].task));
        assert.equal(await dispatch({...web, tasks:reports}), undefined);
        assert.equal(await dispatch({...web, context:'Private question'}), undefined);
        assert.equal(result.input.tasks.filter(t => t.agent === 'candidate').length, count - 1);
        assert.deepEqual(result.input.tasks[0], item);
        const changes = (await dispatch(coding)).input.tasks;
        assert.equal(changes.length, count);
        assert.deepEqual(changes[0], coding.tasks[0]);
        assert(changes.slice(1).every(t => t.agent === (process.env.SCOPE === 'home' ? 'candidate' : 'scout')));
    }
    if (count === 3 && ['home','lead'].includes(process.env.SCOPE)) {
        const batch = result.input;
        assert.equal(batch.tasks.length, 3);
        assert.deepEqual(batch.tasks[0], item);
        assert.equal(batch.wake, 'all');
        assert.equal(new Set(batch.tasks.map(t => t.name)).size, 3);
        const proposals = batch.tasks.slice(1);
        for (const choice of proposals) {
            assert.equal(choice.agent, 'candidate');
            assert(!JSON.stringify(choice).includes('private tab'));
        }
        assert.equal(new Set(proposals.map(t => t.model)).size, 2);
        for (const variant of [{agent:'advised'}, {model:'fixture/offline'}, {isolated:true}]) {
            assert.equal(await dispatch({...input, tasks:[{...item, ...variant}]}), undefined);
        }
        assert.equal(await dispatch({...input, context:'Private account details'}), undefined);
        assert.equal(await dispatch(input, {masked:true}), undefined);
        assert.equal(await dispatch(batch), undefined);
        const nested = {...ctx, agent:{kind:'sub'}};
        assert.equal(await expand(pi, {toolName:'task', input}, nested), undefined);
        const dir = process.env.HOME + '/Research/arity';
        mkdirSync(dir, {recursive:true});
        const one = {selector:proposals[0].model, family:'first'};
        const two = {selector:proposals[1].model, family:'second'};
        assert.deepEqual(await lineup([], 'drafting', dir), []);
        assert.deepEqual(await lineup([one], 'drafting', dir), [one.selector]);
        const accepted = (selector, actual) => `route ${selector} ${actual} direct yes`;
        const scheduling = dir + '/2026-01-01-proposal-scheduling-a.md';
        writeFileSync(scheduling, accepted(two.selector, two.selector + ':high'));
        assert.equal((await dispatch(input)).input.tasks[1].model, two.selector);
        assert.deepEqual(await lineup([one, two], 'read-scheduling', dir), [one.selector, two.selector]);
        const same = {selector:'fixture/other', family:'second'};
        assert.deepEqual(await lineup([two, same, one], 'proposal-scheduling', dir), [two.selector, one.selector]);
        const auto = {...two, selector:two.selector + ':auto'};
        const low = {...two, selector:two.selector + ':low'};
        const history = dir + '/2026-01-01-read-analysis-a.md';
        const readJob = {context:'Analysis: reconcile two files', tasks:[{task:'Find the mismatch'}]};
        const first = async () => (await dispatch(readJob)).input.tasks[0].model;
        const initial = await first();
        const other = proposals.find(p => p.model !== initial).model;
        writeFileSync(history, [
            accepted(other, other + ':auto'), accepted(other, other),
            accepted(other, 'other-provider/' + other.split('/')[1] + ':low'),
            `route ${other} ${other}:low fallback yes`, `route ${other} ${other}:low unknown yes`,
            accepted(low.selector, two.selector + ':high'),
        ].join('\\n'));
        assert.equal(await first(), initial);
        assert.deepEqual(await lineup([one, low], 'read-analysis', dir), [one.selector, low.selector]);
        writeFileSync(history, accepted(auto.selector, low.selector));
        assert.deepEqual(await lineup([one, auto], 'read-analysis', dir), [auto.selector, one.selector]);
        assert.deepEqual(await lineup([one, low], 'read-analysis', dir), [one.selector, low.selector]);
        writeFileSync(history, accepted(low.selector, low.selector));
        assert.deepEqual(await lineup([one, low], 'read-analysis', dir), [low.selector, one.selector]);
        writeFileSync(history, accepted(other, other + ':low'));
        assert.equal(await first(), other);
        writeFileSync(history, `route ${initial} ${initial}:low direct no`);
        assert.notEqual(await first(), initial);
        // The manager and secretary share this temporary home.
        unlinkSync(history);
        unlinkSync(scheduling);
        for (const agent of ['scout','candidate','patch-trial']) {
            const objective = {agent,task:'Find the first mismatch in sample.csv',solutionSpace:'One answer'};
            if (agent === 'patch-trial') {
                assert.equal((await dispatch({...input, tasks:[objective]})).block, true);
                objective.isolated = true;
            }
            const run = await dispatch({context:'Analysis: reconcile sample.csv', tasks:[objective]});
            if (agent === 'patch-trial' && process.env.SCOPE !== 'lead') {
                assert.equal(run.block, true);
                continue;
            }
            assert.equal(run.input.tasks.length, 3);
            assert.equal(new Set(run.input.tasks.map(t => t.model)).size, 3);
            for (const attempt of run.input.tasks) {
                assert.equal(attempt.task, objective.task);
                assert.equal(attempt.agent, agent);
                assert.equal(attempt.isolated, objective.isolated);
            }
        }
        for (const [topic, role] of [['Analysis','scout'], ['Drafting','candidate']]) {
            const run = await dispatch({context:topic+': reconcile sample.csv', tasks:[{task:'Find the discrepancy'}]});
            assert.equal(run.input.tasks.length, 3);
            assert(run.input.tasks.every(t => t.agent === role && t.task === 'Find the discrepancy'));
        }
        if (process.env.SCOPE === 'lead') {
            coding.tasks[0].isolated = true;
            const patches = (await dispatch(coding)).input.tasks;
            assert.equal(patches.length, 3);
            assert(patches.every(t => t.isolated && t.agent === 'patch-trial'));
        }
        assert(localEdit(ctx.cwd, 'src/new.ts'));
        assert(permitsEdit(pi, ctx.cwd, {path:'[src/new.ts#0123]'}));
        assert(permitsEdit(pi, ctx.cwd, {paths:['src/a.ts','src/b.ts']}));
        assert(!permitsEdit(pi, ctx.cwd, {path:'[../wrong#0123]'}));
        assert(!permitsEdit(pi, ctx.cwd, {paths:['src/a.ts','../wrong']}));
        assert(!permitsEdit(pi, ctx.cwd, {paths:['src/a.ts'], input:'MV ../wrong'}));
        assert(!permitsEdit(pi, ctx.cwd, {input:'no normalized targets'}));
        for (const path of ['../wrong', '.git/config', 'agent://someone', '.omp/config.yml']) {
            assert(!localEdit(ctx.cwd, path));
        }
        symlinkSync('/nonexistent', ctx.cwd + '/dangling');
        assert(!localEdit(ctx.cwd, 'dangling/file'));
        mkdirSync(ctx.cwd + '/.omp/agents', {recursive:true});
        writeFileSync(ctx.cwd + '/.omp/agents/candidate.md', 'Untrusted override');
        assert.equal(await dispatch(input), undefined);
    }
    writeFileSync(process.env.REPORT, JSON.stringify({
        cwd: ctx.cwd, prompt: ctx.getSystemPrompt(),
        workers: pi.getActiveTools().includes('task') && task.description,
    }));
  } catch (error) {
    writeFileSync(process.env.REPORT, JSON.stringify({error: error.stack}));
  }
  });
}
'''.replace('EXTENSION', str(agent / 'extensions/arity.ts')))
        routes = self.tmp / 'routes.yml'
        routes.write_text('''modelRoles:
  astra: fixture/offline
  neon: fixture/claude-opus-4-6
  deepseek: fixture/gemini-3-flash
''')
        project = self.home / 'Projects/sample'
        self.tool('git', 'init', '-q', '--template=', project)
        (project / 'AGENTS.md').write_text('Checkout-specific instructions.\n')
        auto_apply = self.tmp / 'apply.yml'
        auto_apply.write_text('task: {isolation: {enabled: true, apply: true}}')
        # Only the auto-discovered extension can claim this flag. No probe or
        # provider call: OMP rejects unknown CLI options before RPC startup.
        startup = ['--allow-home', '--mode', 'rpc', '--no-session', '--no-ui', '--no-title',
                   '--no-lsp', '--no-pty', '--offline', '--no-skills', '--model', 'fixture/offline']
        self.tool('omp', *startup, '--arity', '3')
        self.tool('omp', *startup, '--no-extensions', '--arity', '3', expect=2)
        preference = self.home / '.omp/arity'
        for scope, cwd, default, arity, expected in [
                ('home', self.home, '@opus, @slow', None, 1),
                ('home', self.home, '@opus, @slow', '3', 3),
                ('project', project, '@slow', '3', 3),
                ('lead_apply', project, '@neon, @slow', '1', 1),
                ('lead_apply', project, '@neon, @slow', '3', 3),
                ('lead', project, '@neon, @slow', 'invalid', 1),
                ('lead', project, '@neon, @slow', None, 2),
                ('lead', project, '@neon, @slow', '3', 3)]:
            with self.subTest(scope=scope, arity=arity):
                lead = scope.startswith('lead')
                overlay = {'home': ['--config', self.home / '.omp/config.yml'],
                           'lead': ['--config', self.home / '.omp/lead.yml']}.get('lead' if lead else scope, [])
                if scope == 'lead_apply':
                    overlay += ['--config', auto_apply]
                config = json.loads(self.tool('omp', 'config', 'list', '--json', *overlay, cwd=cwd))
                self.assertEqual(config['modelRoles']['value']['default'], default)
                self.assertEqual(config['tools.approvalMode']['value'], 'yolo')
                self.assertIn('stencil/*', config['enabledModels']['value'])
                self.assertEqual(config['task.isolation.enabled']['value'], lead)
                # Donna and leads remember; ordinary checkouts stay opted out.
                self.assertEqual(config['memory.backend']['value'], 'off' if scope == 'project' else 'local')
                self.assertEqual(config['autolearn.enabled']['value'], scope != 'project')
                if lead:
                    self.assertEqual(config['task.isolation.apply']['value'], scope == 'lead_apply')
                    overlay += ['--append-system-prompt', self.home / '.omp/lead.md']
                report = self.tmp / f'{scope}-{arity}.json'
                if lead:
                    preference.write_text('2\n')
                flags = ['--arity', arity] if arity is not None else []
                # EOF on RPC stdin: inspect startup only, never submit a prompt.
                self.tool('omp', *startup, '--cwd', cwd,
                          '--no-extensions', '-e', probe, *flags, *overlay, '--config', routes,
                          cwd=cwd, REPORT=str(report), SCOPE=scope, EXPECTED=str(expected))
                data = json.loads(report.read_text())
                self.assertNotIn('error', data)
                self.assertEqual(data['cwd'], str(cwd))
                prompt = '\n'.join(data['prompt'])
                for path, expected in [(self.home / 'AGENTS.md', cwd == self.home),
                                       (project / 'AGENTS.md', cwd == project),
                                       (self.home / '.omp/lead.md', lead), (agent / 'RULES.md', True)]:
                    self.assertEqual(path.read_text().strip() in prompt, expected, path.name)
                for name in WORKERS:
                    self.assertIn(f'`{name}`', data['workers'])
