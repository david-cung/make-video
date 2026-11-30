"""Verify the actual encoded picture, soundtrack, local English ASR and optional captions."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import wave

import numpy as np
from scipy.signal import butter, correlate, sosfilt

from common import FPS, OUT, ROOT, WORK, read_json, save_json

SAMPLE_BEATS=(0,4,13,31,42,57,85,86,93)


def run(*args):
    return subprocess.check_output(list(map(str,args)))


def check(condition,message):
    if not condition:
        raise ValueError(message)


def times(value):
    h,m,s,ms=map(int,re.split(r"[:,]",value))
    return 3600*h+60*m+s+ms/1000


def parse_srt(data):
    result=[]
    for block in data.strip().replace("\r","").split("\n\n"):
        i,span,*text=block.splitlines()
        a,b=span.split(" --> ",1)
        result.append((int(i),times(a),times(b)," ".join(text)))
    return result


def waveform(path,start=None,duration=None):
    params=[] if start is None else ["-ss",f"{start:.8f}"]
    tail=[] if duration is None else ["-t",f"{duration:.8f}"]
    raw=run("ffmpeg","-v","error",*params,"-i",path,*tail,"-map","0:a:0",
            "-ac","1","-ar","16000","-f","f32le","-")
    return np.frombuffer(raw,dtype="<f4").copy()


def sync(reference,actual):
    """Compare speech-band waveforms after removing most score and wind energy."""
    sample_rate=16000
    margin=sample_rate//10
    search_lead=sample_rate//4
    band=butter(3,(280,4000),btype="bandpass",fs=sample_rate,output="sos")
    a=sosfilt(band,reference)[margin:-margin]
    b=sosfilt(band,actual)
    n=len(a)
    spread=np.concatenate(([0.0],np.cumsum(b*b)))
    scores=correlate(b,a,mode="valid",method="fft")
    scores/=np.sqrt(np.maximum((spread[n:]-spread[:-n])*np.dot(a,a),1e-20))
    pos=int(np.argmax(scores))
    return round(1000*(pos-search_lead-margin)/sample_rate,3),round(float(scores[pos]),3)


def tokens(text):
    text=text.casefold().replace("’","'").replace("-"," ")
    return re.findall(r"[a-z]+(?:'[a-z]+)?|[0-9]+",text)


def edits(a,b):
    costs=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        candidates=[i]
        for j,y in enumerate(b,1):
            candidates.append(min(costs[j]+1,candidates[-1]+1,costs[j-1]+(x!=y)))
        costs=candidates
    return costs[-1]


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--asr",action="store_true")
    options=parser.parse_args()
    plan=read_json(OUT/"timeline.json")
    path=OUT/"last-light-relay.mp4"
    metadata=json.loads(run("ffprobe","-v","error","-show_streams","-show_chapters","-show_format","-of","json",path))
    video,audio,subs=(next(s for s in metadata["streams"] if s["codec_type"]==kind)
                      for kind in ("video","audio","subtitle"))
    check((video["codec_name"],video["width"],video["height"],video["r_frame_rate"],int(video["nb_frames"]))
          ==("h264",1280,720,"24/1",plan["frames"]),"Unexpected video format or frame count.")
    check((audio["codec_name"],audio["channels"],audio["sample_rate"],audio["tags"]["language"])
          ==("aac",2,"48000","eng"),"Unexpected English audio stream format.")
    check(subs["tags"]["language"]=="eng","Missing English subtitle stream.")
    for track in (video,audio):
        check(abs(float(track["duration"])-plan["seconds"])<.05,f"Track duration differs: {track['codec_type']}.")
    check(len(metadata["chapters"])==len(plan["chapters"]),"Chapter count differs.")
    for chapter,source in zip(metadata["chapters"],plan["chapters"]):
        check(chapter["tags"]["title"]==source["name"] and abs(float(chapter["start_time"])-source["frame"]/FPS)<.003,
              "Chapter description or start differs.")
    captions=(OUT/"last-light-relay.en.srt").read_text()
    cues=parse_srt(captions)
    exported=parse_srt(run("ffmpeg","-v","error","-i",path,"-map","0:s:0","-f","srt","-").decode())
    check(len(cues)==len(exported),"Embedded caption count differs.")
    end=0
    for original,embedded in zip(cues,exported):
        index,start,stop,text=original
        check(end<=start<stop<=plan["seconds"],f"Caption {index}: overlap or invalid range.")
        check(embedded[3]==text and abs(embedded[1]-start)<.005 and abs(embedded[2]-stop)<.005,
              f"Caption {index}: MP4 timing or text changed.")
        end=stop
    original_words=" ".join(" ".join(b["text"].split()) for b in plan["beats"])
    check(" ".join(c[3] for c in cues)==original_words,"Caption dialogue differs from script.")
    offset=0
    for beat in plan["beats"]:
        check(beat["start"]==offset,f"Missing video interval at {beat['id']}.")
        offset+=beat["frames"]
        with wave.open(str(ROOT/beat["path"]),"rb") as wav:
            check(wav.getnframes()<=beat["speechFrames"]*2000 and wav.getframerate()==48000,
                  f"Source WAV is too long or improperly sampled: {beat['id']}.")
    check(offset==plan["frames"],"Narration timeline did not cover the film.")
    recognizer=None
    if options.asr:
        import sherpa_onnx
        prefix=WORK.parent/"asr-model/sherpa-onnx-whisper-tiny.en/tiny.en-"
        recognizer=sherpa_onnx.OfflineRecognizer.from_whisper(
            str(prefix)+"encoder.int8.onnx",str(prefix)+"decoder.int8.onnx",str(prefix)+"tokens.txt",
            language="en",num_threads=2)
    comparisons=[]
    for i in SAMPLE_BEATS:
        beat=plan["beats"][i]
        on=(beat["start"]+beat["lead"])/FPS
        reference=waveform(ROOT/beat["path"])
        offset,confidence=sync(reference,waveform(path,max(0,on-.25),beat["speechSeconds"]+.50))
        check(abs(offset)<=45 and confidence>=.80,f"{beat['id']}: measured speech alignment {offset} ms / {confidence}.")
        comparison={"beat":beat["id"],"timelineSeconds":round(on,3),
                    "digitalAudioOffsetMilliseconds":offset,"speechBandCorrelation":confidence}
        if recognizer:
            stream=recognizer.create_stream()
            stream.accept_waveform(16000,waveform(path,on,beat["speechSeconds"]))
            recognizer.decode_stream(stream)
            transcript=stream.result.text.strip()
            word_error=edits(tokens(beat["text"]),tokens(transcript))/max(1,len(tokens(beat["text"])))
            check(word_error<=.36,f"{beat['id']}: low local speech recognition match ({word_error:.1%} WER).")
            comparison["englishAsrTranscript"]=transcript
            comparison["asrWordErrorRate"]=round(word_error,3)
        comparisons.append(comparison)
        print(beat["id"],"alignment",offset,"ms, speech-band correlation",confidence,flush=True)
    save_json(OUT/"verification.json",{
        "title":plan["title"],"file":path.name,"seconds":plan["seconds"],"frames":plan["frames"],
        "dimensions":[1280,720],"fps":FPS,"videoCodec":"H.264","audioCodec":"AAC",
        "subtitleLanguage":"English","captionCount":len(cues),"chapters":len(plan["chapters"]),
        "synthesizedNarrationTakes":len(plan["beats"]),"testedIntervals":comparisons,
        "pronunciationNote":"Automatic English transcription checks intelligibility at sampled points. Artistic delivery requires listening review.",
    })
    print("MP4, chapters, narration alignment and caption timings verified.",flush=True)


if __name__=="__main__":
    main()
