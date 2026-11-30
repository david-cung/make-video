import React from "react";
import {AbsoluteFill, useCurrentFrame} from "remotion";
import type {Actor, Light, SetName} from "./world";
import {Bottle, Chair, INK, Notebook, Scooter, ShopCounter, World} from "./world";
import {Character} from "./actors";
import type {Face, Held} from "./actors";

type Shot={id:string;start:number;end:number;camera:string;action:string};
type Mouth={start:number;end:number;value:string};
type Line={actor:Actor;start:number;end:number;mouth:Mouth[]};
export type Scene={number:number;id:string;frames:number;variant?:string;set:SetName;light:Light;cast:Actor[];shots:Shot[];lines:Line[]};
type Slot={x:number;y:number;scale:number};
const bounding=(x:number,min=0,max=1)=>Math.max(min,Math.min(max,x));
const eased=(time:number,start:number,end:number)=>{
  const n=bounding((time-start)/(end-start));
  return n*n*(3-2*n);
};
const fixed=(x:number,y:number,scale=1):Slot=>({x,y,scale});

const shopEmotion: Record<number,[Face,Face]> = {
  1:["smile","smile"],2:["smug","smile"],3:["suspicious","shock"],4:["tired","angry"],
  5:["smug","tired"],6:["shock","angry"],
};
const streetEmotion: Record<number,[Face,Face]> = {
  7:["tired","neutral"],8:["angry","smug"],9:["smile","smug"],10:["smug","neutral"],
  11:["smug","angry"],12:["smile","angry"],
};
const meetingEmotion: Record<number,[Face,Face,Face,Face]> = {
  13:["smug","tired","neutral","neutral"],14:["smug","angry","angry","confused"],
  15:["smug","tired","suspicious","confused"],16:["smile","shock","shock","tired"],
  17:["smile","tired","angry","tired"],18:["smile","angry","angry","tired"],
};

function block(scene:Scene,t:number){
  const s=scene.number;
  if(s===1){
    const revised=scene.variant==="greeting";
    const arrival=eased(t,0,revised?7.66:14);
    const entering=revised?eased(t,18.45,22.5):0;
    return {
    teo:fixed(164+651*arrival+104*entering,635-19*arrival-49*entering,1.03-.16*entering),
    "ba-tu":fixed(997,550,.67),"anh-ba":fixed(900,635),"to-truong":fixed(900,635)};
  }
  if(scene.set==="shop"){
    const counter= scene.number===2 ? 156*eased(t,17.5,20)-54*eased(t,22,25):0;
    return {teo:fixed(433-(s===6?342*eased(t,15.8,18.8):0),652,1.05),
      "ba-tu":fixed(790+counter,578,1.1),"anh-ba":fixed(880,629),"to-truong":fixed(970,615)};
  }
  if(scene.set==="street"){
    const sit=s>=11 ? 1 : s===10 ? eased(t,12,15) : 0;
    const x=s===7?208+207*eased(t,0,7)+(t>15?97*Math.sin(Math.PI*eased(t,15,20)):0):
      s===9?444-191*eased(t,17,22):s===10?250+173*eased(t,0,9):434;
    const y=638-47*sit;
    return {teo:fixed(x,y,1.02), "ba-tu":fixed(250,620), "anh-ba":fixed(900-(s===11?41*Math.sin(Math.PI*eased(t,0,3)):0),625,1.09),
      "to-truong":fixed(930,630)};
  }
  const leaving=s===17?eased(t,16.8,24.9):0;
  if(s===18)return {teo:fixed(634,650,1.13),"ba-tu":fixed(285,569,.76),
    "anh-ba":fixed(958,566,.77),"to-truong":fixed(1070,549,.65)};
  return {teo:fixed(409+47*leaving,658,1.03),"ba-tu":fixed(222-247*leaving,614,.91),
    "anh-ba":fixed(681-44*leaving,634,1),"to-truong":fixed(994+289*leaving,617,.95)};
}

function faceFor(id:Actor, scene:Scene, action:string, active:boolean):Face{
  const n=scene.number;
  if(n<=6){
    const values=shopEmotion[n];
    if(n===3&&id==="ba-tu"&&action==="offer")return "smile";
    if(n===6&&id==="teo"&&action==="threat")return "smug";
    return values[id==="teo"?0:1];
  }
  if(n<=12){
    if(id==="anh-ba"&&action==="shock")return "shock";
    if(id==="teo"&&action==="realize")return "smug";
    return streetEmotion[n][id==="teo"?0:1];
  }
  const i=["teo","ba-tu","anh-ba","to-truong"].indexOf(id);
  if(n===15&&id==="to-truong"&&action==="nod")return "smile";
  if(action==="protest"&&(id==="ba-tu"||id==="anh-ba")&&active)return "angry";
  return meetingEmotion[n][i];
}

