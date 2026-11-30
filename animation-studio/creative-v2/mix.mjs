import {join} from "node:path";
import {mkdirSync, readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {root, readJson, writeJson, atomicWrite, audioDuration} from "../../scripts/project.mjs";
import {buildDocumentaryMix, measureLoudness} from "../../scripts/documentary-audio.mjs";

export const out=join(root,"output/creative-v2"), work=join(root,".cache/creative-v2");
const art=join(root,"animation-studio/assets/audio");
export const hashFile=path=>createHash("sha256").update(readFileSync(path)).digest("hex");
const asset=(folder,name)=>join(folder,`${name}.wav`);
const align=(plan,id)=>plan.beats.find(beat=>beat.id===id).start/plan.fps;

function cue(path,start,duration,gainDb,options={}){
  return {path,start,duration:Math.min(duration,options.loop?duration:audioDuration(path)),gainDb,...options};
}

export function mix(plan,version){
  const duration=plan.frames/plan.fps;
  const directed=version!=="b", sound=version==="d";
  const field=directed?"directed":"baseline";
  const narration=plan.beats.filter(b=>b.text).map(beat=>{
    const take=beat.takesByVersion[field];
    const path=join(root,take.audio);
    if(hashFile(path)!==take.sha256)throw new Error(`Changed dialogue WAV for ${beat.id}`);
    return {path,start:beat.start/plan.fps,duration:take.seconds};
  });
  const pin=(key,delta,name,gain)=>{
    const start=Math.round((align(plan,key)+delta)*plan.fps)/plan.fps;
    return cue(asset(work,name),start,duration-start,gain);
  };
  const effects=sound?[
    pin("offer",.02,"counter",-12),pin("pour",.14,"seal",-11),pin("pour",.82,"seal",-15),
    pin("pour",1.41,"pour",-13),pin("pour",3.85,"counter",-12),
    pin("two",.23,"counter",-16),pin("again",.03,"seal",-22),
    pin("exit",.50,"paper",-15),pin("exit",1.09,"counter",-20),
  ]:[pin("offer",.02,"counter",-16),pin("pour",.18,"seal",-16),pin("pour",1.41,"pour",-17),
     pin("pour",3.85,"counter",-15),pin("exit",.50,"paper",-19)];
  const ambience=[cue(asset(art,"room"),0,duration,sound?-26:-29,{loop:true,fadeIn:.25,fadeOut:.33})];
  const musicPath=asset(art,"score-light");
  const pay=align(plan,"bill")-.34;
  const music=sound?[
    cue(musicPath,0,pay,-25,{loop:true,fadeIn:.30,fadeOut:.26}),
    cue(asset(art,"score-playful"),align(plan,"stop"),duration-align(plan,"stop"),-25,{loop:true,fadeIn:.20,fadeOut:.40})
  ]:[cue(musicPath,0,duration,-25,{loop:true,fadeIn:.2,fadeOut:.35})];
  const windows=narration.map(track=>({start:track.start,end:track.start+track.duration}));
  const dir=join(work,`mix-${version}`);
  mkdirSync(dir,{recursive:true});
  const built=buildDocumentaryMix({narration,music,effects,ambience,windows,duration,workDir:dir,effectsDuckDb:sound?-2:-4});
  writeJson(join(dir,"cues.json"),{narration,music,effects,ambience});
  return built;
}

export function reviewIdentity(){
  return createHash("sha256").update(["improved-script.md","radio-play.wav","pilot-plan.json"]
    .map(name=>hashFile(join(out,name))).join(" ")).digest("hex");
}

function main(){
  const plan=readJson(join(out,"pilot-plan.json"));
  for(const version of ["b","c","d"]){
    const built=mix(plan,version);
    if(version==="d"){
      atomicWrite(join(out,"radio-play.wav"),readFileSync(built.output));
      atomicWrite(join(out,"dialogue-only.wav"),readFileSync(built.stems.narration));
    }
    console.log("[MIX]",version,measureLoudness(built.output).input_i);
  }
  writeJson(join(out,"review-bundle.json"),{identity:reviewIdentity(),script:"improved-script.md",audio:"radio-play.wav",
                                            casting:"voice-casting-reel.wav",seconds:plan.frames/plan.fps});
}

if(process.argv[1]?.endsWith("/mix.mjs"))main();
