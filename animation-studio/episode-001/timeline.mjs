import {createHash} from "node:crypto";
import {mkdirSync, readFileSync} from "node:fs";
import {join, relative} from "node:path";
import {audioDuration, readJson, root, writeJson, atomicWrite} from "../../scripts/project.mjs";
import {direction} from "./direction.mjs";

export const work = join(root, ".cache/episode-001");
export const episode = join(root, "episodes/episode-001");
export const output = join(root, "output/episode-001");
export const fps = 24;
export const width = 1280;
export const height = 720;
const f = seconds => Math.round(seconds * fps);
const audioKit = join(root, "animation-studio/assets/audio");
const originalFoley = name => join(work, "foley", name + ".wav");
const bundled = name => join(audioKit, name + ".wav");
const files = new Map();
function cue(file, start, scene, {gainDb=0, loop=false, fadeIn=0, fadeOut=0, lowpassHz}={}) {
  if(!files.has(file))files.set(file, audioDuration(file));
  const duration = Math.min(scene.seconds - start, loop ? Infinity : files.get(file));
  if(start<0 || duration<=0 || fadeIn+fadeOut>duration)throw new Error(`Invalid placement in ${scene.id}: ${file} @${start}`);
  return {path:relative(root,file), sceneId:scene.id, frame:scene.startFrame+f(start), start, duration, gainDb, loop,
    fadeIn, fadeOut, ...(lowpassHz?{lowpassHz}:{})};
}

function takeLine(raw,line,startFrame) {
  const wav = join(root, raw.audio);
  const fileHash = createHash("sha256").update(readFileSync(wav)).digest("hex");
  if (fileHash!==raw.sha256) throw new Error(`Audio was replaced for ${raw.id}`);
  const span = Math.ceil(raw.seconds * fps);
  const mouth = raw.mouth.map(item => ({value:item.value,start:Math.max(0,Math.min(span,f(item.start))),
    end:Math.max(0,Math.min(span,f(item.end)))})).filter(item=>item.end>item.start);
  if(!mouth.some(c=>c.value!=="X"))throw new Error(`The selected waveform has no usable mouth movements for ${raw.id}.`);
  return {id:raw.id, turn:line.id, actor:raw.actor, text:raw.text, audio:raw.audio, sha256:raw.sha256,
    start:startFrame, end:startFrame+span, duration:raw.seconds, mouth, preset:raw.voice, attempts:raw.takes,
    selection:"provisional-objective", objective:raw.objective};
}

function placeLines(source, guide, takes, frames) {
  const all=[], captions=[];
  let cursor=0;
  for(const [turnIndex, line] of source.dialogue.entries()){
    const turnStart=Math.max(cursor, f(guide.speech[turnIndex] ?? 1));
    cursor=turnStart;
    const parts=takes.filter(t=>t.turn===line.id);
    if(parts.length!==line.actors.length*line.phrases.length)throw new Error(`Incomplete recording of ${line.id}`);
    for(const [part, text] of line.phrases.entries()){
      const actors=parts.filter(t=>t.part===part);
      if(guide.phraseAt?.[`${turnIndex+1}:${part+1}`]!==undefined)cursor=Math.max(cursor,f(guide.phraseAt[`${turnIndex+1}:${part+1}`]));
      if(actors.some(actor=>actor.text!==text))throw new Error(`Recording is stale for ${line.id}`);
      const start=cursor, lines=actors.map((raw,i)=>takeLine(raw,line,start+i));
      all.push(...lines);
      cursor=Math.max(...lines.map(v=>v.end));
      captions.push({turn:line.id, text, start, end:cursor, actorNames:line.role});
      if(part<line.phrases.length-1) {
        const gap=source.number===1&&part===1 ? 1.6 : text.endsWith("?!") ? .23 : .17;
        cursor+=f(gap);
      }
    }
    cursor+=f(.34);
  }
  if(cursor>=frames)throw new Error(`Measured speech exceeds ${source.id}'s runtime by ${(cursor-frames)/fps}s.`);
  return {lines:all,captions};
}

function formatStamp(frame){
  const ms=Math.round(frame/fps*1000);
  return [Math.floor(ms/3600000),Math.floor(ms/60000)%60,Math.floor(ms/1000)%60].map(x=>String(x).padStart(2,"0")).join(":")+
    ","+String(ms%1000).padStart(3,"0");
}

