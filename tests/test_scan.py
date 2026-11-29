from backend.scanner.scan import scan_path

def test_scan_counts_files_and_bytes(tmp_path):
    (tmp_path / 'a.txt').write_text('hello')
    sub = tmp_path / 'folder'
    sub.mkdir()
    (sub / 'b.bin').write_bytes(b'1234567')
    result = scan_path(str(tmp_path))
    assert result['files'] == 2
    assert result['folders'] == 1
    assert result['bytes'] == 12
    assert result['top_files'][0]['name'] == 'b.bin'
    assert result['top_folders'][0]['name'] == 'folder'
    assert result['top_folders'][0]['size'] == 7

def test_scan_does_not_follow_symlinks(tmp_path):
    target = tmp_path / 'target'
    target.mkdir()
    (target / 'a').write_text('x')
    link = tmp_path / 'link'
    try:
        link.symlink_to(target, target_is_directory=True)
    except OSError:
        return
    assert scan_path(str(tmp_path))['files'] == 1

def test_scan_excludes_only_paths_inside_root(tmp_path):
    keep=tmp_path/'keep.txt'; keep.write_text('keep')
    excluded=tmp_path/'cache'; excluded.mkdir(); (excluded/'x').write_text('ignore')
    result=scan_path(str(tmp_path),excluded_paths=[str(excluded)])
    assert result['files']==1 and result['bytes']==4
    try: scan_path(str(tmp_path),excluded_paths=[str(tmp_path.parent)])
    except ValueError: pass
    else: assert False, 'outside-root exclusion must be rejected'
