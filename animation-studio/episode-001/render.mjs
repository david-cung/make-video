import {existsSync, linkSync, mkdirSync, readFileSync, renameSync, rmSync} from "node:fs";
import {availableParallelism} from "node:os";
import {join, relative, resolve} from "node:path";
import {parseArgs} from "node:util";
import {bundle} from "@remotion/bundler";
import {openBrowser, renderMedia, renderStill, selectComposition} from "@remotion/renderer";
import {atomicWrite, capture, ffmpeg, hash, probe, readJson, root, writeJson} from "../../scripts/project.mjs";
import {duckingFilter, measureLoudness, normalizeAudio, renderAudioStem} from "../../scripts/documentary-audio.mjs";
import {compile, fps, height, output, width, work} from "./timeline.mjs";

const here = join(root,"animation-studio/episode-001");
const previews = join(output,"reports","previews");
const pictureCache = join(work,"picture");
const audioCache = join(work,"mix");
const escapedFile = path => `file '${path.replaceAll("'","'\\''")}'`;
const fileProgram = scenes => scenes.map(escapedFile).join("\n")+"\n";

function checkedVideo(path, frames, sound=false){
  const metadata=probe(path);
  const video=metadata.streams.find(s=>s.codec_type==="video");
  const audio=metadata.streams.find(s=>s.codec_type==="audio");
  const seconds=frames/fps;
  if(video?.codec_name!=="h264"||Number(video.nb_frames)!==frames||video.avg_frame_rate!==`${fps}/1`||
    video.width!==width||video.height!==height||Math.abs(Number(metadata.format.duration)-seconds)>1/fps||
    (sound&&(audio?.codec_name!=="aac"||Number(audio.sample_rate)!==48000||Math.abs(Number(audio.duration)-seconds)>1/fps)))
    throw new Error(`Encoded media does not match planned picture or mix: ${path}`);
  return {seconds,frames,width,height,fps,video:video.codec_name,...(sound?{audio:audio.codec_name,audioSampleRate:48000}:{})};
}

function renderSound(timeline,audio,suffix="") {
  const segments=audio.scenes.map(scene=>{
    const signature=hash(JSON.stringify(scene));
    const dir=join(audioCache,scene.id+"-"+signature);
    mkdirSync(dir,{recursive:true});
    const premix=join(dir,"premix.wav");
    if(existsSync(premix)&&Math.abs(Number(probe(premix).format.duration)-scene.duration)<.005)return premix;
    const frameWindows=scene.narration.map(({start,duration})=>({start,end:start+duration}));
    const stem = (name, entries, post="anull", outputFile=join(dir,name+".wav")) => renderAudioStem({
      entries:entries.map(entry=>({...entry,path:join(root,entry.path)})),duration:scene.duration,
      output:outputFile,graphPath:join(dir,name+".ffgraph"),post,
    });
    const sources = [
      stem("dialogue",scene.narration,scene.dialogueFilter),
      stem("music",scene.music,duckingFilter(frameWindows,{depthDb:scene.ducking.musicDb})),
      stem("effects",scene.effects,duckingFilter(frameWindows,{depthDb:scene.ducking.effectsDb})),
      stem("ambience",scene.ambience),
    ];
    const scratch=join(dir,`premix-${process.pid}.wav`);
    stem("premix",sources.map(path=>({path:relative(root,path),start:0,duration:scene.duration})), "anull",scratch);
    renameSync(scratch,premix);
    console.log(`[MIX] ${scene.id} ${scene.duration}s`);
    return premix;
  });
  const files=join(audioCache,`audio-concat${suffix}.txt`);
  const all=join(audioCache,`episode-premix${suffix}.wav`);
  atomicWrite(files, fileProgram(segments));
  capture(ffmpeg(),["-nostdin","-v","error","-y","-f","concat","-safe","0","-i",files,"-c:a","pcm_f32le",all],{timeout:300000});
  const path=join(audioCache,`episode-mix${suffix}.wav`);
  const loudness=normalizeAudio(all,path,timeline.durationSeconds,
    suffix==="-audio-v3"?{integrated:-16,peak:-1.8,range:9}:undefined);
  writeJson(join(audioCache,`loudness${suffix}.json`),{...loudness,audioPlanHash:hash(JSON.stringify(audio))});
  console.log(`[MIX] complete ${timeline.durationSeconds}s`);
  return path;
}

