"""Render an English preview or the full film from the frame-locked production plan."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path
import argparse
import json
import subprocess
import wave

from common import FPS, HEIGHT, HERE, OUT, ROOT, WIDTH, WORK, read_json
from picture import Shot

PREVIEW_BEATS=[(0,12),(4,23),(13,120),(14,145),(42,112),(86,204),(92,103),(93,182)]


def ffmpeg(*arguments,**kwargs):
    return subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-y",*map(str,arguments)],
                          check=True,**kwargs)


def check_video(path, expected_frames):
    raw=subprocess.check_output([
        "ffprobe","-v","error","-select_streams","v:0","-show_entries",
        "stream=width,height,r_frame_rate,nb_frames","-of","json",str(path)])
    stream=json.loads(raw)["streams"][0]
    actual=(stream["width"],stream["height"],stream["r_frame_rate"],int(stream.get("nb_frames","0")))
    if actual!=(WIDTH,HEIGHT,f"{FPS}/1",expected_frames):
        raise ValueError(f"{path}: {actual} != {(WIDTH,HEIGHT,FPS,expected_frames)}")


def render_clip(arguments):
    index,total,beat,simulation,folder,key,offset,length=arguments
    target=folder/f"{beat['id']}-{key[:16]}.mp4"
    if target.is_file():
        check_video(target,length)
        return index,target,length
    temporary=target.with_suffix(".partial.mp4")
    shot=Shot(beat,simulation,index,total)
    command=["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-y",
             "-f","rawvideo","-pix_fmt","rgb24","-s",f"{WIDTH}x{HEIGHT}","-r",str(FPS//2),"-i","-",
             "-an","-filter_threads","1","-vf",f"fps={FPS},format=yuv420p",
             "-frames:v",str(length),"-c:v","libx264","-threads","2","-preset","veryfast","-crf","18",
             "-bf","0","-g","48","-video_track_timescale",str(FPS*1000),str(temporary)]
    with subprocess.Popen(command,stdin=subprocess.PIPE) as proc:
        try:
            for frame in range(0,length,2):
                proc.stdin.write(shot.image(offset+frame).tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError(f"FFmpeg failed to encode {beat['id']}.")
        except BaseException:
            proc.kill()
            raise
    check_video(temporary,length)
    temporary.replace(target)
    return index,target,length


def concat(clips,concat_file):
    entries=["ffconcat version 1.0"]
    for _,clip,length in clips:
        # All file names are generated from fixed beat IDs and hex digests.
        entries.extend((f"file '{clip.name}'",f"duration {length/FPS:.10f}"))
    concat_file.write_text("\n".join(entries)+"\n",encoding="utf-8")


def preview_voice(plan,slices,target):
    target.parent.mkdir(parents=True,exist_ok=True)
    with wave.open(str(target),"wb") as mixed:
        mixed.setparams((1,2,48000,0,"NONE","not compressed"))
        for i,offset,length in slices:
            beat=plan["beats"][i]
            gap=beat["lead"]-offset
            with wave.open(str(ROOT/beat["path"]),"rb") as source:
                source.setpos(min(source.getnframes(),max(0,-gap)*2000))
                lead=max(0,gap)*2000
                out=bytearray(lead*2)
                out.extend(source.readframes(max(0,length*2000-lead)))
                out.extend(bytes(length*4000-len(out)))
            mixed.writeframesraw(out)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--mux-only",action="store_true")
    opts=parser.parse_args()
    plan=read_json(OUT/"timeline.json")
    parts=plan["beats"]
    folder=WORK/("preview" if opts.preview else "picture")
    folder.mkdir(parents=True,exist_ok=True)
    slices=[]
    for i,offset in PREVIEW_BEATS if opts.preview else [(i,0) for i in range(len(parts))]:
        n=parts[i]["frames"]-offset
        slices.append((i,offset,min(n,68) if opts.preview else n))
    art_digest=sha256(b"\n".join((HERE/n).read_bytes() for n in ("art.py","picture.py","render.py"))).digest()
    tasks=[]
    for i,offset,count in slices:
        beat=parts[i]
        key=sha256(art_digest+json.dumps([beat,plan["simulation"],offset,count],sort_keys=True).encode()).hexdigest()
        tasks.append((i,len(parts),beat,plan["simulation"],folder,key,offset,count))
    clips=[]
    if opts.mux_only:
        for i,_,beat,_,_,key,_,count in tasks:
            path=folder/f"{beat['id']}-{key[:16]}.mp4"
            check_video(path,count)
            clips.append((i,path,count))
    else:
        with ProcessPoolExecutor(max_workers=opts.workers) as pool:
            queued=[pool.submit(render_clip,task) for task in tasks]
            for task in as_completed(queued):
                result=task.result()
                clips.append(result)
                print(f"[PICTURE] {len(clips):02}/{len(tasks):02}  beat {result[0]+1:02}  {result[2]} frames",flush=True)
    clips.sort()
    list_path=folder/"concatenate.ffconcat"
    concat(clips,list_path)
    frames=sum(clip[2] for clip in clips)
    source=["-f","concat","-safe","0","-i",list_path]
    if opts.preview:
        target=WORK/"preview.mp4"
        voice=WORK/"preview-voice.wav"
        preview_voice(plan,slices,voice)
        ffmpeg(*source,"-i",voice,"-map","0:v","-map","1:a","-c:v","copy","-c:a","aac","-b:a","160k",
               "-movflags","+faststart",target)
    else:
        target=OUT/"last-light-relay.mp4"
        audio=WORK/"mix.m4a"
        if not audio.exists():
            print("[PICTURE] The picture is ready. Run sound.py, then run render.py --mux-only.",flush=True)
            return
        audio_seconds=float(subprocess.check_output([
            "ffprobe","-v","error","-show_entries","format=duration",
            "-of","default=nw=1:nk=1",str(audio)]).strip())
        if abs(audio_seconds-frames/FPS)>.07:
            raise ValueError(f"Mix duration {audio_seconds:.3f} does not match picture.")
        subtitles=OUT/"last-light-relay.en.srt"
        meta=WORK/"chapters.ffmetadata"
        with meta.open("w",encoding="utf-8") as stream:
            stream.write(";FFMETADATA1\ntitle=The Last Light Relay\n")
            for j,chapter in enumerate(plan["chapters"]):
                end=plan["chapters"][j+1]["frame"] if j+1<len(plan["chapters"]) else frames
                stream.write(f"[CHAPTER]\nTIMEBASE=1/{FPS}\nSTART={chapter['frame']}\nEND={end}\ntitle={chapter['name']}\n")
        temporary=target.with_suffix(".partial.mp4")
        ffmpeg(*source,"-i",audio,"-i",subtitles,"-f","ffmetadata","-i",meta,
               "-map","0:v:0","-map","1:a:0","-map","2:s:0","-map_chapters","3","-map_metadata","3",
               "-metadata:s:a:0","language=eng","-metadata:s:s:0","language=eng","-disposition:s:0","0",
               "-c:v","copy","-c:a","copy","-c:s","mov_text","-movflags","+faststart",temporary)
        check_video(temporary,frames)
        temporary.replace(target)
    check_video(target,frames)
    print(f"[DONE] {target}  ({frames} frames / {frames/FPS:.3f}s)",flush=True)


if __name__=="__main__":
    main()
