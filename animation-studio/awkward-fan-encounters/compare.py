from argparse import ArgumentParser
from io import BytesIO
from pathlib import Path
import subprocess
from PIL import Image, ImageDraw

p = ArgumentParser()
p.add_argument('source')
p.add_argument('candidate')
p.add_argument('sheet', type=Path)
p.add_argument('time', nargs='+', type=float)
args = p.parse_args()

width, height, footer = 480, 270, 24
sheet = Image.new('RGB', (width * 2, (height + footer) * len(args.time)), '#171923')
labels = ImageDraw.Draw(sheet)
for row, timestamp in enumerate(args.time):
    for column, path in enumerate((args.source, args.candidate)):
        data = subprocess.check_output([
            'ffmpeg', '-v', 'error', '-ss', f'{timestamp:.4f}', '-i', path, '-an',
            '-frames:v', '1', '-vf', f'scale={width}:{height}',
            '-f', 'image2pipe', '-c:v', 'png', '-'
        ])
        x, y = column * width, row * (height + footer)
        sheet.paste(Image.open(BytesIO(data)), (x, y))
        stamp = f'{int(timestamp) // 60:02d}:{timestamp % 60:05.2f}'
        labels.text((x + 8, y + height + 5), f'{stamp} | ' + ('Source', 'Demo')[column], fill='white')
sheet.save(args.sheet, quality=94)