function visualAction(id:Actor, scene:Scene, shot:Shot, time:number, active:boolean){
  const n=scene.number, action=shot.action;
  if(n===1){
    if(scene.variant==="greeting"){
      if(id==="teo")return time<7.66||time>=18.45&&time<22.5?"walk":action==="greet"?"wave":"idle";
      return action==="smile"?"wave":"idle";
    }
    if(id==="teo"&&time<13.3)return "walk";
    return id==="teo"?"wave":"idle";
  }
  if(n<=6){
    if (id==="ba-tu" && (action==="fridge"||action==="wipe"||action==="offer"||action==="deny"||action==="slam"||action==="rage")) return action;
    if (id==="teo" && (action==="tap"||action==="inspect"||action==="cold"||action==="pay"||action==="run"||action==="order")) return action;
    return "idle";
  }
  if(n<=12){
    if(id==="teo"){
      if(scene.variant==="street-contact"&&(time<7||time>=15&&time<20)){
        return time>=17.65&&time<18.07?"inspect-gap":"walk";
      }
      if(n===10&&["sit","cucumber","relax"].includes(action))return action==="sit"?"relax":action;
      if(n>=11)return n===12?(time<5.2?"relax":action==="headphones"?"headphones":"bob"):"deadpan";
      return ["walk","exit","drag","open-chair","point-bike","realize","nod"].includes(action)?action:"idle";
    }
    return ["pull-bike","rage","coffee","smug","exasperated"].includes(action)?action:active?"accuse":"idle";
  }
  if(id==="to-truong"&&n===13&&time<10)return "announce";
  if (id==="to-truong" && ["dismiss","close-book","disperse"].includes(action))return action;
  if(n===17&&id==="ba-tu"&&time>17)return "disperse";
  if(n===18&&id==="teo")return "wave";
  if(n===17&&id==="teo"&&time>=12)return action==="pen"?"pen":"shrug";
  if(action==="argue"&&(id==="ba-tu"||id==="anh-ba"))return "accuse";
  return active&&["accuse","rules","speech","announce","protest"].includes(action)?action:"idle";
}

function objectFor(id:Actor, scene:Scene, action:string, t:number):Held|undefined{
  const n=scene.number;
  if(n===3&&((id==="ba-tu"&&t<5.9)||(id==="teo"&&t>=5.9)))return "bottle";
  if(n===4&&id==="ba-tu"&&t>=17)return "cloth";
  if(n===5&&id==="teo"&&t>=5.9&&t<13.7)return "cash";
  if((n===7||n===8||n===9)&&id==="anh-ba")return "coffee";
  if(n===13&&id==="to-truong")return "megaphone";
  if(n>=14&&n<=17&&id==="to-truong"&&t<(n===17?10:25))return "notebook";
  if(n===17&&id==="teo"&&t>11.9)return "pen";
  return undefined;
}

function fx(action:string, scene:Scene, slots:ReturnType<typeof block>,time:number){
  const move=(Math.sin(time*4)+1)*.5;
  if(scene.number===6&&(action==="slam"||action==="rage")){
    const {x,y}=slots["ba-tu"];
    return <g transform={`translate(${x} ${y-105})`}>
      <path d={`M-157-12Q-172-100-134-153Q-137-117-102-114Q-117-172-51-${205+move*19}Q-75-162-44-127Q-5-172 17-232Q28-165 67-138Q92-146 103-190Q140-174 141-118Q158-139 171-142Q201-62 163 3Z`} fill="#d97862"/>
      <path d="M-109-3Q-136-78-90-120Q-89-86-69-84Q-55-133-22-143Q-23-103 2-84Q24-117 32-164Q63-106 90-88Q106-107 124-114Q149-62 125-3Z" fill="#edb16f"/>
    </g>;
  }
  if(action==="realize"){
    const {x,y}=slots.teo;
    return <g opacity={.54+move*.41} transform={`translate(${x} ${y-244})`} fill="#f8dc88" stroke="#d78f65" strokeWidth="2">
      <path d="M-107-66l7 17 15 6-15 5-7 17-6-17-17-5 17-6ZM104-72l5 13 12 4-12 5-5 13-6-13-13-5 13-4Z"/>
    </g>;
  }
  if(scene.number===1&&time<11)return <g opacity=".32" fill="none" stroke="#fff3b6" strokeWidth="4" strokeLinecap="round">
    {[0,1,2].map(i=><path key={i} transform={`translate(${315+i*126} ${486+i*24+move*9})`} d="M0 18q23-22 51-6q19 13 43 0"/>)}
  </g>;
  return null;
}

