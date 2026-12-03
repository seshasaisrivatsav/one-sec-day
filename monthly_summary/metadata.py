"""Shared capture dates and explicit timezone overrides for desktop utilities."""
from datetime import datetime
import json
import shutil
from pathlib import Path
from zoneinfo import ZoneInfo
from monthly_summary import core

def _describe(path, source, timezone_override=None,modified_fallback=False):
    zone=ZoneInfo(timezone_override) if timezone_override else None
    config=core.apply_profile(dict(type=source,timezone='America/Chicago',video_clock='utc' if source=='mobile' else 'local'))
    if path.suffix.lower() in core.reel.RAW:
        tool=shutil.which('exiftool')
        candidate=Path.home()/'Downloads/exiftool-13.32_64/exiftool-13.32_64/exiftool.exe'
        if not tool and candidate.exists():tool=str(candidate)
        stamp=None; origin='filename'; warning=''
        if tool:
            meta=json.loads(core.reel.run([tool,'-json','-DateTimeOriginal','-CreateDate','-OffsetTimeOriginal',str(path)],timeout=60))[0]
            for key in ('DateTimeOriginal','CreateDate'):
                stamp=core.reel.parse_time(meta.get(key))
                if stamp:
                    if stamp.tzinfo is None and meta.get('OffsetTimeOriginal'):
                        stamp=core.reel.parse_time(stamp.isoformat()+meta['OffsetTimeOriginal']) or stamp
                    origin='RAW '+key;break
        if not stamp:
            text,origin,warning=core.reel.filename_date(path);stamp=core.reel.parse_time(text)
        row=dict(path=str(path),source=source,kind='photo',duration=0,capture_local=stamp.isoformat() if stamp else '',date_source=origin,warnings=warning)
    else:
        row=core.reel.describe(path,config)
    stamp=core.reel.parse_time(row['capture_local'])
    if not stamp and modified_fallback:
        fallback_zone=zone or ZoneInfo('America/Chicago')
        stamp=datetime.fromtimestamp(path.stat().st_mtime,fallback_zone)
        row['capture_local']=stamp.isoformat()
        row['date_source']='filesystem Date modified fallback'
        row['warnings']=f'DATE MODIFIED FALLBACK — capture date unavailable; filesystem timestamp may reflect copying or editing. Displayed in {fallback_zone.key}; review before applying.'
    if stamp:
        if zone:
            if stamp.tzinfo is not None:
                stamp=stamp.astimezone(zone);note=f'Timezone override: {timezone_override}; converted from recorded instant.'
            else:
                stamp=stamp.replace(tzinfo=zone);note=f'Timezone override: {timezone_override}; no embedded offset, local clock kept unchanged.'
            row['capture_local']=stamp.isoformat()
        elif stamp.tzinfo is not None:
            note='Recorded / resolved UTC offset '+stamp.strftime('%z')+'.'
        else:
            note='Timezone not embedded; local clock preserved. Select a timezone override if known.'
        row['warnings']=' | '.join(x for x in (row.get('warnings',''),note) if x)
        row['day']=row['capture_local'][:10]
    return row


def describe(path,source,timezone_override=None,modified_fallback=False):
    from monthly_summary.media_cache import cached
    policy=dict(version=1,source=source,timezone=timezone_override,fallback=modified_fallback,profile=core.apply_profile(dict(type=source,timezone='America/Chicago',video_clock='utc' if source=='mobile' else 'local')))
    return cached(path,policy,lambda:_describe(path,source,timezone_override,modified_fallback))