async function main(){
  const {values}=parseArgs({options:{
    preview:{type:"boolean"},audio:{type:"boolean"},scene:{type:"string"},concurrency:{type:"string"},
    revision:{type:"string"},"picture-range":{type:"string"},"voice-plan":{type:"string"},
  }});
  const range=values["picture-range"]?.match(/^(\d{1,2})-(\d{1,2})$/);
  if(values["picture-range"]&&!range)throw new Error("Use a scene range such as 9-13.");
  const subset=Boolean(values.scene||range);
  const repairs=values.revision?readJson(values.revision):undefined;
  if(repairs&&!Object.keys(repairs).length)throw new Error("Revision must name the affected scenes.");
  const edited=values["voice-plan"]&&resolve(values["voice-plan"]);
  if(edited&&repairs)throw new Error("Use the prepared audio edit or a storyboard revision.");
  const {timeline,audio}=edited?{
    timeline:readJson(join(edited,"animation-timeline.json")),
    audio:readJson(join(edited,"audio-cue-sheet.json")),
  }:compile({repairs});
  const changed=edited?Object.fromEntries(readJson(join(edited,"changes.json")).pictureScenes.map(scene=>[scene,true])):repairs;
  if(edited){
    const baseline=readJson(join(output,"v2-data","animation-timeline.json"));
    if(timeline.sourceSha256!==baseline.sourceSha256||timeline.durationInFrames!==baseline.durationInFrames||
       timeline.scenes.length!==baseline.scenes.length||audio.scenes.length!==timeline.scenes.length)
      throw new Error("Voice plan does not match the locked v2 episode.");
    for(const [index,scene] of timeline.scenes.entries()){
      const before=baseline.scenes[index];
      const different=JSON.stringify(scene)!==JSON.stringify(before);
      if(scene.id!==before.id||scene.frames!==before.frames||scene.startFrame!==before.startFrame||
         scene.id!==audio.scenes[index].id||different!==Object.hasOwn(changed,scene.id))
        throw new Error("Voice plan has a stale picture reuse entry for "+scene.id);
    }
  }
  const suffix=edited?"-audio-v3":repairs?"-v2":"";
  if(values.audio){renderSound(timeline,audio,suffix);return;}
  const concurrency=Number(values.concurrency??Math.min(8,availableParallelism()));
  if(!Number.isInteger(concurrency)||concurrency<1)throw new Error("Use positive integer concurrency.");
  const destination=join(output,"final",`episode-001${suffix}.mp4`);
  const baseReport=edited?"media-verification-v2.json":"media-verification.json";
  const original=changed&&!values.preview&&!subset ? readJson(join(output,"reports",baseReport)) : null;
  if(!values.preview&&!subset&&existsSync(destination))throw new Error("The original already exists at "+destination);
  mkdirSync(pictureCache,{recursive:true});
  mkdirSync(previews,{recursive:true});
  const browserOverride=process.env.REMOTION_BROWSER_EXECUTABLE??(process.platform==="darwin"?
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome":undefined);
  const serveUrl=await bundle({entryPoint:join(here,"index.tsx"),enableCaching:true,publicDir:join(root,"public")});
  const browser=await openBrowser("chrome",{...(browserOverride&&existsSync(browserOverride)?{browserExecutable:browserOverride}:{})});
  try {
    const sourceHash=hash(["index.tsx","scene.tsx","actors.tsx","world.tsx"].map(file=>readFileSync(join(here,file),"utf8")).join("\n"));
    const selected=timeline.scenes.filter(s=>
      (!values.scene||s.id===values.scene)&&(!range||s.number>=Number(range[1])&&s.number<=Number(range[2]))&&
      (!changed||!subset||Object.hasOwn(changed,s.id)));
    if(!selected.length)throw new Error("Unknown scene "+values.scene);
    const segments=[], reused=[];
    for(const scene of selected){
      if(original&&!Object.hasOwn(changed,scene.id)){
        const target=join(root,original.pictureCache[scene.number-1]);
        checkedVideo(target,scene.frames);
        console.log(`[PICTURE] reused original ${scene.id}`);
        segments.push(target);
        reused.push(scene.id);
        continue;
      }
      if(values.preview&&![1,3,6,9,10,12,14,17,18].includes(scene.number))continue;
      const signature=hash(JSON.stringify([sourceHash,scene,24,1280,720]));
      const target=join(pictureCache,scene.id+"-"+signature+".mp4");
      if(!values.preview&&existsSync(target)){
        checkedVideo(target,scene.frames);
        console.log(`[PICTURE] cached ${scene.id}`);
        segments.push(target);
        continue;
      }
      const options={serveUrl,inputProps:{scene},puppeteerInstance:browser};
      const composition=await selectComposition({...options,id:"Episode001Scene"});
      if(values.preview){
        for(const shot of scene.shots.slice(0,scene.number===1?4:scene.shots.length)){
          await renderStill({...options,composition,frame:Math.round((shot.start+shot.end-1)/2),imageFormat:"jpeg",
            jpegQuality:86,output:join(previews,shot.id+".jpg")});
        }
        console.log(`[PREVIEW] ${scene.id}`);
        continue;
      }
      const temporary=join(pictureCache,scene.id+`-${signature}.${process.pid}.mp4`);
      let logged=-1;
      try{
        await renderMedia({...options,composition,codec:"h264",muted:true,pixelFormat:"yuv420p",outputLocation:temporary,
          x264Preset:"ultrafast",crf:19,imageFormat:"jpeg",jpegQuality:88,concurrency,
          onProgress:({progress})=>{
            const step=Math.floor(progress*4);
            if(step!==logged){logged=step;console.log(`[PICTURE] ${scene.id} ${step*25}%`);}
          }});
        checkedVideo(temporary,scene.frames);
        renameSync(temporary,target);
        segments.push(target);
      }finally{rmSync(temporary,{force:true});}
    }
    if(values.preview||subset)return;
    const mix=join(audioCache,`episode-mix${suffix}.wav`);
    const mixRecord=join(audioCache,`loudness${suffix}.json`);
    if(!existsSync(mix)||!existsSync(mixRecord)||readJson(mixRecord).audioPlanHash!==hash(JSON.stringify(audio)))
      renderSound(timeline,audio,suffix);
    const concat=join(work,`picture-concat${suffix}.txt`);
    atomicWrite(concat,fileProgram(segments));
    const temporary=join(output,"final",`episode-001${suffix}.${process.pid}.partial.mp4`);
    try {
      capture(ffmpeg(),["-nostdin","-v","error","-y","-f","concat","-safe","0","-i",concat,"-i",mix,
        "-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart",temporary],
        {timeout:300000});
      const media=checkedVideo(temporary,timeline.durationInFrames,true);
      const loudness=measureLoudness(temporary);
      if(!Number.isFinite(Number(loudness.input_i))||Number(loudness.input_tp)>-.7)
        throw new Error("Encoded loudness or true peak failed.");
      linkSync(temporary,destination);
      if(edited)atomicWrite(join(output,"final",`episode-001${suffix}.srt`),
        readFileSync(join(edited,`episode-001${suffix}.srt`)));
      writeJson(join(output,"reports",`media-verification${suffix}.json`),{media,loudness,reused,
        pictureCache:segments.map(s=>relative(root,s)),
        voice:"VieNeu v3 Turbo local stock presets",lipSync:"Rhubarb 1.14 phonetic recognizer",
        spokenClips:timeline.scenes.flatMap(s=>s.lines).length});
      console.log(`[PASS] ${relative(root,destination)} | ${media.seconds}s | ${media.frames} frames | ${loudness.input_i} LUFS`);
    }finally{rmSync(temporary,{force:true});}
  }finally{await browser.close({silent:true});}
}

await main();
