import React from "react";

export const INK = "#243344";
const line = {stroke: INK, strokeWidth: 4, strokeLinejoin: "round" as const, strokeLinecap: "round" as const};
export type Actor = "teo" | "ba-tu" | "anh-ba" | "to-truong";
export type SetName = "alley" | "shop" | "street" | "meeting";
export type Light = "noon" | "dusk" | "night";

const facades = [
  {x:-30, w:223, h:359, fill:"#dc966f", trim:"#8b555b"},
  {x:177, w:214, h:427, fill:"#f0c581", trim:"#95615b"},
  {x:385, w:180, h:344, fill:"#68a39a", trim:"#3e746d"},
  {x:704, w:149, h:325, fill:"#e59976", trim:"#975e5b"},
  {x:844, w:202, h:432, fill:"#81aca0", trim:"#416f71"},
  {x:1036, w:280, h:371, fill:"#ebba84", trim:"#986469"},
];
const windows = [
  [23,217],[114,218],[215,139],[308,139],[221,234],[309,234],[428,223],
  [751,251],[880,117],[967,118],[885,225],[969,226],[1084,179],[1184,179],
];

export function Sign({x, y, width, label}: {x:number;y:number;width:number;label:string}) {
  return <g transform={`translate(${x} ${y})`}>
    <rect width={width} height="46" rx="8" fill="#efc772" {...line}/>
    <path d={`M12 35 H${width-12}`} stroke="#b76d58" strokeWidth="2"/>
    <text x={width/2} y="24" textAnchor="middle" fill={INK} fontSize="16" fontWeight="800" letterSpacing="1">{label}</text>
  </g>;
}

function Plants({x,y,scale=1}:{x:number;y:number;scale?:number}) {
  return <g transform={`translate(${x} ${y}) scale(${scale})`} {...line}>
    <path fill="#68a77c" d="M-2 1Q-41-15-40-49Q-3-44 1-12Q3-62 28-72Q44-39 8-9Q51-37 58-14Q38 12 10 9Z"/>
    <path fill="#ab655d" d="M-20 3H25L19 40H-14Z"/>
    <path d="M-21 3H25" stroke="#d88d6e" strokeWidth="7"/>
  </g>;
}

function Street({light,set}:{light:Light;set:SetName}) {
  const dark=light==="night", evening=light!=="noon";
  return <>
    <rect width="1280" height="720" fill={dark?"#223754":evening?"#bb8293":"#a9dad3"}/>
    <circle cx={dark?1070:1130} cy="100" r={dark?37:49} fill={dark?"#e5dbb7":evening?"#fbb78c":"#fff3ae"}/>
    {dark ? <path d="M573 57h6m-3-3v6m170 22h7m-4-4v8m131-64h5m-3-3v6m-176 98h7" stroke="#d2d5bf" strokeWidth="2"/> :
      <path fill={evening?"#d799a4":"#deeede"} d="M0 139Q112 86 223 139Q280 111 332 138H0ZM816 76Q914 28 1024 78Z"/>}
    <path d="M548 410V238H597V318H613V174H675V291H690V213H728V442Z" fill={evening?"#836e8a":"#8db1a8"}/>
    <path d="M540 492V363H606V412H629V310H693V382H752V505Z" fill={evening?"#6d647f":"#7ca59d"}/>
    {facades.map(({x,w,h,fill,trim},i)=><g key={x}>
      <rect x={x} y={511-h} width={w} height={h} fill={fill} {...line}/>
      <rect x={x-5} y={511-h-8} width={w+10} height="17" rx="4" fill={trim} {...line}/>
      <path d={`M${x+5} ${489-h/2}h${w-10}M${x+8} 464h${w-16}`} stroke={trim} strokeWidth="3" opacity=".58"/>
      <rect x={x+17} y="358" width={i===1?85:62} height="153" rx="9" fill={trim} {...line}/>
      <path d={`M${x+26} 378h${i===1?66:44}m-27 11v78`} stroke="#f6d5a2" strokeWidth="3" opacity=".54"/>
    </g>)}
    {windows.map(([x,y],i)=><g key={x+":"+y}>
      <rect x={x} y={y} width="47" height="52" rx="5" fill={evening&&i%3!==0?"#f6bd74":"#395666"} {...line}/>
      <path d={`M${x+24} ${y+4}v44m-20-21h39`} stroke={evening?"#875d65":"#729e9d"} strokeWidth="3"/>
      <path d={`M${x-4} ${y+52}h55`} stroke="#edc68b" strokeWidth="6"/>
    </g>)}
    <path d="M0 55Q314 159 663 110Q923 80 1280 151M0 89Q346 193 675 147Q961 126 1280 184" stroke={INK} strokeWidth="2.7" fill="none" opacity=".62"/>
    <path d="M0 496L560 504L655 459L726 503L1280 496V720H0Z" fill={evening?"#777489":"#b8aaa0"}/>
    <path d="M0 516L561 517L649 478L739 520L1280 525" stroke={evening?"#aaa0a1":"#e7cbb4"} strokeWidth="14" fill="none"/>
    <path d="M0 540L555 536L650 492L742 539L1280 545M0 680Q525 625 1280 664" stroke={evening?"#5a566f":"#8b8789"} strokeWidth="3" fill="none"/>
    <path d="M676 526l-15 25m-21 31l-25 34m-29 43l-35 48" stroke={evening?"#c0a898":"#e1c0a0"} strokeWidth="7" strokeLinecap="round" opacity=".85"/>
    {set==="alley"&&<g>
      <path d="M828 352h272l-33 49H803Z" fill="#bc5c60" {...line}/>
      <path d="M863 353l-25 48m74-48l-25 48m74-48l-25 48m74-48l-25 48m74-48l-25 48" stroke="#f4d193" strokeWidth="23"/>
      <Sign x={845} y={304} width={235} label="TẠP HÓA BÀ TƯ"/>
    </g>}
    {set==="street"&&<g>
      <rect x="408" y="354" height="150" width="183" rx="8" fill="#466d70" {...line}/>
      <path d="M422 372h155m-151 20h150m-150 20h150m-150 20h150m-150 20h150m-150 20h150" stroke="#8db1a8" strokeWidth="4"/>
      <path d="M493 360v139" stroke={INK} strokeWidth="4"/>
      <rect x="479" y="333" width="44" height="27" rx="4" fill="#e7ca89" {...line}/>
      <text x="501" y="352" fill={INK} textAnchor="middle" fontWeight="800" fontSize="15">16</text>
    </g>}
    <Plants x={98} y={505} scale={1.23}/><Plants x={1133} y={518}/><Plants x={778} y={489} scale={.74}/>
    {evening&&<>
      <rect width="1280" height="720" fill={dark?"#272f58":"#743c66"} opacity={dark?.45:.21}/>
      <path d="M1050 503V220q0-22 24-22h20M220 502V245q0-24-23-24h-32" fill="none" stroke={INK} strokeWidth="9"/>
      <path d="M1082 195h29l10 14h-49ZM153 218h29l12 14h-51Z" fill="#f2cd82" {...line}/>
      <path d="M1081 210h32l83 293H997ZM151 234h33l91 268H67Z" fill="#ffce78" opacity={dark?.21:.13}/>
    </>}
  </>;
}

