import React from "react";
import "@fontsource/be-vietnam-pro/700.css";
import {AbsoluteFill,Composition,registerRoot,useCurrentFrame} from "remotion";
import {Character} from "../episode-001/actors";
import {INK,ShopCounter,World} from "../episode-001/world";
import type {Actor} from "../episode-001/world";
import type {Face} from "../episode-001/actors";

type Cue={start:number;end:number;value:string};
type Clip={frames:number;mouth:Cue[]};
type Beat={id:string;actor?:Actor;text?:string;action:string;start:number;end:number;takesByVersion?:{baseline:Clip;directed:Clip}};
export type PilotPlan={title:string;frames:number;fps:number;beats:Beat[]};
type Props={plan:PilotPlan;version:"b"|"c"|"d"};
const clamp=(v:number)=>Math.max(0,Math.min(1,v));
const ease=(v:number)=>{const x=clamp(v);return x*x*(3-2*x);};
const outline={stroke:INK,strokeWidth:4,strokeLinecap:"round" as const,strokeLinejoin:"round" as const};
const bottlePath="M-11-35h22v19q14 8 14 24v46q0 9-10 10h-30q-10-1-10-10V8q0-16 14-24Z";

function Tea({id,x,y,angle=0,level,cap}:{id:string;x:number;y:number;angle?:number;level:number;cap:boolean}){
  return <g transform={`translate(${x} ${y}) rotate(${angle})`}>
    <defs><clipPath id={`liquid-${id}`}><path d={bottlePath}/></clipPath></defs>
    <path d={bottlePath} fill="#bed7a4" {...outline}/>
    <g clipPath={`url(#liquid-${id})`}>
      <rect x="-25" y={level} width="50" height={65-level} fill="#719f55"/>
      <path d={`M-24 ${level}h48`} stroke="#e7edb1" strokeWidth="2"/>
    </g>
    <path d={bottlePath} fill="none" {...outline}/>
    <rect x="-24" y="21" width="48" height="23" rx="5" fill="#ebd393" {...outline} strokeWidth="2"/>
    <path d="M-10 38Q-3 24 12 28Q9 37-10 38Z" fill="#60885c" strokeWidth="2" stroke={INK}/>
    {cap&&<rect x="-14" y="-45" width="28" height="14" rx="4" fill="#3b745f" {...outline} strokeWidth="3"/>}
  </g>;
}