function closeProp(camera:string, scene:Scene, slots:ReturnType<typeof block>) {
  switch(camera){
    case "fridge":return [1050,324,1.61];
    case "bottle":return scene.number===4?[715,461,2.04]:[slots.teo.x+55,slots.teo.y-235,2.08];
    case "cash":return [slots.teo.x+115,slots.teo.y-171,2.10];
    case "scooter":return [694,515,1.61];
    case "chair":return [438,484,1.65];
    case "notebook":return [slots["to-truong"].x+37,slots["to-truong"].y-156,1.87];
    default:return [640,360,1];
  }
}


function BottleInsert({time,tap}:{time:number;tap:boolean}){
  const hit=Math.max(Math.exp(-Math.pow((time-14.48)*13,2)),Math.exp(-Math.pow((time-15.12)*15,2)));
  return <g>
    <rect width="1280" height="720" fill="#efd298"/>
    <path d="M0 0H353L0 646ZM1280 0H1076L667 720h613Z" fill="#dbab81"/>
    <path d="M141 506q388-231 950-311M125 558q406-217 1011-327" fill="none" stroke="#f5e2a8" strokeWidth="8"/>
    <ellipse cx="645" cy="585" rx="190" ry="39" fill="#a97472" opacity=".26"/>
    <g transform={`translate(643 343) rotate(${2*Math.sin(time*4)+hit*8}) scale(3.75)`}><Bottle/></g>
    <path d="M461 270h69m-69-42h85m-67-2v42" fill="none" stroke="#806168" strokeWidth="5" strokeLinecap="round"/>
    <path d="M741 287q18 22 0 35q-16-10 0-35Zm-18 51q18 22 0 35q-16-10 0-35Z" fill="#d4eee0" opacity=".76"/>
    {tap&&<g transform={`translate(${-105+111*hit} 0)`} stroke={INK} strokeWidth="9" strokeLinejoin="round">
      <path d="M139 506q34-74 104-103l240-82q25-4 37 11t-18 33l-107 68q-30 83-109 107Z" fill="#d69860"/>
      <path d="M500 319l-38 13" stroke="#fae1a9" strokeWidth="8"/>
    </g>}
  </g>;
}

