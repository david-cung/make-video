/** Run the isolated storytelling mode with the project's two local Python environments. */
import {spawnSync} from 'node:child_process';
import {existsSync} from 'node:fs';
import {resolve} from 'node:path';
import {parseArgs} from 'node:util';

const [stage, ...options] = process.argv.slice(2);
const folder = 'animation-studio/storytelling';
const runtime = process.env.STORYTELLING_PYTHON || '.cache/animation-vi/bin/python';
const voiceRuntime = process.env.STORYTELLING_VOICE_PYTHON || '.venv/bin/python';
const commands = {
  intake: [runtime, 'author.py', 'intake'],
  validate: [runtime, 'author.py', 'validate'],
  footage: [runtime, 'media.py'],
  narration: [voiceRuntime, 'narrate.py'],
  assets: [runtime, 'prepare.py', 'assets'],
  'import-layer': [runtime, 'matte.py'],
  mix: [runtime, 'prepare.py', 'mix'],
  benchmarks: [runtime, 'render.py', 'benchmarks'],
  review: [runtime, 'render.py', 'review'],
  final: [runtime, 'render.py', 'final'],
  verify: [runtime, 'verify.py'],
};

function command(step, args) {
  const [run, file, ...preset] = commands[step];
  const bin = run.includes('/') ? resolve(run) : run;
  if (run.includes('/') && !existsSync(bin)) throw new Error('Missing runtime at ' + bin);
  const env = step === 'narration' && process.env.STORYTELLING_VOICE_PYTHON
    ? {...process.env, HF_HOME: process.env.HF_HOME || resolve('.cache/huggingface-vieneu'), HF_HUB_OFFLINE: '1'}
    : process.env;
  const result = spawnSync(bin, [resolve(folder, file), ...preset, ...args], {stdio: 'inherit', env});
  if (result.error) throw result.error;
  return result.status ?? 1;
}

function prepare(args) {
  const {values} = parseArgs({args, options: {project: {type: 'string'}, output: {type: 'string'}}});
  const project = values.project || resolve(folder, 'pilot.json');
  const dest = values.output ? ['--output', values.output] : [];
  const plan = [
    ['validate', [project]],
    ['narration', ['--project', project, ...dest]],
    ['assets', dest],
    ['mix', dest],
    ['benchmarks', dest],
  ];
  for (const [step, params] of plan) {
    const status = command(step, params);
    if (status !== 0) return status;
  }
  return 0;
}

if (stage === 'prepare') {
  process.exitCode = prepare(options);
} else if (Object.hasOwn(commands, stage)) {
  process.exitCode = command(stage, options);
} else {
  console.log('Usage: npm run animated-storytelling -- <prepare|' + Object.keys(commands).join('|') + '> [arguments]');
  process.exitCode = stage ? 2 : 0;
}
