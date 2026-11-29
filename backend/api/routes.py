from pathlib import Path
import hmac
import os
import secrets
import sys

import psutil
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from backend.scanner.scan import scan_path
from backend.scanner import service

API_TOKEN = os.environ.get('DISKNOVA_API_TOKEN', '')
if not API_TOKEN and getattr(sys, 'frozen', False):
    API_TOKEN = secrets.token_urlsafe(32)

def require_local_token(request: Request):
    if API_TOKEN and not hmac.compare_digest(request.headers.get('X-DiskNova-Token', ''), API_TOKEN):
        raise HTTPException(status_code=403, detail='DiskNova local API token required')

router = APIRouter(dependencies=[Depends(require_local_token)])


class PathBody(BaseModel):
    path: str = Field(min_length=1, max_length=4096)
    exclude_paths: list[str] = Field(default_factory=list, max_length=100)


class PathsBody(BaseModel):
    paths: list[str] = Field(min_length=1, max_length=500)
    confirmed: bool = False


@router.get('/drives', summary='Mounted local volumes')
def drives():
    result = []
    for part in psutil.disk_partitions(all=False):
        try:
            usage = psutil.disk_usage(part.mountpoint)
            result.append({'path': part.mountpoint, 'device': part.device, 'filesystem': part.fstype,
                           'total': usage.total, 'used': usage.used, 'free': usage.free, 'percent': usage.percent})
        except (PermissionError, OSError):
            continue
    service.record_drive_samples(result)
    return result


@router.post('/scan', summary='Start cancellable local scan')
def start_scan(body: PathBody):
    try:
        return {'job_id': service.start_scan(body.path, body.exclude_paths)}
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/scan/latest', summary='Latest completed scan for the selected local root')
def latest_scan(path: str):
    try:
        return service.latest_scan(path)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/scan/{job_id}')
def scan_status(job_id: str):
    result = service.job(job_id)
    if result is None:
        raise HTTPException(404, 'Unknown scan job')
    return result


@router.delete('/scan/{job_id}', summary='Request cancellation')
def cancel_scan(job_id: str):
    if not service.cancel(job_id):
        raise HTTPException(404, 'Unknown scan job')
    return {'job_id': job_id, 'cancellation_requested': True}


@router.post('/scan/sync')
def scan_sync(body: PathBody):
    try:
        return scan_path(body.path, excluded_paths=body.exclude_paths)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/files', summary='Search and filter local files')
@router.get('/search', include_in_schema=False)
def search_files(path: str, q: str | None = None, ext: str | None = None,
                 min_size: int | None = Query(default=None, ge=0), max_size: int | None = Query(default=None, ge=0),
                 after: float | None = None, before: float | None = None, created_after: float | None = None,
                 created_before: float | None = None, type: str | None = None,
                 location: str | None = None, limit: int = Query(default=1000, ge=1, le=5000),
                 offset: int = Query(default=0, ge=0), sort: str = 'path', descending: bool = False):
    try:
        return service.files(path, q, ext, min_size, max_size, after, before, type, location, limit, offset, sort, descending, created_after, created_before)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/explorer', summary='Local directory listing')
def explorer(path: str, q: str | None = None, ext: str | None = None, sort: str = 'path', descending: bool = False,
            limit: int = Query(default=1000, ge=1, le=5000), offset: int = Query(default=0, ge=0)):
    try:
        return service.directory_entries(path, q=q, ext=ext, sort=sort, descending=descending, limit=limit, offset=offset)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/duplicates', summary='Find SHA-256 duplicate groups')
@router.post('/duplicates', include_in_schema=False)
def find_duplicates(path: str):
    try:
        return service.duplicates(path)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post('/duplicates/delete', summary='Move selected verified duplicate to recycle bin')
def delete_duplicate_files(root: str, body: PathsBody):
    try:
        return service.delete_duplicates(root, body.paths, body.confirmed)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get('/cleanup/candidates', summary='Read-only cleanup candidate estimate')
def cleanup_candidates(path: str):
    try:
        items = service.cleanup_candidates(path)
        return {'items': items, 'count': len(items), 'estimated_bytes': sum(item['size'] for item in items), 'simulation': True}
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post('/cleanup/simulate', summary='Dry-run selected cleanup candidates')
def simulate_cleanup(body: PathsBody):
    try:
        return service.simulate_cleanup(body.paths)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post('/cleanup/delete', summary='Move confirmed cleanup candidates to recycle bin')
def cleanup_delete(body: PathsBody):
    try:
        if not body.confirmed:
            raise ValueError('Explicit confirmation is required')
        return service.cleanup_delete(body.paths, confirmed=True)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except (RuntimeError, OSError) as exc:
        raise HTTPException(500, str(exc)) from exc


@router.get('/history', summary='Local SQLite scan history')
def history(limit: int = Query(default=100, ge=1, le=1000)):
    return service.history(limit)


@router.get('/history/operations', summary='Local cleanup and duplicate operation log')
def operation_history(limit: int = Query(default=100, ge=1, le=1000)):
    return service.operation_history(limit)


@router.get('/history/drives', summary='Local volume capacity snapshots')
def drive_history(limit: int = Query(default=1000, ge=1, le=5000)):
    return service.drive_history(limit)


@router.get('/prediction', summary='Storage-consumption estimate from local history')
def prediction():
    return service.prediction()


@router.get('/recommendations', summary='Recommendations based on stored local scans')
def recommendations(root: str | None = None):
    return service.recommendations(root)


@router.get('/intelligence', include_in_schema=False)
def intelligence(root: str | None = None):
    return {'recommendations': service.recommendations(root), 'prediction': service.prediction()}


@router.get('/reports', summary='Available local report export formats')
def report_catalog():
    return {'formats': service.report_formats()}


@router.get('/reports/{fmt}', summary='Generate a local report file')
def report_download(fmt: str, path: str):
    try:
        content, mime = service.report(path, fmt.lower())
        return Response(content=content, media_type=mime,
                        headers={'Content-Disposition': f'attachment; filename="disknova-report.{fmt.lower()}"'})
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(501, str(exc)) from exc


@router.get('/stats/extensions', summary='Extension totals based on local file data')
@router.get('/analytics/extensions', include_in_schema=False)
def extension_stats(path: str):
    try:
        return service.extension_totals(path)
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get('/stats/map', summary='Size-proportional directory tree from scanned files')
@router.get('/analytics/map', include_in_schema=False)
def storage_map(path: str):
    try:
        files = service.files(path, limit=5000, sort='size', descending=True)
        base = Path(path).expanduser().resolve()
        root = {'name': str(base), 'size': 0, 'children': {}}
        for item in files['items']:
            relative = Path(item['path']).relative_to(base)
            node = root
            for part in relative.parts:
                node = node['children'].setdefault(part, {'name': part, 'size': 0, 'children': {}})
                node['size'] += item['size']
            root['size'] += item['size']
        def finalize(node):
            node['children'] = [finalize(child) for child in sorted(node['children'].values(), key=lambda child: child['size'], reverse=True)]
            return node
        result = finalize(root)
        result['truncated'] = files['count'] > 5000 or files['truncated']
        result['sampled_files'] = files['count']
        return result
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc
