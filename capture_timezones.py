"""Apply explicit UTC travel intervals only to timestamps that need localization."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
import json
import os


def utc_boundary(value):
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Travel boundaries must include a UTC offset')
    return parsed.astimezone(timezone.utc)


def validate_rules(source):
    ZoneInfo(source['timezone'])
    prior_end=None
    for rule in sorted(source.get('timezone_rules',[]),key=lambda x:utc_boundary(x['start_utc'])):
        start=utc_boundary(rule['start_utc']);end=utc_boundary(rule['end_utc'])
        ZoneInfo(rule['timezone'])
        if start>=end:raise ValueError('Travel interval ends before it starts')
        if prior_end is not None and start<prior_end:raise ValueError('Travel timezone intervals overlap')
        prior_end=end


def localize_container(instant, source):
    instant=instant.replace(tzinfo=instant.tzinfo or timezone.utc).astimezone(timezone.utc)
    matches=[rule for rule in source.get('timezone_rules',[])
             if utc_boundary(rule['start_utc'])<=instant<utc_boundary(rule['end_utc'])]
    if len(matches)>1:raise ValueError('Ambiguous overlapping travel timezone rules')
    zone=matches[0]['timezone'] if matches else source['timezone']
    return instant.astimezone(ZoneInfo(zone)),zone


def conversion_warning(local,zone,source):
    warning=f'Container UTC converted using {zone}; review travel dates.'
    if local.date().isoformat() in source.get('travel_review_dates',[]):
        warning+=' Approximate travel boundary: verify capture location/timezone for this date.'
    return warning


def apply_profile(source,profile_path=None):
    path=Path(profile_path) if profile_path else Path(os.environ.get('MEDIA_TOOLKIT_TIMEZONE_PROFILE',str(Path(__file__).resolve().parent/'configs'/'travel-timezones.local.json')))
    result=dict(source)
    if path.exists():
        profile=json.loads(path.read_text(encoding='utf-8'))
        result['timezone_rules']=profile['timezone_rules']
        result['travel_review_dates']=profile.get('travel_review_dates',[])
        result['timezone_profile_version']=profile['version']
        validate_rules(result)
    elif profile_path:
        raise FileNotFoundError(path)
    return result
