import React from "react";
import {Actor, Bottle, INK, Notebook} from "./world";

export type Face = "neutral" | "smile" | "smug" | "suspicious" | "angry" | "shock" | "confused" | "tired";
export type Held = "bottle" | "cloth" | "cash" | "coffee" | "megaphone" | "notebook" | "pen";
type Point = [number, number];
type Palette={fur:string;light:string;mark:string;shirt:string;trim:string;legs:string;shoe:string};
const colors: Record<Actor,Palette> = {
  teo:{fur:"#d7995f",light:"#fae1a9",mark:"#a75954",shirt:"#4a9e92",trim:"#8ed1ac",legs:"#3a5868",shoe:"#eee3b5"},
  "ba-tu":{fur:"#ba8281",light:"#e8b39a",mark:"#745665",shirt:"#ae5e66",trim:"#f3a080",legs:"#705465",shoe:"#e4ad8e"},
  "anh-ba":{fur:"#ab794d",light:"#eab985",mark:"#704f59",shirt:"#576e90",trim:"#aec4be",legs:"#425574",shoe:"#e6c089"},
  "to-truong":{fur:"#888b8e",light:"#ddcfb1",mark:"#514e65",shirt:"#829763",trim:"#d6d495",legs:"#4f5a68",shoe:"#e0bf8c"},
};
const line={stroke:INK,strokeWidth:4,strokeLinejoin:"round" as const,strokeLinecap:"round" as const};
const tau=Math.PI*2;
const walkAction=new Set(["walk","arrive","run","exit","disperse","drag","gather"]);
export const mouthShapes: Record<string,string> = {
  A:"M-18 0Q0 5 18 0Q0 10-18 0Z", B:"M-19-1Q0-5 19-1Q1 9-19-1Z",
  C:"M-19-1Q-4-11 13-6Q25 2 13 12Q-8 14-19-1Z", D:"M-18-3Q0-12 17-3Q21 17 1 20Q-18 15-18-3Z",
  E:"M-12-2Q0-14 12-3Q18 9 6 18Q-9 20-15 6Z", F:"M-8 0Q0-8 9 0Q12 10 0 12Q-9 10-8 0Z",
  G:"M-16 0H16L10 8Q1 15-13 8Z", H:"M-20 0Q0-8 20 0Q14 13 0 14Q-16 12-20 0Z",
};

function WristObject({kind}:{kind:Held}) {
  switch(kind){
    case "bottle":return <g transform="translate(6 -25) scale(.61)"><Bottle/></g>;
    case "cash":return <g transform="translate(14 -5) rotate(-16)" {...line}><rect x="-22" y="-12" width="50" height="26" rx="3" fill="#849f7b"/><ellipse cx="2" cy="1" rx="10" ry="7" fill="#b8bf8a" strokeWidth="2"/><path d="M-17-6h10m23 13h6" stroke="#dde0a9" strokeWidth="2"/></g>;
    case "coffee":return <g transform="translate(2 -33)" {...line}><path d="M-14-10H16L11 30H-9Z" fill="#725359"/>
      <path d="M-16-9H18m-11-4v-14l11-6" stroke="#d9d6a5" strokeWidth="3"/>
      <path d="M-10 1l9-3 9 4m-15 9l6-2" stroke="#bfa68a" strokeWidth="4"/></g>;
    case "cloth":return <path d="M-18-17Q-8-24 9-17L24 5L13 19L-7 10L-25 13Z" fill="#c0d1a9" {...line}/>;
    case "megaphone":return <g transform="translate(25 -15) rotate(-15)" {...line}>
      <path d="M-19-9h20l31-14v48L1 13h-20Z" fill="#dbba82"/><ellipse cx="33" cy="1" rx="6" ry="24" fill="#9a655f"/>
      <path d="M-8 14l9 14h-9l-9-14" fill="#90685e"/></g>;
    case "notebook":return <g transform="translate(7 -12) rotate(-10)"><Notebook/></g>;
    case "pen":return <path d="M-4 12L19-26" stroke="#bd655d" strokeWidth="5" strokeLinecap="round"/>;
  }
}