export function World({set,light,fridge}:{set:SetName;light:Light;fridge:number}) {
  if(set!=="shop")return <Street light={light} set={set}/>;
  return <>
    <rect width="1280" height="720" fill="#eec995"/>
    <path d="M0 452H1280V720H0Z" fill="#aa837f"/>
    <path d="M0 470H1280L1250 486H15Z" fill="#7d6673"/>
    <path d="M0 563H1280m-1280 105H1280M329 480L201 720m350-239l-45 239m250-239l52 239m153-239l163 239" stroke="#dbab91" strokeWidth="3" opacity=".46"/>
    <path d="M0 48H1280M0 175H1280M0 294H1280M0 412H1280" stroke="#cc9e82" strokeWidth="3" opacity=".55"/>
    <rect x="40" y="169" width="236" height="292" rx="7" fill="#78a69f" {...line}/>
    <path d="M45 432l222-247m-126 264l129-169" stroke="#c6ded0" strokeWidth="17" opacity=".48"/>
    <path d="M151 169v287m-111-146h236" stroke="#557477" strokeWidth="8"/>
    <path d="M59 458H262" stroke="#f1d4a2" strokeWidth="13"/>
    <Sign x={57} y={104} width={204} label="TẠP HÓA BÀ TƯ"/>
    <path d="M496 122H951V398H496Z" fill="#a87672" {...line}/>
    {[173,246,319,391].map((y,k)=><g key={y}>
      {[516,554,593,634,674,711,755,798,838,880,917].map((x,j)=><g key={x}>
        <rect x={x} y={y-33-(j%3)*5} width={j%2?23:18} height={33+(j%3)*5} rx="3" fill={["#eaba72","#e99471","#8fb6a2","#cee0b1","#c96868"][(j+k)%5]}/>
        <path d={`M${x+3} ${y-15}h${j%2?16:11}`} stroke="#fff1c8" strokeWidth="3" opacity=".79"/>
      </g>)}
      <rect x="486" y={y} width="470" height="12" rx="3" fill="#704f59" {...line}/>
    </g>)}
    <rect x="998" y="139" width="214" height="368" rx="19" fill="#619b91" {...line}/>
    <rect x="1014" y="161" width="179" height="301" rx="12" fill={fridge>.3?"#c2e2cb":"#408080"} {...line}/>
    {[226,300,374,449].map((y,k)=><g key={y}>
      {Array.from({length:6},(_,i)=><g key={i} transform={`translate(${1024+i*26} ${y-43})`}>
        <rect x="5" width="9" height="9" rx="2" fill="#d5ddaf"/>
        <rect y="7" width="19" height="34" rx="5" fill={["#a9bb66","#dc9f65","#e0bc70","#7db59c"][(i+k)%4]} stroke="#355f62" strokeWidth="2"/>
        <path d="M1 23h17" stroke="#f4e7b0" strokeWidth="6"/>
      </g>)}
      <path d={`M1019 ${y}h169`} stroke="#d9e0b3" strokeWidth="4" opacity=".7"/>
    </g>)}
    <g transform={`translate(1013 162) scale(${1-fridge*.7} 1)`}>
      <rect width="181" height="299" rx="10" fill="#8bd0c3" opacity=".16" {...line}/>
      <path d="M18 211L157 20m-105 221l115-147" stroke="#e9f5c8" opacity=".35" strokeWidth="9"/>
      <path d="M161 113v75" stroke="#c4dbbd" strokeWidth="7" strokeLinecap="round"/>
    </g>
    <Plants x={87} y={492} scale={.88}/>
  </>;
}

