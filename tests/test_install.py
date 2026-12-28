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
WORKERS = ('advised', 'research', 'researcher')
FILES = {
    'AGENTS.md', '.local/bin/lead', '.omp/config.yml', '.omp/lead.md', '.omp/lead.yml',
    '.omp/agent/config.yml', '.omp/agent/RULES.md',
    *(f'.omp/agent/agents/{name}.md' for name in WORKERS),
}
DIRS = {str(p) for file in FILES for p in Path(file).parents if p != Path('.')}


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
        # Include the actual tests in the local checkout, but never copy Git state.
        shutil.copyfile(ROOT / '.chezmoiroot', self.source / '.chezmoiroot')
        shutil.copytree(ROOT / 'tests', self.source / 'tests', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(ROOT / 'home', self.source / 'home', symlinks=True)
        entries = list((self.source / 'home').rglob('*'))
        self.assertFalse(any(p.is_symlink() for p in entries))
        self.assertEqual(sum(p.is_file() for p in entries), len(FILES) + 1)
        self.chez('init')  # No repository argument: use only the local source.
        self.chez('apply', '--error-on-conflict')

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


class InstallTests(InstalledHome):
    def test_clean_install_and_guarded_update(self):
        self.assertEqual(set(json.loads(self.chez('dump', '--format=json'))), DIRS | FILES)
        self.assertFalse((self.home / 'tests').exists())
        self.chez('verify')
        for name in DIRS | FILES:
            mode = 0o700 if name in DIRS or name == '.local/bin/lead' else 0o600
            self.assertEqual(stat.S_IMODE((self.home / name).stat().st_mode), mode, name)

        personal = ['TODO.md', '.omp/agent/models.yml', '.omp/agent/sessions/local.jsonl']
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

        source = self.source / 'home/private_AGENTS.md'
        updated = role.read_text() + '\nUpdated role.\n'
        source.write_text(updated)
        self.chez('apply', '--error-on-conflict')
        self.assertEqual(role.read_text(), updated)
        role.write_text('Local edit.\n')
        source.write_text(updated + 'Another update.\n')
        self.chez('apply', '--error-on-conflict', expect=1)
        self.assertEqual(role.read_text(), 'Local edit.\n')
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
    models: [{id: offline, name: Offline}]
''')
        probe = self.tmp / 'startup.mjs'
        probe.write_text('''import {writeFileSync} from 'node:fs';
export default pi => pi.on('session_start', (_, ctx) => {
    const task = pi.getAllTools().find(tool => tool.name === 'task');
    writeFileSync(process.env.REPORT, JSON.stringify({
        cwd: ctx.cwd, prompt: ctx.getSystemPrompt(),
        workers: pi.getActiveTools().includes('task') && task.description,
    }));
});
''')
        project = self.home / 'Projects/sample'
        self.tool('git', 'init', '-q', '--template=', project)
        (project / 'AGENTS.md').write_text('Checkout-specific instructions.\n')
        for scope, cwd, default in [('home', self.home, 'opus'), ('project', project, 'slow'),
                                    ('lead', project, 'neon')]:
            with self.subTest(scope=scope):
                lead = scope == 'lead'
                overlay = ['--config', self.home / '.omp/lead.yml'] if lead else []
                config = json.loads(self.tool('omp', 'config', 'list', '--json', *overlay, cwd=cwd))
                roles = config['modelRoles']['value']
                self.assertIn(roles['default'], ('@' + default, roles[default]))
                self.assertEqual(config['task.isolation.enabled']['value'], lead)
                if lead:
                    self.assertFalse(config['task.isolation.apply']['value'])
                    overlay += ['--append-system-prompt', self.home / '.omp/lead.md']
                report = self.tmp / f'{scope}.json'
                # EOF on RPC stdin: inspect startup only, never submit a prompt.
                self.tool('omp', '--allow-home', '--cwd', cwd, '--mode', 'rpc', '--no-session',
                          '--no-ui', '--no-title', '--no-lsp', '--no-pty', '--offline', '--no-skills',
                          '--no-extensions', '-e', probe, '--model', 'fixture/offline', *overlay,
                          cwd=cwd, REPORT=str(report))
                data = json.loads(report.read_text())
                self.assertEqual(data['cwd'], str(cwd))
                prompt = '\n'.join(data['prompt'])
                for path, expected in [(self.home / 'AGENTS.md', cwd == self.home),
                                       (project / 'AGENTS.md', cwd == project),
                                       (self.home / '.omp/lead.md', lead), (agent / 'RULES.md', True)]:
                    self.assertEqual(path.read_text().strip() in prompt, expected, path.name)
                for name in WORKERS:
                    self.assertIn(f'`{name}`', data['workers'])
