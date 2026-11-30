import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import re
from statistics import median, mean
import subprocess


def run(*args):
    return subprocess.check_output([str(arg) for arg in args])


def probe(file, *args):
    return json.loads(run('ffprobe', '-v', 'error', *args, '-of', 'json', file))


def packet_timing(file, kind, time_base):
    data = probe(file, '-select_streams', kind, '-show_packets', '-show_entries',
                 'packet=pts,duration')
    return sorted((int(packet['pts']) * time_base, int(packet['duration']) * time_base)
                  for packet in data['packets'])


def audio_hash(file):
    return run('ffmpeg', '-v', 'error', '-xerror', '-i', file, '-map', '0:a:0',
               '-c:a', 'copy', '-f', 'hash', '-hash', 'sha256', '-').decode().strip()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def check_stream_timing(source, candidate, selector, before, after):
    old_time_base = Fraction(before['time_base'])
    new_time_base = Fraction(after['time_base'])
    old_packets = packet_timing(source, selector, old_time_base)
    new_packets = packet_timing(candidate, selector, new_time_base)
    if old_packets != new_packets:
        for index, (old, new) in enumerate(zip(old_packets, new_packets)):
            if old != new:
                raise ValueError(f'{selector} packet {index} timing changed from {old} to {new}')
        raise ValueError(f'{selector} packet count changed from {len(old_packets)} to {len(new_packets)}')
    return len(old_packets)


def verify(source, candidate, stats, report):
    old_info = probe(source, '-show_format', '-show_streams')
    new_info = probe(candidate, '-show_format', '-show_streams')
    old_video, old_audio = old_info['streams']
    new_video, new_audio = new_info['streams']
    check(new_video['codec_name'] == 'h264' and new_video['pix_fmt'] == 'yuv420p',
          'Unexpected picture encoding.')
    for field in ('width', 'height', 'r_frame_rate', 'sample_aspect_ratio', 'color_space',
                  'color_range', 'nb_frames'):
        check(old_video[field] == new_video[field], f'Video {field} differs from source.')
    for field in ('codec_name', 'sample_rate', 'channels'):
        check(old_audio[field] == new_audio[field], f'Audio {field} differs from source.')

    count = check_stream_timing(source, candidate, 'v:0', old_video, new_video)
    audio_count = check_stream_timing(source, candidate, 'a:0', old_audio, new_audio)
    sha = audio_hash(candidate)
    check(sha == audio_hash(source), 'Audio payload changed.')
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(candidate),
                    '-map', '0:a:0', '-f', 'null', '-'], check=True)
    print(f'Exact timestamps for {count} frames and {audio_count} AAC packets.', flush=True)

    ssim_filter = ('[0:v]settb=AVTB,setpts=PTS-STARTPTS[old];'
                   '[1:v]settb=AVTB,setpts=PTS-STARTPTS[new];'
                   f'[old][new]ssim=stats_file={stats}:shortest=1')
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(source), '-i', str(candidate),
                    '-filter_complex', ssim_filter, '-an', '-f', 'null', '-'], check=True)
    rows = stats.read_text().splitlines()
    scores = [float(re.search(r'\bAll:([0-9.]+)', line).group(1)) for line in rows]
    check(len(scores) == count, f'SSIM compared {len(scores)} frames, expected {count}.')
    worst = min(range(count), key=scores.__getitem__)
    check(mean(scores) >= .98, 'Reconstruction differs visibly from the source across the full video.')
    with candidate.open('rb') as handle:
        file_sha = hashlib.file_digest(handle, 'sha256').hexdigest()
    data = {
        'title': 'Awkward Fan Encounters',
        'usage': 'User-authorized local demo, as confirmed in conversation.',
        'source': source.name,
        'method': 'Edge-adaptive xBR reconstruction of each source raster frame, then area-resampled to source dimensions. AAC packets copied.',
        'durationSeconds': float(new_info['format']['duration']),
        'width': new_video['width'],
        'height': new_video['height'],
        'frameRate': new_video['r_frame_rate'],
        'videoCodec': new_video['codec_name'],
        'frameCount': count,
        'frameTimestampsMatch': True,
        'audioCodec': new_audio['codec_name'],
        'aacPacketCount': audio_count,
        'audioTimestampsMatch': True,
        'aacPayloadHash': sha,
        'ssim': {'mean': round(mean(scores), 6), 'median': round(median(scores), 6),
                 'minimum': scores[worst], 'minimumAtSeconds': round(worst / float(Fraction(new_video['r_frame_rate'])), 3)},
        'renderSha256': file_sha,
        'decodedPictureAndAudio': True,
    }
    report.write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(data, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('stats', type=Path)
    parser.add_argument('report', type=Path)
    args = parser.parse_args()
    verify(args.source, args.candidate, args.stats, args.report)
