"""Generate a per-install secret, print once on the operator terminal."""
from pathlib import Path
import os
import secrets
import sys

def main():
    p=Path(sys.argv[1]).expanduser() if len(sys.argv)==2 else Path.home()/'.config/sirius/operator.token'
    p.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    token=secrets.token_urlsafe(32)
    try:
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    except FileExistsError:
        raise SystemExit('Token already exists; not replaced.')
    with os.fdopen(fd,'w',encoding='ascii') as f:
        f.write(token+'\n')
    print('Введите в поле пульта «Код оператора» (не публикуйте):')
    print(token)

if __name__=='__main__': main()