function Pilot({plan,version}:Props){
  const frame=useCurrentFrame();
  const step=plan.beats.filter(beat=>beat.start<=frame).at(-1)??plan.beats[0];
  const starts=(id:string)=>plan.beats.find(b=>b.id===id)!.start;
  const elapsed=(id:string)=>Math.max(0,(frame-starts(id))/plan.fps);
  const before=(id:string)=>frame<starts(id);
  const cut=version==="d";
  const take=step.takesByVersion?.[version==="b"?"baseline":"directed"];
  const active=frame>=step.start&&frame<step.start+(take?.frames??0);
  const shape=active?take?.mouth.find(c=>frame-step.start>=c.start&&frame-step.start<c.end)?.value??"X":"X";
  const pour=elapsed("pour");
  const fill=ease((pour-1.41)/2.26);
  const lift=ease((pour-.82)/.55)*(1-ease((pour-3.62)/.45));
  const thirdTime=elapsed("again");
  const stopTime=elapsed("stop");
  const exit=elapsed("exit");
  const bring=ease((frame-starts("offer"))/(.58*plan.fps));
  const leave=ease(exit/2.6);
  const reach=ease(thirdTime/.65)*(1-ease(exit/.55));
  const carry=ease(exit/.35);
  const teoX=533+132*reach-205*leave, teoY=627+16*leave;
  const x1=(660-38*ease(stopTime/.5))*(1-carry)+(teoX+21)*carry;
  const y1=407*(1-carry)+(teoY-112)*carry;
  const x2=(770+80*(1-bring)-60*ease(stopTime/.5)-23*lift)*(1-carry)+(teoX+61)*carry;
  const y2=(406-113*lift)*(1-carry)+(teoY-107)*carry;
  const x3=824+50*(1-ease(thirdTime/.55)), y3=406;
  const faceTeo:Face=step.action==="double-take"||step.action==="stop"?"shock":
    step.action==="inspect"||step.action==="discount"?"suspicious":step.action==="nod"?"smug":step.action==="exit"?"tired":"neutral";
  const faceTu:Face=step.action==="again"||step.action==="third"||step.action==="stop"?"smug":step.action==="bill"?"neutral":"smile";
  const center=step.action==="pour"?[710,391,cut?1.98:1.27]:
    cut&&["inspect","point","second","bill","two","third","stop"].includes(step.action)?[692,409,1.51]:
    [654,405,1.13];
  const [cx,cy,z]=center;
  const hand=(x:number,y:number):[number,number]=>[(x-teoX)/1.03,(y-teoY)/1.03];
  const handTeo=step.action==="stop"?hand(x3-9,y3-38):step.action==="inspect"?hand(x1-30,y1+13):
                step.action==="exit"?hand(x1-4,y1+9):undefined;
  const handTu:[number,number]|undefined=step.action==="pour"?[x2-837,y2+13-583]:
    step.action==="third"?[x3-837,y3-37-583]:undefined;
  return <AbsoluteFill style={{background:"#eec995"}}>
    <svg width="100%" height="100%" viewBox="0 0 1280 720">
      <g transform={`translate(640 360) scale(${z}) translate(${-cx} ${-cy})`}>
        <World set="shop" light="noon" fridge={0}/>
        <Character id="ba-tu" x={837} y={583} frame={frame} mouth={step.actor==="ba-tu"?shape:"X"}
          active={active&&step.actor==="ba-tu"} action={step.action==="bill"?"idle":step.action==="two"?"point":"idle"}
          eye={-5} face={faceTu} handTarget={handTu} heldSide={handTu&&handTu[0]<0?-1:1}/>
        <ShopCounter/>
        {carry===0&&<><Tea id="a" x={x1} y={y1} level={9-42*fill} cap={before("pour")||pour<.14}/>
          {!before("offer")&&<Tea id="b" x={x2} y={y2} angle={-114*lift} level={9+21*fill} cap={before("pour")||pour<.82}/>}</>}
        {!before("again")&&<Tea id="c" x={x3} y={y3} level={9} cap/>}
        {pour>1.41&&pour<3.68&&<path d={`M${x2-45} ${y2+19}Q714 348 ${x1} ${y1-33}`} fill="none"
            stroke="#91b451" strokeWidth={6+Math.sin(frame*.6)} strokeLinecap="round"/>}
        <Character id="teo" x={teoX} y={teoY} scale={1.03} frame={frame} mouth={step.actor==="teo"?shape:"X"}
          active={active&&step.actor==="teo"} action={step.action==="exit"?"walk":step.action==="nod"?"realize":step.action}
          eye={step.action==="inspect"?5:4} face={faceTeo} handTarget={handTeo}/>
        {carry>0&&<><Tea id="carried-a" x={x1} y={y1} angle={-7*carry} level={9-42*fill} cap={false}/>
          <Tea id="carried-b" x={x2} y={y2} angle={8*carry} level={9+21*fill} cap={false}/></>}
        {exit>.5&&<path d="M712 468l53 4 11 10-57-2Z" fill="#8ba87d" {...outline}/>}
        {cut&&step.action==="double-take"&&active&&<path d="M480 354l-18-15m6 34l-21-4m153-22l15-21"
          fill="none" stroke="#c37960" strokeWidth="5" strokeLinecap="round"/>}
      </g>
    </svg>
  </AbsoluteFill>;
}
const fallback:PilotPlan={title:"Châm cho đầy",frames:48,fps:24,beats:[
  {id:"offer",action:"second",start:12,end:15},{id:"pour",action:"pour",start:16,end:24},
  {id:"again",action:"third",start:25,end:30},{id:"stop",action:"stop",start:31,end:39},{id:"exit",action:"exit",start:40,end:48}]};
registerRoot(()=> <Composition id="CreativePilot" component={Pilot} width={1280} height={720} fps={24}
  durationInFrames={48} defaultProps={{plan:fallback,version:"b" as const}}
  calculateMetadata={({props})=>({durationInFrames:props.plan.frames})}/>);
