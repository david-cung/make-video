import "@fontsource/be-vietnam-pro/700.css";
import {Composition, registerRoot} from "remotion";
import {EpisodeScene} from "./scene";
import type {Scene} from "./scene";

const preview:Scene = {number:1,id:"preview",frames:120,set:"alley",light:"noon",cast:["teo","ba-tu"],
  shots:[{id:"preview",start:0,end:120,camera:"wide",action:"walk"}],lines:[]};

function Root(){
  return <Composition id="Episode001Scene" component={EpisodeScene} defaultProps={{scene:preview}}
    width={1280} height={720} fps={24} durationInFrames={120} calculateMetadata={({props})=>({durationInFrames:props.scene.frames})}/>;
}
registerRoot(Root);
