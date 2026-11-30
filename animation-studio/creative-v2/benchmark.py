"""Compare installed Vietnamese checkpoints and export a role-based audition."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "voice"))
from audio import ROOT, samples, wave_write, write_json
from evaluation import Evaluator
from providers import Request, VieNeuProvider

OUT = ROOT / "output/creative-v2"
RATE = 48000
CAST = {
    "teo": ("Adam", "Minh Triết", "Đức Trí"),
    "ba-tu": ("Mỹ Duyên", "Kim Thanh", "Thục Đoan"),
    "anh-ba": ("Đức Trí", "Thái Sơn", "Adam"),
    "to-truong": ("Thái Sơn", "Đức Trí", "Minh Triết"),
}
CASES = [
    ("natural", "Bà để chai lạnh giùm con nghen.", "Mỹ Duyên", .99),
    ("sarcasm", "Ờ, vậy là con mua luôn khúc hơi hả bà?", "Adam", 1.01),
    ("confusion", "Khoan, vậy tính một chai hay tính hai chai?", "Đức Trí", .97),
    ("surprise", "Ủa? Mới nãy còn có một chai mà!", "Adam", 1.05),
    ("anger", "Để cái chai xuống. Con bóp móp rồi đó!", "Mỹ Duyên", 1.12),
    ("frustration", "Cái cửa kẹt, anh kéo nãy giờ hổng ra.", "Đức Trí", 1.07),
    ("hesitation", "Con tính nói... à, thôi, để mai đi.", "Adam", .97),
    ("deadpan", "Cái nắp miễn phí. Cái chai thì mười ngàn.", "Mỹ Duyên", .94),
    ("fast", "Bưng cái thùng vô lẹ. Trời sắp mưa tới rồi!", "Đức Trí", 1.17),
    ("quiet-intent", "Nói nhỏ thôi, bà nghe hết đó.", "Adam", .91),
    ("new-conversation", "Nãy chú ghi mười ngàn. Sao giờ thành hai chục?", "Đức Trí", 1.01),
]
AUDITION = {
    "teo": ("Bà Tư, chai này hụt một ngụm nè.", "Thôi! Để nó hụt dùm con!"),
    "ba-tu": ("Chai nào cũng vậy con.", "Hai chục. Chai kia con biểu bà khui."),
    "anh-ba": ("Chú đứng đó. Để anh dắt xe ra cho.", "Ủa rồi cái thùng này của ai?"),
    "to-truong": ("Từng người nói. Chú ghi không kịp.", "Khoan... vậy nãy giờ mình ghi cho ai?"),
}


class LocalVoices:
    def __init__(self):
        self.models = {}

    def provider(self, mode, voice):
        from vieneu import Vieneu
        model = self.models.get(mode)
        if model is None:
            options = {"backend":"onnx","threads":3} if mode=="v3turbo" else {}
            model = self.models[mode] = Vieneu(mode=mode, **options)
        p = VieNeuProvider({"mode":mode,"voiceId":voice})
        p.engine = model
        return p


def overall(rows):
    return {"WER":sum(r["wordErrors"] for r in rows)/sum(r["referenceWords"] for r in rows),
            "CER":sum(r["charErrors"] for r in rows)/sum(r["referenceChars"] for r in rows),
            "seconds":sum(r["duration"] for r in rows),
            "flags":sum(bool(r["artifactFlags"]) for r in rows)}


def main():
    models, ev = LocalVoices(), Evaluator()
    groups, cast_scores, reel, cue_sheet = {}, [], [], []
    cursor = 0
    for mode in ("v3turbo", "v3nano"):
        rows = []
        anchors = {}
        for index,(case,text,voice,rate) in enumerate(CASES):
            p = models.provider(mode,voice)
            if voice not in anchors:
                anchor,_ = p.render(Request("Bữa nay trời mát, mình đứng đây nói chuyện một chút.",1,101))
                anchors[voice] = ev.feature(samples(anchor,16000))
            path,_ = p.render(Request(text,rate,7020+index,.8))
            result = ev.measure(path,text,"southern",anchors[voice])
            rows.append({"case":case,"voice":voice,"expected":text,"file":str(path.relative_to(ROOT)),**result})
        groups[mode] = {"rows":rows,"aggregate":overall(rows),"configuration":p.identity()}
        print("[COMPARE]",mode,groups[mode]["aggregate"],flush=True)
    for role, candidates in CAST.items():
        for index,voice in enumerate(candidates,1):
            p = models.provider("v3turbo",voice)
            rows = []
            cue_sheet.append({"role":role,"candidate":index,"voice":voice,"start":round(cursor/RATE,3)})
            for n,text in enumerate(AUDITION[role]):
                path,_ = p.render(Request(text,1.,19010+n*53,.74))
                x=samples(path,RATE)
                room=np.zeros(RATE//2,dtype=np.float32)
                reel.extend((x,room))
                cursor+=len(x)+len(room)
                rows.append({"text":text,**ev.measure(path,text,"southern")})
            gap=np.zeros(RATE,dtype=np.float32)
            reel.append(gap)
            cursor+=len(gap)
            cast_scores.append({"role":role,"candidate":index,"voice":voice,"rows":rows,"aggregate":overall(rows)})
        print("[CAST]",role,flush=True)
    wave_write(OUT/"voice-casting-reel.wav",np.concatenate(reel),RATE)
    write_json(OUT/"voice-benchmark.json",{"asr":ev.name,"tests":groups,"casting":cast_scores,
               "auditionIndex":cue_sheet,"humanListeningScores":None})
    print("[PASS] cast reel and objective metrics ready",flush=True)


if __name__=="__main__":
    main()