export function compile({scriptOnly=false,repairs}={}) {
  const script=readJson(join(work,"script-plan.json"));
  const speech=scriptOnly?null:readJson(join(work,"speech.json"));
  if(speech&&speech.sourceSha256!==script.sha256)throw new Error("Script changed after speech was recorded.");
  if(script.scenes.length!==direction.length)throw new Error("Each source scene requires direction.");
  const metadata=repairs?join(output,"v2-data"):episode;
  if(repairs&&Object.keys(repairs).some(id=>!script.scenes.some(s=>s.id===id)))throw new Error("Unknown repaired scene ID.");
  const guides=direction.map((guide,i)=>({...guide,...repairs?.[script.scenes[i].id]}));
  const scenes=script.scenes.map((source,i)=>{
    const guide=guides[i], seconds=source.end-source.start, frames=f(seconds), startFrame=f(source.start);
    const shots=guide.shots.map(([at,camera,action],j)=>({id:`${source.id}-shot-${j+1}`,camera,action,start:f(at),
      end:j+1<guide.shots.length?f(guide.shots[j+1][0]):frames}));
    if(shots[0].start!==0||shots.some(shot=>shot.start>=shot.end))throw new Error(`Bad shot boundaries in ${source.id}`);
    const measured=speech?placeLines(source,guide,speech.lines.filter(line=>line.scene===source.id),frames):{lines:[],captions:[]};
    return {id:source.id,number:source.number,title:source.title,startFrame,frames,seconds,
      set:guide.set,light:guide.light,cast:guide.cast,shots,...measured,...(guide.variant?{variant:guide.variant}:{})};
  });
  const info={episode:script.id, title:script.title, source:"script.md", sourceSha256:script.sha256,
    fps,width,height,durationInFrames:f(script.durationSeconds),durationSeconds:script.durationSeconds};
  const storyboard={...info,language:script.language,cast:script.cast,scenes:script.scenes.map((s,i)=>({
    ...s, set:scenes[i].set,light:scenes[i].light,cast:scenes[i].cast,shots:scenes[i].shots.map(shot=>shot.id)}))};
  writeJson(join(metadata,"storyboard.json"),storyboard);
  writeJson(join(metadata,"shot-list.json"),{...info,frameUnits:"scene-relative",scenes:scenes.map(s=>(
    {id:s.id,startFrame:s.startFrame,frames:s.frames,shots:s.shots}))});
  if(scriptOnly)return {info,scenes};
  const audioScenes=scenes.map((scene,i)=>{
    const guide=guides[i];
    const narration=scene.lines.map(line=>cue(join(root,line.audio),line.start/fps,scene,
      {gainDb:scene.lines.some(other=>line.id!==other.id&&line.turn===other.turn&&Math.abs(line.start-other.start)<=1)?-4:0}));
    const ambience=cue(originalFoley(scene.light==="noon"?scene.set==="shop"?"shop":"noon":"night"),0,scene,
      {gainDb:-12,loop:true,fadeIn:.22,fadeOut:.28});
    const music=guide.music==="headphones"?[
      cue(originalFoley("headphones"),6.08,scene,{gainDb:-12,loop:true,fadeIn:.2,fadeOut:.45,lowpassHz:1800})]:
      [cue(bundled("score-"+(guide.music==="outro"?"playful":guide.music)),0,scene,
        {gainDb:guide.music==="outro"?-13:-19,loop:true,fadeIn:.48,fadeOut:.75})];
    const effects=guide.effects.map(([at,name,dB])=>cue(["door","cloth","sip"].includes(name)?bundled(name):originalFoley(name),
      f(at)/fps,scene,{gainDb:dB}));
    return {id:scene.id,duration:scene.seconds,narration,ambience:[ambience],music,effects,
      sourceDirection:script.scenes[i].scriptSfx,ducking:{musicDb:-9,effectsDb:-4}};
  });
  writeJson(join(metadata,"dialogue-timeline.json"),{...info,asr:speech.asr,targets:"original source dialogue; speech selection provisional",
    scenes:scenes.map((s,i)=>({id:s.id,startFrame:s.startFrame,turns:script.scenes[i].dialogue,lines:s.lines,captions:s.captions}))});
  const timeline={...info,scenes};
  const audio={...info,scenes:audioScenes};
  writeJson(join(metadata,"animation-timeline.json"),timeline);
  writeJson(join(metadata,"audio-cue-sheet.json"),audio);
  mkdirSync(join(output,"final"),{recursive:true});
  const captions=scenes.flatMap(s=>s.captions.map(c=>({...c,start:c.start+s.startFrame,end:c.end+s.startFrame})));
  atomicWrite(join(output,"final",`episode-001${repairs?"-v2":""}.srt`),captions.map((c,i)=>
    `${i+1}\n${formatStamp(c.start)} --> ${formatStamp(c.end)}\n${c.text}\n`).join("\n"));
  return {timeline,audio};
}

if(process.argv[1]?.endsWith("/timeline.mjs")) {
  compile({scriptOnly:process.argv.includes("--script-only")});
  console.log("[TIMELINE] structured production data saved");
}