export function ShopCounter() {
  return <g {...line}>
    <path d="M669 487H1280V658H650Z" fill="#ac635c"/>
    <path d="M674 526H1278V641H670Z" fill="#cf846c"/>
    <path d="M704 538v90m126-90v90m126-90v90m126-90v90m126-90v90" stroke="#a25e61" strokeWidth="2.8"/>
    <path d="M643 471H1280V510H634Q619 505 632 485Z" fill="#e1a878"/>
    <path d="M643 480H1280" stroke="#f1c692"/>
    <path d="M1129 440h80l30 33h-128Z" fill="#656b75"/>
    <rect x="1146" y="445" width="53" height="12" rx="3" fill="#a8ba94"/>
  </g>;
}

export function Bottle({cap=true}:{cap?:boolean}) {
  return <g {...line}>
    <path d="M-11-35h22v19q14 8 14 24v46q0 9-10 10h-30q-10-1-10-10V8q0-16 14-24Z" fill="#b5cf9b"/>
    <path d="M-22 9h44v45q0 7-7 7h-30q-7 0-7-7Z" fill="#729c52" stroke="none"/>
    <path d="M-17 8h34" stroke="#f0e0a7" strokeWidth="2"/>
    <rect x="-24" y="21" width="48" height="23" rx="5" fill="#e9d791" strokeWidth="2"/>
    <path d="M-10 38Q-3 24 12 28Q9 37-10 38Z" fill="#60885c" strokeWidth="1.6"/>
    {cap&&<rect x="-14" y="-45" width="28" height="14" rx="4" fill="#3b745f" strokeWidth="3"/>}
    <path d="M-13-14v17m-1 44v5" stroke="#dce7ad" strokeWidth="3"/>
  </g>;
}

export function Scooter({shiver=0}:{shiver?:number}) {
  return <g transform={`translate(${692+shiver} 566)`} {...line}>
    <ellipse cy="39" rx="165" ry="18" fill="#5f6073" stroke="none" opacity=".27"/>
    <circle cx="-109" cy="16" r="37" fill="#353848"/><circle cx="-109" cy="16" r="21" fill="#a8b3a5"/>
    <circle cx="111" cy="16" r="37" fill="#353848"/><circle cx="111" cy="16" r="21" fill="#a8b3a5"/>
    <path fill="#bf6065" d="M-150-15Q-130-63-37-63L5-23H58L83-120h29l-10 94q42-6 49 27H84L53 12h-88L-68-7H-150Z"/>
    <path d="M84-116l-15-24h-44m72 13l15-28" fill="none" strokeWidth="6"/>
    <ellipse cx="116" cy="-157" rx="16" ry="7" fill="#b3cfca"/>
    <path d="M-110-65Q-78-74-17-62q13 5 12 15h-119q-6-7 14-18Z" fill="#34394b"/>
    <path d="M117-93l17 10-8 21-17-5" fill="#f9d894"/>
    <path d="M-134-25h17m24-17h33" stroke="#ed9982" strokeWidth="4"/>
  </g>;
}

export function Chair({open,x=446}:{open:number;x?:number}) {
  return <g {...line} transform={`translate(${x} 557)`}>
    <ellipse cy="52" rx="142" ry="14" fill="#5a586d" stroke="none" opacity=".29"/>
    <path d={`M-96 ${-27+42*(1-open)}L-11 50m-22-69l-53 68m117-62l69 63m-16-63l-52 63`} fill="none" stroke="#5e5667" strokeWidth="8"/>
    <path d={`M-126 ${-128+103*(1-open)}l82 ${98-71*(1-open)}h144l-18 24H-62Z`} fill="#be7566"/>
    <path d={`M-121 ${-121+98*(1-open)}l74 ${94-71*(1-open)}h142`} stroke="#eeac85" strokeWidth="4" fill="none"/>
  </g>;
}

export function Notebook() {
  return <g {...line}><path d="M-25-21h18l9 5 10-5h17v43H10L1 25l-10-3h-16Z" fill="#f3d6a2"/>
    <path d="M1-15v36M-18-9h11m-11 8h11m12-8h11M8 0h11" stroke="#a26a6a" strokeWidth="2"/></g>;
}
