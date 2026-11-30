import {spawnSync} from 'node:child_process';
import {resolve} from 'node:path';

const [stage, ...options] = process.argv.slice(2);
const root = resolve('animation-studio/pokemon');
const runtime = process.env.STORYTELLING_PYTHON || '.cache/animation-vi/bin/python';
const voice = process.env.STORYTELLING_VOICE_PYTHON || '.venv/bin/python';
const python = stage === 'narration' ? voice : runtime;
const defaults = stage === 'narration'
  ? ['--project', resolve(root, 'pilot.json'), '--output', resolve('output/pokemon-studio')]
  : [stage];
const script = stage === 'narration' ? resolve(root,'../storytelling/narrate.py') : resolve(root,'studio.py');
const env = stage === 'narration'
  ? {...process.env, HF_HOME: process.env.HF_HOME || resolve('.cache/huggingface-vieneu'), HF_HUB_OFFLINE: '1'}
  : process.env;
const result = spawnSync(python, [script, ...defaults.filter(Boolean),...options], {stdio:'inherit',env});
if (result.error) throw result.error;
process.exitCode = result.status ?? 1;
