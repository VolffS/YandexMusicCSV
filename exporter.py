"""Public playlist export. No GUI, credentials or Spotify API calls."""
import csv
import json
import re
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

API = 'https://api.music.yandex.ru'
FIELDS = ['Position','Title','Artist','Album','Duration_ms','ISRC','Yandex_ID','Status']

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def endpoint(url):
    u = urlsplit(url.strip())
    if u.scheme != 'https' or u.netloc not in {'music.yandex.ru','music.yandex.com','music.yandex.kz','music.yandex.by'}:
        raise ValueError('Нужна HTTPS-ссылка на Яндекс Музыку')
    p = u.path.rstrip('/')
    m = re.fullmatch(r'/playlists/((?:[a-z]{2}\.)?[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})', p)
    if m:
        return '/playlist/' + m[1]
    m = re.fullmatch(r'/users/([a-zA-Z0-9_.-]+)/playlists/(\d+)', p)
    if m:
        return f'/users/{m[1]}/playlists/{m[2]}'
    raise ValueError('Неподдерживаемый формат ссылки')

def fetch(path):
    req = Request(API + path + '?richTracks=true&resumeStream=false', headers={'Accept':'application/json','User-Agent':'MusicTransfer/1.0'})
    with build_opener(NoRedirect()).open(req, timeout=30) as r:
        raw = r.read(64*1024*1024+1)
    if len(raw)>64*1024*1024:
        raise ValueError('Ответ слишком большой')
    data = json.loads(raw)
    return data.get('result', data)

def normalize(data):
    entries = data.get('tracks')
    if not isinstance(entries,list):
        raise ValueError('API не вернул список треков')
    expected = data.get('trackCount')
    if isinstance(expected,int) and expected != len(entries):
        raise ValueError(f'Неполный список: {len(entries)} из {expected}. Экспорт остановлен.')
    rows=[]
    for i, entry in enumerate(entries,1):
        t=entry.get('track') or entry
        artists=[a['name'] for a in t.get('artists',[]) if a.get('name')]
        albums=t.get('albums') or []
        title=t.get('title') or ''
        if title and t.get('version'):
            title += ' ('+t['version']+')'
        rows.append(dict(Position=i,Title=title,Artist=', '.join(artists),Album=albums[0].get('title','') if albums else '',Duration_ms=t.get('durationMs'),ISRC=t.get('isrc') or '',Yandex_ID=str(t.get('id') or entry.get('id') or ''),Status='ok' if title and artists else 'missing_metadata'))
    return {'name':data.get('title') or 'Playlist','expected_count':expected,'tracks':rows}

def safe_cell(v):
    if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')):
        return "'"+v
    return v

def filename(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', str(name)).strip(' .')[:100].rstrip(' .') or 'Playlist'
    if name.split('.')[0].upper() in {'CON','PRN','AUX','NUL', *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}:
        name = '_' + name
    return name


def save_csv(data, folder, mode='new'):
    if mode not in {'new', 'copy', 'overwrite'}:
        raise ValueError('Unknown save mode')
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stem = filename(data['name'])
    path = folder / (stem + '.csv')
    if mode == 'copy':
        n = 2
        while path.exists() or path.is_symlink():
            path = folder / f'{stem} ({n}).csv'
            n += 1
    fd, temp = tempfile.mkstemp(dir=folder, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows({k: safe_cell(v) for k,v in row.items()} for row in data['tracks'])
        if mode == 'overwrite':
            os.replace(temp, path)
        else:
            # Atomic publication without replacing an existing file.
            os.link(temp, path)
        return path
    finally:
        Path(temp).unlink(missing_ok=True)


def load_playlist(url):
    return normalize(fetch(endpoint(url)))

def target_path(data, folder):
    return Path(folder) / (filename(data['name']) + '.csv')

def target_exists(data, folder):
    path = target_path(data, folder)
    return path.exists() or path.is_symlink()
