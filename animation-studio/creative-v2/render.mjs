import {existsSync, linkSync, mkdirSync, mkdtempSync, rmSync} from "node:fs";
import {join} from "node:path";
import {parseArgs} from "node:util";
import {bundle} from "@remotion/bundler";
import {openBrowser, renderMedia, renderStill, selectComposition} from "@remotion/renderer";
import {capture, ffmpeg, root, readJson, writeJson, atomicWrite, probe} from "../../scripts/project.mjs";
import {measureLoudness} from "../../scripts/documentary-audio.mjs";
import {out, work, reviewIdentity, hashFile} from "./mix.mjs";

const local=join(root,"animation-studio/creative-v2");
const quote=path=>`'${path.replaceAll("'","'\\''")}'`;

function inspect(path,plan){
  const metadata=probe(path);
  const video=metadata.streams.find(s=>s.codec_type==="video");
  const audio=metadata.streams.find(s=>s.codec_type==="audio");
  const seconds=plan.frames/plan.fps;
  if(video?.width!==1280||video.height!==720||Number(video.nb_frames)!==plan.frames||
    video.codec_name!=="h264"||audio?.codec_name!=="aac"||
    Math.abs(metadata.format.duration-seconds)>.05||Math.abs(audio.duration-seconds)>.05)
    throw new Error(`Wrong stream, frame count or duration for ${path}`);
  const loudness=measureLoudness(path);
  if(!Number.isFinite(Number(loudness.input_i))||Number(loudness.input_tp)>-.65)
    throw new Error(`Encoded mix violates target headroom: ${path}`);
  return {seconds,frames:plan.frames,lufs:Number(loudness.input_i),truePeak:Number(loudness.input_tp)};
}

async function stills(plan,options,composition,temp){
  const dir=join(work,"animatic");
  mkdirSync(dir,{recursive:true});
  const frames=[0,...new Set(plan.beats.map(beat=>beat.start))];
  const pour=plan.beats.find(beat=>beat.id==="pour");
  const exit=plan.beats.find(beat=>beat.id==="exit");
  frames.push(pour.start+Math.round(1.83*plan.fps),pour.end-2,exit.start+Math.round(1.3*plan.fps));
  frames.sort((a,b)=>a-b);
  const concat=[];
  for(const [index,frame] of frames.entries()){
    const path=join(dir,`shot-${index}.jpg`);
    await renderStill({...options,composition,frame,imageFormat:"jpeg",output:path});
    concat.push(`file ${quote(path)}`,`option framerate ${plan.fps}`,
                `duration ${((frames[index+1]??plan.frames)-frame)/plan.fps}`);
  }
  concat.push(`file ${quote(join(dir,`shot-${frames.length-1}.jpg`))}`,`option framerate ${plan.fps}`);
  const list=join(dir,"frames.ffconcat");
  atomicWrite(list,concat.join("\n")+"\n");
  capture(ffmpeg(),["-nostdin","-v","error","-y","-f","concat","-safe","0","-i",list,"-i",join(out,"radio-play.wav"),
    "-map","0:v:0","-map","1:a:0","-vf",`fps=${plan.fps}`,"-frames:v",String(plan.frames),"-c:v","libx264","-preset",
    "veryfast","-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-movflags","+faststart",temp]);
}

async function main(){
  const {values}=parseArgs({options:{animatic:{type:"boolean"},approved:{type:"string"},version:{type:"string"},"preview-name":{type:"string"}}});
  const plan=readJson(join(out,"pilot-plan.json"));
  const review=readJson(join(out,"review-bundle.json"));
  if(review.identity!==reviewIdentity()||plan.sourceHash!==hashFile(join(local,"story.json")))
    throw new Error("Regenerate the review audio after changing the script or takes.");
  if(!values.animatic&&values.approved!==review.identity)
    throw new Error("The final pilot requires approval of the current script and radio play. Preview with --animatic.");
  const previewName=values["preview-name"]??"animatic";
  if(!/^animatic(?:-[a-z0-9-]+)?$/.test(previewName))throw new Error("Use an animatic preview name.");
  const versions=values.animatic?["d"]:values.version?[values.version]:["b","c","d"];
  if(versions.some(v=>!["b","c","d"].includes(v)))throw new Error("Use version b, c, or d.");
  const manual=process.env.REMOTION_BROWSER_EXECUTABLE??
    (process.platform==="darwin"?"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome":undefined);
  const buildDir=mkdtempSync(join(work,"pilot-bundle-"));
  let browser;
  try {
    const serveUrl=await bundle({entryPoint:join(local,"pilot.tsx"),outDir:buildDir,enableCaching:true});
    browser=await openBrowser("chrome",manual&&existsSync(manual)?{browserExecutable:manual}:{});
    for(const version of versions){
      const name=values.animatic?previewName:`version-${version}`;
      const destination=join(out,name+".mp4");
      if(existsSync(destination)){
        inspect(destination,plan);
        if(readJson(join(out,name+"-verification.json")).reviewIdentity!==review.identity)
          throw new Error(`Existing ${name} belongs to an older review package.`);
        console.log("[CACHED]",name);
        continue;
      }
      const temporary=join(work,`${name}-${process.pid}.mp4`);
      const video=join(work,`${name}-picture-${process.pid}.mp4`);
      const options={serveUrl,inputProps:{plan,version},puppeteerInstance:browser};
      const composition=await selectComposition({...options,id:"CreativePilot"});
      try {
        if(values.animatic){
          await stills(plan,options,composition,temporary);
        }else{
          let previous=-1;
          await renderMedia({...options,composition,outputLocation:video,codec:"h264",muted:true,imageFormat:"jpeg",
            concurrency:6,x264Preset:"fast",crf:19,onProgress:({progress})=>{
              const n=Math.floor(progress*4);
              if(n!==previous){previous=n;console.log("[PICTURE]",name,n*25);}
            }});
          const stem=join(work,`mix-${version}`,"normalized-mix.wav");
          capture(ffmpeg(),["-nostdin","-v","error","-y","-i",video,"-i",stem,"-c:v","copy","-map","0:v:0",
            "-map","1:a:0","-c:a","aac","-b:a","192k","-movflags","+faststart",temporary],{timeout:180000});
        }
        const media=inspect(temporary,plan);
        linkSync(temporary,destination);
        writeJson(join(out,name+"-verification.json"),{...media,reviewIdentity:review.identity});
        console.log("[PASS]",destination,media);
      }finally{rmSync(temporary,{force:true});rmSync(video,{force:true});}
    }
  }finally{
    if(browser)await browser.close({silent:true});
    rmSync(buildDir,{recursive:true,force:true});
  }
}

await main();
