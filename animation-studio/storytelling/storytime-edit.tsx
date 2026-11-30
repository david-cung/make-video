import React from 'react';
import {AbsoluteFill, Composition, OffthreadVideo, Sequence, interpolate, registerRoot, staticFile, useCurrentFrame} from 'remotion';

type Clip = {name: string; file: string; from: number; frames: number};
type Edit = {totalFrames: number; titleAt: number; title: string; clips: Clip[]};

const Storytime = ({clips, titleAt, title}: Edit) => {
  const frame = useCurrentFrame();
  const relative = frame - titleAt;
  const opacity = interpolate(relative, [0, 7, 44, 57], [0, 1, 1, 0], {
    extrapolateLeft: 'clamp', extrapolateRight: 'clamp',
  });
  return (
    <AbsoluteFill style={{backgroundColor: '#211d34'}}>
      {clips.map((clip) => (
        <Sequence key={clip.name} from={clip.from} durationInFrames={clip.frames} name={clip.name}>
          <OffthreadVideo src={staticFile(clip.file)} muted style={{width: '100%', height: '100%'}}/>
        </Sequence>
      ))}
      {relative >= 0 && relative < 57 && (
        <AbsoluteFill style={{opacity, justifyContent: 'flex-start', padding: '100px 110px',
          background: 'linear-gradient(125deg, rgba(31,29,44,.65), rgba(31,29,44,0) 72%)'}}>
          <div style={{fontFamily: 'monospace', fontSize: 24, fontWeight: 900,
            letterSpacing: '0.19em', color: '#f3c47c', marginBottom: 18}}>THE MARSH TRIAL · AN ORIGINAL STORY</div>
          <div style={{fontFamily: 'Arial Black, Helvetica, sans-serif', fontWeight: 900, maxWidth: 1200,
            fontSize: 92, lineHeight: .98, color: '#fff2d0', textShadow: '0 4px 13px #2d2632'}}>{title}</div>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};

const Root = () => (
  <Composition id="MarshTrial" component={Storytime}
    width={1920} height={1080} fps={24} durationInFrames={1}
    defaultProps={{totalFrames: 1, clips: [], titleAt: 0, title: ''} as Edit}
    calculateMetadata={({props}) => ({durationInFrames: props.totalFrames})}/>
);
registerRoot(Root);
