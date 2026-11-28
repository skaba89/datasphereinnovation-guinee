"""Read-only inventory of known REC temporary-file patterns.

Names and age are indicators, never proof of ownership or inactivity.
No file content is read, no path is followed, and no deletion is performed.
"""
import os
import re
import stat

DIRS = {
    r'dsig-verify-rec-[a-z0-9_]{8}': {'verified.sqlite3'},
    r'dsig-restore-[a-z0-9_]{8}': {'restore.sqlite3'},
    r'dsig-backup-[a-z0-9_]{8}': {'snapshot.sqlite3'},
    r'dsig-backup\.[A-Za-z0-9]{8}': {'archive.dsigbak','restored.sqlite3'},
}
FLAGS=dict(cleanup_authorized=False,cleanup_executed=False,
           activation_executed=False,production_authorized=False)


def audit(root, *, owner, now, minimum_age=3600):
    if type(now) is not int or now<0 or type(minimum_age) is not int or minimum_age<3600:
        raise ValueError('invalid observation window')
    result=dict(status='FAIL',scope='rec_temp_inventory',candidates=[],suspicious_count=0,**FLAGS)
    fd=None
    try:
        fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        for name in sorted(os.listdir(fd)):
            allowed=next((files for pattern,files in DIRS.items() if re.fullmatch(pattern,name)),None)
            partial=bool(re.fullmatch(r'\.partial\.[A-Za-z0-9]{8}',name))
            if allowed is None and not partial:
                continue
            info=os.stat(name,dir_fd=fd,follow_symlinks=False)
            age=now-max(info.st_mtime,info.st_ctime)
            if info.st_uid!=owner or age<minimum_age:
                continue
            if partial:
                if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode)!=0o600 or info.st_nlink!=1:
                    result['suspicious_count']+=1
                    continue
                kind='encrypted_partial'
            else:
                if not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode)!=0o700:
                    result['suspicious_count']+=1
                    continue
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                try:
                    actual=os.fstat(child)
                    if (actual.st_dev,actual.st_ino)!=(info.st_dev,info.st_ino):
                        raise ValueError('directory changed')
                    entries=os.listdir(child)
                    valid=set(entries)<=allowed
                    for entry in entries:
                        item=os.stat(entry,dir_fd=child,follow_symlinks=False)
                        valid=valid and stat.S_ISREG(item.st_mode) and item.st_uid==owner and item.st_nlink==1
                        valid=valid and now-max(item.st_mtime,item.st_ctime)>=minimum_age
                    if not valid:
                        result['suspicious_count']+=1
                        continue
                finally:
                    os.close(child)
                kind='temporary_directory'
            result['candidates'].append(dict(name=name,kind=kind,age_seconds=int(age),
                                             review_required=True))
        result['status']='REVIEW_REQUIRED' if result['candidates'] or result['suspicious_count'] else 'PASS'
    except (OSError,ValueError,TypeError):
        result['status']='FAIL'
    finally:
        if fd is not None:
            os.close(fd)
    return result