function Leg({x,sway,bend,palette}:{x:number;sway:number;bend:number;palette:Palette}){
  return <g {...line}>
    <path d={`M${x} -71Q${x+sway*.37} ${-42-bend} ${x+sway} ${-13-bend}`}
      strokeWidth="24" stroke={INK} fill="none"/>
    <path d={`M${x} -71Q${x+sway*.37} ${-42-bend} ${x+sway} ${-13-bend}`}
      strokeWidth="16" stroke={palette.legs} fill="none"/>
    <path d={`M${x+sway-12} ${-11-bend}Q${x+sway+3} ${-22-bend} ${x+sway+21} ${-12-bend}l5 9q-20 9-41 1Z`} fill={palette.shoe}/>
  </g>;
}

function Sleeve({anchor,hand,palette,held}:{anchor:Point;hand:Point;palette:Palette;held?:Held}) {
  const elbow:Point=[(anchor[0]+hand[0])*.5+Math.sign(anchor[0])*18,(anchor[1]+hand[1])*.5+14];
  const path=`M${anchor.join(" ")}Q${elbow.join(" ")} ${hand.join(" ")}`;
  return <g {...line}>
    <path d={path} fill="none" strokeWidth="25"/>
    <path d={path} fill="none" stroke={palette.shirt} strokeWidth="17"/>
    <g transform={`translate(${hand.join(" ")})`}>
      <circle r="11" fill={palette.light} strokeWidth="3"/>
      {held&&<WristObject kind={held}/>}
      <path d="M-7 4q7 4 12-1" stroke={palette.mark} strokeWidth="2" fill="none"/>
    </g>
  </g>;
}

