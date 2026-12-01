"""Conservative per-file device detection for mixed media folders."""
import re
from monthly_summary import core

def classify_device(values):
    text=' '.join(str(v) for v in values).lower()
    if re.search(r'iphone|ipad|ipod|pixel|galaxy|sm-[a-z0-9]+|xperia|oneplus|xiaomi|huawei|motorola|oppo|vivo|redmi',text):
        return 'mobile'
    if re.search(r'canon|nikon|sony|ilce-|ilme-|dsc-|fujifilm|panasonic|olympus|om digital|pentax|ricoh|gopro|dji|leica',text):
        return 'camera'
    return None

def detect(path):
    photo=path.suffix.lower() in core.reel.PHOTO | core.reel.RAW
    device=[]
    if path.suffix.lower() in core.reel.RAW:
        return 'camera','Photo / camera: RAW file format.'
    if photo:
        with core.reel.Image.open(path) as image:
            tags=image.getexif()
            device=[tags.get(271,''),tags.get(272,'')]
    else:
        info=core.reel.probe(path)
        tags=dict(info.get('format',{}).get('tags',{}))
        for stream in info.get('streams',[]):tags.update(stream.get('tags',{}))
        device=[value for key,value in tags.items() if re.search(r'(^|[._])(?:make|model)$',key.lower())]
    source=classify_device(device)
    kind='Photo' if photo else 'Video'
    if source:return source,f'{kind} / {"phone" if source=="mobile" else "camera"}: device metadata ({" ".join(str(v) for v in device if v)}).'
    parts={p.upper() for p in path.parts[:-1]}
    phone='MOBILE_UPLOADS' in parts;camera='CAMERA_UPLOADS' in parts
    if phone != camera:
        source='mobile' if phone else 'camera'
        return source,f'{kind} / {"phone" if phone else "camera"}: inferred from archive folder; device metadata unavailable, review classification.'
    return 'unknown',f'{kind} / unknown device: no identifying metadata or archive folder. Local/explicit capture timestamps can still be used.'