export function EpisodeScene({scene}:{scene:Scene}) {
  const frame=useCurrentFrame(), time=frame/24;
  const shot=scene.shots.find(s=>frame>=s.start&&frame<s.end)??scene.shots.at(-1)!;
  const slots=block(scene,time), n=scene.number, {action,camera}=shot;
  const speaking=scene.lines.filter(line=>frame>=line.start&&frame<line.end);
  const speaker=speaking[0]?.actor;
  const close = scene.cast.includes(camera as Actor), focus=slots[camera as Actor];
  const cam=close&&focus ? [focus.x,focus.y-focus.scale*205,1.76] : camera==="two" ? n===1&&scene.variant==="greeting"?[890,399,1.38]:[640,436,1.2] :
    camera==="group"?[617,438,1.13] : closeProp(camera,scene,slots);
  const zoom=cam[2]+(["realize","shock","stare"].includes(action)? .083*eased(frame,shot.start,shot.end):0);
  const cx=bounding(cam[0],640/zoom,1280-640/zoom), cy=bounding(cam[1],360/zoom,720-360/zoom);
  const fridge=n===2?eased(time,18.6,20.2):0;
  const chairX=n===10?255+191*eased(time,0,8.9):446;
  const chairOpen=n===10?eased(time,9.4,11.0):1;
  const ybook=slots["to-truong"].y-143;
  const actors=(cast:Actor[])=>cast.map(id=>{
    const voice=speaking.find(l=>l.actor===id);
    const mouth=voice?.mouth.find(c=>frame-voice.start>=c.start&&frame-voice.start<c.end)?.value??"X";
    const slot=slots[id];
    const gazeId=speaker&&speaker!==id?speaker:id==="teo"?(n<=6?"ba-tu":n<=12?"anh-ba":"to-truong"):"teo";
    let eye=5*Math.sign(slots[gazeId].x-slot.x);
    if(["inspect","tap"].includes(action)&&id==="teo")eye=6;
    const held=objectFor(id,scene,action,time);
    const charAction=visualAction(id,scene,shot,time,Boolean(voice));
    const contact = (x:number,y:number):[number,number]=>[(x-slot.x)/slot.scale,(y-slot.y)/slot.scale];
    let handTarget: [number,number] | undefined;
    let heldSide = 1;
    if(held==="cloth")handTarget=contact(708+14*Math.sin(time*9),446);
    if(held==="megaphone")handTarget=[43,-208];
    if(id==="ba-tu"&&action==="slam") {
      const impact=Math.exp(-Math.pow((time-.88)*10,2));
      handTarget=contact(887,405+66*impact);
    }
    if(id==="teo"&&scene.variant==="street-contact"&&time>=17.65&&time<18.07)handTarget=contact(551,550);
    if(id==="teo"&&n===10&&action==="drag")handTarget=contact(chairX-50,498);
    if(id==="teo"&&n===10&&action==="open-chair")handTarget=contact(chairX-58,462+29*(1-chairOpen));
    if(id==="anh-ba"&&action==="pull-bike") {
      heldSide=-1;
      handTarget=contact(762+Math.sin(time*16)*4,432);
    }
    return <Character key={id} id={id} {...slot} action={charAction} frame={frame}
      face={faceFor(id,scene,action,Boolean(voice))} mouth={mouth} active={Boolean(voice)} eye={eye} held={held}
      heldSide={heldSide} handTarget={handTarget}
      cucumber={id==="teo"&&n>=10&&n<=12&&(n>10||time>18)}
      headphones={id==="teo"&&n===12&&time>6}
      depth={n===18&&id!=="teo"?.77:1}/>;
  });
  return <AbsoluteFill style={{background:"#a5ccc3"}}>
    <svg width="100%" height="100%" viewBox="0 0 1280 720" xmlns="http://www.w3.org/2000/svg"
      style={{display:"block",fontFamily:"'Be Vietnam Pro', sans-serif"}}>
      <g transform={`translate(640 360) scale(${zoom}) translate(${-cx} ${-cy})`}>
        <World set={scene.set} light={scene.light} fridge={fridge}/>
        {scene.set==="street"&&<Scooter shiver={action==="pull-bike"?Math.sin(time*16)*4:0}/>}
        {n>=10&&n<=12&&<>
          <g transform={`translate(${chairX+130} 557)`} stroke={INK} strokeWidth="4" strokeLinejoin="round">
            <path d="M-37-16h70l-7 63m-49-63l-5 63" strokeWidth="7" fill="none"/>
            <path d="M-42-33h73l23 17h-96Z" fill="#a98876"/>
            <ellipse cx="5" cy="-28" rx="24" ry="7" fill="#b6ad82"/><path d="M-8-30h23" stroke="#7a9877" strokeWidth="6"/>
          </g>
          <Chair open={chairOpen} x={chairX}/>
        </>}
        {fx(action,scene,slots,time)}
        {scene.set==="shop"?<>
          {actors(scene.cast.filter(id=>id==="ba-tu"))}
          <ShopCounter/>
          {n===4&&time>=17&&<g transform="translate(711 452) scale(.67) rotate(-14)"><Bottle/></g>}
          {actors(scene.cast.filter(id=>id!=="ba-tu"))}
        </>:actors(scene.cast)}
        {n===17&&action==="close-book"&&time>=9.92&&<g transform={`translate(${slots["to-truong"].x+41} ${ybook}) rotate(17) scale(1 .28)`}><Notebook/></g>}
        {n===12&&time>6&&<g opacity=".82" transform={`translate(${slots.teo.x+88} ${slots.teo.y-240}) translate(0 ${-8*Math.sin(time*7)})`}
          fill="none" stroke="#f1d190" strokeWidth="4" strokeLinecap="round"><path d="M0-20q24 18 0 36m10-46q39 28 0 55"/></g>}
      </g>
      {camera==="bottle"&&n===3&&<BottleInsert time={time} tap={action==="tap"}/>}
      {n===18&&frame>scene.frames-31&&<rect width="1280" height="720" fill="#262b40" opacity={.85*eased(frame,scene.frames-31,scene.frames-1)}/>}
    </svg>
  </AbsoluteFill>;
}