function FaceDrawing({id,palette,face,mouth,blink,gaze,headphones,cucumber}:{id:Actor;palette:Palette;face:Face;mouth:string;blink:boolean;gaze:number;headphones:boolean;cucumber:boolean}) {
  const cat=id==="teo", shop=id==="ba-tu", dog=id==="anh-ba";
  const pupils=face==="shock"?4.3:5.5;
  const lid=blink?1.4:face==="suspicious"?7:face==="tired"?6:face==="shock"?17:12.3;
  const brow=face==="angry"?[5,-4]:face==="shock"?[-6,-6]:face==="confused"?[-6,4]:[0,0];
  return <g {...line}>
    {cat?<><path d="M-56-22L-56-79Q-54-90-44-82L-6-54m24-1l33-29q9-8 11 4l2 59" fill={palette.fur}/>
      <path d="M-48-66l7 37 21-15m70-22l-7 37-20-16" fill="#e8aa85" strokeWidth="2"/></>:
      shop?<path d="M-49-40q-25-21-37 4q-6 12-3 39q4 27 22 15l16-35m97-25q25-21 37 4q8 13 4 45q-6 23-23 12L47-17" fill={palette.mark}/>:
      dog?<path d="M-47-42q-26-23-34 3q0 37 23 63L-47-13m87-27q29-20 35 8q-5 33-23 51L40-12" fill={palette.mark}/>:
      <><circle cx="-53" cy="-35" r="23" fill={palette.mark}/><circle cx="54" cy="-35" r="23" fill={palette.mark}/>
      <circle cx="-54" cy="-35" r="12" fill={palette.light} strokeWidth="2"/><circle cx="55" cy="-35" r="12" fill={palette.light} strokeWidth="2"/></>}
    <path d="M-63-18Q-65-62-18-65Q28-73 55-39Q73-19 69 14Q66 50 24 58H-22Q-66 51-69 16Q-70 4-63-18Z" fill={palette.fur}/>
    {cat&&<path d="M-35-56l10 21m22-30l4 26m21-22l-2 23M-64-8l17 4m97-4l18-4"
      stroke={palette.mark} strokeWidth="6" fill="none"/>}
    {id==="to-truong"&&<path d="M-54-34q12-19 41-27l4 50-19 25q-19-4-29-22Zm109 0Q42-55 13-61L9-11l19 25q20-4 30-24Z"
      fill={palette.mark} stroke="none"/>}
    <path d={shop?"M-47 15Q-48-1-29-8Q-14-16 0-5Q22-16 42-7Q56-1 53 22Q44 55 0 56Q-40 55-47 15Z":
      "M-41 20Q-43 2-23-6Q-11-11 0-3Q14-11 28-5Q51 4 44 26Q30 55-2 57Q-37 52-41 20Z"} fill={palette.light} strokeWidth="2.5"/>
    {[-24,24].map((x,i)=><g key={x}>
      <ellipse cx={x} cy="-15" rx={face==="shock"?15:12.8} ry={lid} fill={blink?palette.mark:"#f9eecf"} strokeWidth="2.7"/>
      {!blink&&<ellipse cx={x+gaze} cy={face==="tired"?"-13":"-14"} ry={Math.min(lid-1,pupils*1.45)} rx={pupils} fill={INK} stroke="none"/>}
      <path d={`M${x-12} ${-37+brow[0]+(face==="angry"&&i===1?10:0)}q12 -4 23 ${brow[1]+(face==="angry"&&i===0?12:-1)}`} fill="none" strokeWidth="4"/>
    </g>)}
    {shop&&<g stroke="#8b626e" fill="none" strokeWidth="2.5"><rect x="-40" y="-28" width="32" height="27" rx="9"/><rect x="8" y="-28" width="32" height="27" rx="9"/><path d="M-8-17h16"/></g>}
    <path d="M-10 5Q0 0 10 5Q7 15 0 15Q-8 13-10 5Z" fill={palette.mark} strokeWidth="2"/>
    {cat&&<path d="M-41 12l-21-3m21 11l-24 7m106-15l21-3m-21 11l24 7" opacity=".65" stroke={palette.mark} strokeWidth="2.5"/>}
    <g transform="translate(0 26)">
      {mouthShapes[mouth]?<>
        <path d={mouthShapes[mouth]} fill={mouth==="A"?"#604353":"#644350"} strokeWidth="2.6"/>
        {["D","E","H"].includes(mouth)&&<path d="M-9 9Q1 4 10 9Q8 13 0 13Q-7 13-9 9Z" fill="#e79983" stroke="none"/>}
      </>:face==="shock"?<ellipse cy="8" rx="9" ry="12" fill="#604353" strokeWidth="2.6"/>:
        <path d={face==="smile"?"M-19 0Q0 20 20-2":face==="smug"?"M-18 5Q3 15 19-2":face==="angry"||face==="confused"?"M-15 10Q3-4 16 7":"M-15 3Q0 6 16 2"} fill="none" strokeWidth="3"/>}
    </g>
    {cucumber&&[-25,24].map(x=><g key={x} transform={`translate(${x} -14) rotate(${x/3})`}>
      <ellipse rx="19" ry="17" fill="#6e9d76" strokeWidth="3"/><ellipse rx="13" ry="11" fill="#c9d69e" stroke="none"/>
      <path d="M-5-5l3 3m6-4L3-2m2 5l3 2m-11-1l-3 2" stroke="#89a67c" strokeWidth="2"/></g>)}
    {headphones&&<g><path d="M-65 5Q-83-64 0-75Q79-65 65 5" fill="none" strokeWidth="10"/>
      <path d="M-60-31Q-43-71 0-73Q41-70 58-33" fill="none" stroke="#9eb3a7" strokeWidth="4"/>
      <rect x="-78" y="-13" width="22" height="40" rx="9" fill="#66778c"/><rect x="56" y="-13" width="22" height="40" rx="9" fill="#66778c"/></g>}
  </g>;
}

