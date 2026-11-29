"""Filesystem scanning primitives. Never follows symlinks."""
import os, heapq
from pathlib import Path
from collections import Counter


def is_link_or_junction(entry) -> bool:
    if entry.is_symlink():
        return True
    junction = getattr(Path(entry.path), 'is_junction', None)
    return bool(junction and junction())


def validate_root(root: str) -> Path:
    if not isinstance(root, str) or not root.strip() or len(root) > 4096:
        raise ValueError('A valid path is required')
    base = Path(root).expanduser().resolve(strict=True)
    if not base.is_dir():
        raise ValueError('Path must be a directory')
    return base


def validate_exclusions(base: Path, excluded_paths=None) -> set[str]:
    excluded = set()
    for raw in excluded_paths or []:
        candidate = Path(raw).expanduser().resolve(strict=False)
        if not candidate.is_relative_to(base) or candidate == base:
            raise ValueError('Excluded paths must be inside, but not equal to, the selected scan root')
        excluded.add(str(candidate))
    return excluded


def scan_path(root: str, progress=None, cancel_event=None, top_limit=100, excluded_paths=None) -> dict:
    base = validate_root(root)
    excluded = validate_exclusions(base, excluded_paths)
    files = folders = total = errors = visited = 0
    top_files, extensions, stack = [], Counter(), [base]
    folder_bytes = {str(base): 0}
    while stack:
        if cancel_event is not None and cancel_event.is_set():
            break
        current = stack.pop()
        if str(current.resolve(strict=False)) in excluded:
            continue
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    if cancel_event is not None and cancel_event.is_set(): break
                    try:
                        if is_link_or_junction(entry): continue
                        if str(Path(entry.path).resolve(strict=False)) in excluded: continue
                        if entry.is_dir(follow_symlinks=False):
                            folders += 1; child = Path(entry.path); stack.append(child); folder_bytes[str(child)] = 0
                        elif entry.is_file(follow_symlinks=False):
                            st = entry.stat(follow_symlinks=False); files += 1; total += st.st_size
                            folder_bytes[str(current)] = folder_bytes.get(str(current), 0) + st.st_size
                            ext = Path(entry.name).suffix.lower() or '(sans extension)'
                            extensions[ext] += st.st_size
                            record = {'path': entry.path, 'name': entry.name, 'size': st.st_size, 'modified': st.st_mtime, 'extension': ext}
                            item = (st.st_size, files, record)
                            if len(top_files) < top_limit: heapq.heappush(top_files, item)
                            elif item[0] > top_files[0][0]: heapq.heapreplace(top_files, item)
                        visited += 1
                    except (PermissionError, OSError): errors += 1
                    if progress and visited % 128 == 0: progress({'visited': visited, 'files': files, 'folders': folders, 'bytes': total})
        except (PermissionError, OSError): errors += 1
    cancelled = bool(cancel_event and cancel_event.is_set())
    if not cancelled:
        for folder in sorted((Path(p) for p in folder_bytes if p != str(base)), key=lambda p: len(p.parts), reverse=True):
            folder_bytes[str(folder.parent)] = folder_bytes.get(str(folder.parent), 0) + folder_bytes[str(folder)]
    top_folders = [{'path': p, 'name': Path(p).name, 'size': size} for p, size in folder_bytes.items() if p != str(base)]
    top_folders.sort(key=lambda item: item['size'], reverse=True)
    result = {'root': str(base), 'files': files, 'folders': folders, 'bytes': total, 'errors': errors, 'cancelled': cancelled, 'top_files': [r for _,_,r in sorted(top_files, key=lambda i:i[0], reverse=True)], 'top_folders': top_folders[:100], 'extensions': dict(extensions.most_common(30))}
    if progress: progress({'visited': visited, 'files': files, 'folders': folders, 'bytes': total})
    return result