export function Character({id,x,y,scale=1,frame,action,face,mouth,active,eye,held,heldSide=1,
  headphones=false,cucumber=false,depth=1,handTarget}:{id:Actor;x:number;y:number;scale?:number;frame:number;action:string;
  face:Face;mouth:string;active:boolean;eye:number;held?:Held;heldSide?:number;headphones?:boolean;cucumber?:boolean;
  depth?:number;handTarget?:Point}) {
  const p=colors[id], t=frame/24, moving=walkAction.has(action), resting=["relax","cucumber","bob","headphones","deadpan"].includes(action);
  const loop=Math.sin(t*tau*(action==="run"?2.4:1.46)+(id==="teo"?0:.43));
  const micro=Math.sin(t*3.5+(id==="ba-tu"?2.4:id==="anh-ba"?1.4:0));
  const lean=resting?-18:active&&(face==="angry")?5:action==="inspect"?-4:action==="wave"?-2:0;
  const sx=id==="anh-ba"?1.18:id==="ba-tu"?1.09:1;
  const natural=(side:number):Point=>[side*(moving?61+loop*side*11:59),-102+(moving?loop*side*21:micro*3)];
  let right=natural(1), left=natural(-1);
  if(active){right=[74+micro*12,-147-micro*17]; left=[-62,-111+micro*7];}
  const gesture:Record<string,Point>={
    wave:[75,-222+14*micro], order:[88,-151+micro*8], inspect:[105,-205], tap:[104,-201],
    offer:[94,-137], fridge:[98,-218], wipe:[-89,-164+micro*9], pay:[106,-150], deny:[-82,-166], rage:[92,-185+micro*6],
    slam:[90,-135+micro*8], "point-bike":[103,-148], "pull-bike":[-92,-117], coffee:[-59,-194+micro*6],
    announce:[45,-207], accuse:[103,-174], rules:[74,-211], speech:[83,-156], pen:[73,-183],
    dismiss:[86,-193+micro*13], "close-book":[49,-152], headphones:[59,-231], shrug:[85,-156],
    cucumber:[48,-210], "open-chair":[-56,-110], drag:[-89,-109], realize:[40,-190],
  };
  if(gesture[action])right=gesture[action];
  if(action==="shrug"||action==="rage")left=[-83,-151+(action==="rage"?-30:0)+micro*6];
  if(action==="inspect"||action==="tap")left=[79,-172-Math.max(0,micro)*22];
  if(heldSide<0&&held)left=gesture[action]??[-59,-143];
  if(handTarget){if(heldSide<0)left=handTarget;else right=handTarget;}
  const blink=((frame+(id==="teo"?39:id==="ba-tu"?17:id==="anh-ba"?73:8))%107)<4&&face!=="shock";
  const headBob=resting?Math.sin(t*tau*(action==="bob"?2:.75))*3:micro*(active?2.5:1.7);
  const step=moving?loop*24:0, lift=moving?Math.max(0,loop*9):0;
  return <g opacity={depth} transform={`translate(${x} ${y}) scale(${scale})`}>
    <ellipse cy="5" rx={resting?77:49} ry={resting?9:10} fill="#4a475b" opacity=".25"/>
    <g transform={`rotate(${lean} 0 -56) translate(0 ${moving?-Math.abs(loop*3):0})`}>
      {id==="teo"&&<path d={`M-31-83Q-78-60-90-87Q-96-112 ${-108+headBob*2} -114`} fill="none" stroke={INK} strokeWidth="17" strokeLinecap="round"/>}
      {id==="teo"&&<path d={`M-31-83Q-78-60-90-87Q-96-112 ${-108+headBob*2} -114`} fill="none" stroke={p.fur} strokeWidth="11" strokeLinecap="round"/>}
      <Leg x={-23} palette={p} sway={resting?42:step} bend={resting?24:lift}/>
      <Leg x={22} palette={p} sway={resting?64:-step} bend={resting?27:moving?Math.max(0,-loop*9):0}/>
      <g transform={`scale(${sx} 1)`}>
        <path d="M-46-159Q-27-182-4-179Q28-185 48-156L52-85Q15-65-44-81Z" fill={p.shirt} {...line}/>
        <path d="M-29-167L-4-145L23-167M-35-94Q3-82 37-95" fill="none" stroke={p.trim} strokeWidth="6" strokeLinecap="round"/>
        {id==="ba-tu"&&<path d="M-26-140H23l12 53Q7-73-37-85Z" fill="#e3a27d" {...line}/>}
        {id==="to-truong"&&<path d="M12-134h20v25H12z" fill="#dac897" stroke={INK} strokeWidth="2"/>}
        {id==="anh-ba"&&<path d="M-33-164L-19-139m48-24l-11 23" stroke={p.trim} strokeWidth="7" strokeLinecap="round"/>}
      </g>
      <Sleeve anchor={[-42,-149]} hand={left} palette={p} held={heldSide<0?held:undefined}/>
      <Sleeve anchor={[42,-149]} hand={right} palette={p} held={heldSide>=0?held:undefined}/>
      <g transform={`translate(${headBob*.68} ${-218+headBob}) rotate(${face==="confused"?-6:face==="smug"?3:0})`}>
        <FaceDrawing id={id} palette={p} face={face} mouth={mouth} blink={blink} gaze={eye} headphones={headphones} cucumber={cucumber}/>
      </g>
    </g>
  </g>;
}
