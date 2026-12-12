"""Offline REC authority tool: key generation, fingerprint and signing. Never run on the VPS.

Private keys exist only as passphrase-encrypted PKCS8. The passphrase is read from
the terminal only. Signing attests an operator decision; it activates nothing.
"""
import argparse
import base64
import getpass
import hashlib
import hmac
import os
import re
import secrets
import stat
import sys
import warnings
from datetime import datetime,timedelta,timezone
from pathlib import Path
from cryptography.hazmat.primitives import hashes,padding,serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import rec_key_rotation_approval as rotation
import rec_operational_approval as operational
import rec_signed_approval as rehearsal
from prod_authorization import canonical
from rec_authority_revocation import NAME as REVOCATIONS,parse,revoked
from rec_business_evidence import CHECKS,review as business_document
from rec_operational_authority_loader import FILES
from rec_registry_reader import decode
from rec_signed_business_evidence import review as business_review
from rec_transaction_journal import digest

ROLLBACK_PATTERNS=dict(transaction_id=r'[0-9a-f]{32}',source=r'[0-9a-f]{40}',target=r'[0-9a-f]{40}',
    source_image_id=r'sha256:[0-9a-f]{64}',target_image_id=r'sha256:[0-9a-f]{64}',
    **dict.fromkeys(('journal_head','container_id','source_config_sha256','target_config_sha256',
                     'volume_sha256','nonce'),r'[0-9a-f]{64}'))
# type: (signing role, purpose, patterns, pairs that must differ)
TYPES=dict(
    rehearsal=('rehearsal',rehearsal.PURPOSE,rehearsal.PATTERNS,(('source','target'),)),
    operational=('operational',operational.PURPOSE,operational.PATTERNS,(('source','target'),)),
    rollback=('operational','DSIG-REC-OPERATIONAL-ROLLBACK-V1',ROLLBACK_PATTERNS,
              (('source','target'),('source_image_id','target_image_id'))),
    key_rotation=('operational',rotation.ACTIVATE,rotation.PATTERNS[rotation.ACTIVATE],
                  (('source_config_sha256','target_config_sha256'),)),
    key_rotation_rollback=('operational',rotation.ROLLBACK,rotation.PATTERNS[rotation.ROLLBACK],
                           (('source_config_sha256','target_config_sha256'),)),
    business=('business','DSIG-REC-BUSINESS-EVIDENCE-V1',None,()))
BUSINESS_BINDINGS=('transaction_id','release_id','journal_head','generation_sha256')
MAX_MINUTES=10
MINIMUM_PASSPHRASE=20
ITERATIONS=1000000
LIMIT=1024*1024
VPS_MARKERS=(Path('/etc/dsig-rec'),Path('/run/dsig-deployment'))


class Refused(Exception):
    """Carries an operator message that never contains secret material."""


def write_new(path,value):
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0),0o600)
    with os.fdopen(fd,'wb') as stream:
        stream.write(value)
        stream.flush()
        os.fsync(stream.fileno())


def read(path,*,private=False):
    path=Path(path)
    if path.is_symlink():
        raise Refused('lien symbolique refuse : '+path.name)
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_BINARY',0))
    with os.fdopen(fd,'rb') as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>LIMIT:
            raise Refused('fichier invalide : '+path.name)
        if private and os.name=='posix' and (info.st_uid!=os.getuid() or stat.S_IMODE(info.st_mode)&0o077):
            raise Refused('permissions trop larges : '+path.name)
        return stream.read(LIMIT+1)


def offline_only():
    if any(p.exists() for p in VPS_MARKERS):
        raise Refused('hote REC detecte : cet outil ne doit jamais etre execute sur le VPS')


def passphrase(label='Phrase secrete : ',*,confirm=False):
    if not sys.stdin.isatty():
        raise Refused('un terminal interactif est requis')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            value=getpass.getpass(label)
            again=getpass.getpass('Confirmer la phrase secrete : ') if confirm else value
    except getpass.GetPassWarning:
        raise Refused('saisie masquee indisponible') from None
    if value!=again:
        raise Refused('les deux saisies different')
    raw=value.encode('utf-8')
    if confirm and (len(raw)<MINIMUM_PASSPHRASE or len(set(value))<8):
        raise Refused('phrase secrete trop faible (20 octets et 8 caracteres distincts minimum)')
    if not 0<len(raw)<=1023:
        raise Refused('phrase secrete invalide')
    return raw


def public_of(key):
    return key.public_key().public_bytes(serialization.Encoding.Raw,serialization.PublicFormat.Raw)


def pin_of(public):
    return hashlib.sha256(public).hexdigest()


def der(tag,*parts):
    body=b''.join(parts)
    size=len(body)
    length=bytes([size]) if size<128 else b'\x81'+bytes([size]) if size<256 else b'\x82'+size.to_bytes(2,'big')
    return bytes([tag])+length+body


def encrypted_pkcs8(key,secret):
    """Standard PBES2 (PBKDF2-HMAC-SHA256, AES-256-CBC). BestAvailableEncryption only
    uses 2048 PBKDF2 iterations and offers no setting for PKCS8."""
    salt,iv=os.urandom(16),os.urandom(16)
    plain=key.private_bytes(serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    pad=padding.PKCS7(128).padder()
    derived=PBKDF2HMAC(algorithm=hashes.SHA256(),length=32,salt=salt,iterations=ITERATIONS).derive(secret)
    cipher=Cipher(algorithms.AES(derived),modes.CBC(iv)).encryptor()
    sealed=cipher.update(pad.update(plain)+pad.finalize())+cipher.finalize()
    oid=lambda text:der(6,bytes.fromhex(text))
    kdf=der(0x30,oid('2a864886f70d01050c'),der(0x30,der(4,salt),der(2,ITERATIONS.to_bytes(4,'big').lstrip(b'\0')),
        der(0x30,oid('2a864886f70d0209'),der(5))))
    scheme=der(0x30,oid('60864801650304012a'),der(4,iv))
    blob=der(0x30,der(0x30,oid('2a864886f70d01050d'),der(0x30,kdf,scheme)),der(4,sealed))
    text=base64.b64encode(blob)
    return (b'-----BEGIN ENCRYPTED PRIVATE KEY-----\n'
            +b''.join(text[i:i+64]+b'\n' for i in range(0,len(text),64))
            +b'-----END ENCRYPTED PRIVATE KEY-----\n')


def unlock(raw,secret):
    if not raw.startswith(b'-----BEGIN ENCRYPTED PRIVATE KEY-----'):
        raise Refused('cle privee non chiffree ou format inattendu')
    try:
        key=serialization.load_pem_private_key(raw,password=secret)
    except (ValueError,TypeError):
        raise Refused('dechiffrement impossible') from None
    if not isinstance(key,Ed25519PrivateKey):
        raise Refused('cle Ed25519 requise')
    return key


def nonce_log(key_path):
    return Path(str(key_path)+'.nonces')


def keygen(role,key_path,public_dir):
    offline_only()
    key_path,public_dir=Path(key_path).absolute(),Path(public_dir).absolute()
    for directory in (key_path.parent,public_dir):
        if not directory.is_dir():
            raise Refused('repertoire absent : '+str(directory))
    if key_path.parent.resolve()==public_dir.resolve():
        raise Refused('cle privee et elements publics doivent etre dans des repertoires distincts')
    if any((p/'.git').exists() for p in key_path.resolve().parents):
        raise Refused('cle privee refusee dans un depot Git')
    if os.name=='posix' and stat.S_IMODE(key_path.parent.stat().st_mode)&0o077:
        raise Refused('le repertoire prive doit etre en mode 0700')
    for target in (key_path,nonce_log(key_path),*(public_dir/n for n in FILES[role])):
        if os.path.lexists(target):
            raise Refused('ecrasement refuse : '+target.name)
    secret=passphrase('Nouvelle phrase secrete : ',confirm=True)
    key=Ed25519PrivateKey.generate()
    public=public_of(key)
    pin=pin_of(public)
    write_new(key_path,encrypted_pkcs8(key,secret))
    if public_of(unlock(read(key_path,private=True),secret))!=public:
        raise Refused('relecture de la cle privee invalide')
    write_new(nonce_log(key_path),b'')
    write_new(public_dir/FILES[role][0],public)
    write_new(public_dir/FILES[role][1],pin.encode()+b'\n')
    return pin


def fingerprint(public_path,*,expect=None):
    public=read(public_path)
    if len(public)!=32:
        raise Refused('une cle publique Ed25519 brute fait exactement 32 octets')
    pin=pin_of(public)
    if expect is not None and not hmac.compare_digest(pin.encode(),expect.encode()):
        raise Refused('empreinte differente de celle attendue')
    return pin


def authorities(public_dir):
    """All three public authorities must be present, pinned and pairwise distinct."""
    result={}
    for role,(public_name,pin_name) in FILES.items():
        public=read(Path(public_dir)/public_name)
        if len(public)!=32 or read(Path(public_dir)/pin_name)!=pin_of(public).encode()+b'\n':
            raise Refused('autorite publique invalide : '+role)
        result[role]=public
    if len(set(result.values()))!=len(FILES):
        raise Refused('une meme cle est utilisee pour plusieurs roles')
    path=Path(public_dir)/REVOCATIONS
    if os.path.lexists(path):
        try:
            refused=revoked(parse(read(path)))
        except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
            raise Refused('liste de revocation invalide') from None
        for role,public in result.items():
            if pin_of(public) in refused:
                raise Refused('autorite revoquee : '+role)
    return result


def validate(kind,request):
    """Strictly validate the unsigned request; return a private copy with a nonce."""
    _,_,patterns,distinct=TYPES[kind]
    try:
        body=decode(canonical(request))
        if type(body) is not dict:
            raise Refused('objet JSON requis')
        if patterns is None:
            bound={k:body[k] for k in BUSINESS_BINDINGS}
            if business_document(body,**bound,expected_sha256=digest(body))['status']!='PASS':
                raise Refused('rapport metier refuse par le contrat')
            return body
        body.setdefault('nonce',secrets.token_hex(32))
        if set(body)!=set(patterns):
            raise Refused('champs attendus : '+', '.join(sorted(patterns))+' (nonce facultatif)')
        for name,pattern in patterns.items():
            if not isinstance(body[name],str) or not re.fullmatch(pattern,body[name]):
                raise Refused('format invalide : '+name)
        for a,b in distinct:
            if body[a]==body[b]:
                raise Refused('%s et %s identiques'%(a,b))
        return body
    except (ValueError,TypeError,KeyError,AttributeError,RecursionError):
        raise Refused('requete invalide') from None


def payload_of(kind,body,minutes,now):
    if type(minutes) is not int or not 1<=minutes<=MAX_MINUTES:
        raise Refused('validite de 1 a %d minutes'%MAX_MINUTES)
    start=now.replace(microsecond=0)
    times=dict(issued_at=start.strftime('%Y-%m-%dT%H:%M:%SZ'),
               expires_at=(start+timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ'))
    if kind=='business':
        return dict(purpose=TYPES[kind][1],report=body,**times)
    return dict(body,schema=1,purpose=TYPES[kind][1],environment='REC',**times)


def check(kind,envelope,keys):
    """Run the real verifier, where one is merged, on what is about to leave this host."""
    pins={role:pin_of(public) for role,public in keys.items()}
    payload=envelope['payload']
    if kind=='business':
        report=payload['report']
        expected=dict({k:report[k] for k in BUSINESS_BINDINGS},expected_sha256=digest(report))
        return business_review(envelope,keys['business'],trusted_pin=pins['business'],expected=expected,
            operational_pin=pins['operational'],rehearsal_pin=pins['rehearsal'])['status']=='PASS'
    if kind=='rollback':
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        try:
            Ed25519PublicKey.from_public_bytes(keys['operational']).verify(
                base64.b64decode(envelope['signature'],validate=True),canonical(payload))
        except (InvalidSignature,ValueError):
            return False
        return True
    if kind in ('key_rotation','key_rotation_rollback'):
        purpose=TYPES[kind][1]
        return rotation.verify(envelope,keys['operational'],purpose=purpose,approved_pin=pins['operational'],
            other_pins=(pins['rehearsal'],pins['business']),
            expected={k:payload[k] for k in rotation.PATTERNS[purpose] if k!='nonce'})['status']=='PASS'
    module=dict(rehearsal=rehearsal,operational=operational)[kind]
    extra=dict(rehearsal_pin=pins['rehearsal']) if kind=='operational' else {}
    return module.verify(envelope,keys[kind],approved_pin=pins[kind],
        expected={k:payload[k] for k in module.PATTERNS},**extra)['status']=='PASS'


def reserve_nonce(key_path,nonce):
    """Burn the nonce locally before signing; the VPS ledger stays authoritative."""
    path=nonce_log(key_path)
    raw=read(path,private=True)
    if raw and not raw.endswith(b'\n') or nonce.encode() in raw.split(b'\n'):
        raise Refused('nonce deja utilise ou journal local de nonces invalide')
    fd=os.open(path,os.O_WRONLY|os.O_APPEND|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0))
    with os.fdopen(fd,'ab') as stream:
        stream.write(nonce.encode()+b'\n')
        stream.flush()
        os.fsync(stream.fileno())


def summary(kind,body,pin,minutes):
    lines=['TYPE                 '+kind.upper(),'OBJET                '+TYPES[kind][1],
           'EMPREINTE SIGNATAIRE '+pin,
           'VALIDITE             %d minute(s) a partir de la signature'%minutes]
    for name in sorted(body):
        if name=='checks':
            lines+=['  controle '+c+' : REUSSI (atteste par le signataire)' for c in sorted(CHECKS)]
        else:
            lines.append('  %-26s %s'%(name,body[name]))
    return '\n'.join(lines)


def sign(kind,request_path,key_path,public_dir,output,*,minutes=MAX_MINUTES,ask=input,show=print):
    offline_only()
    role=TYPES[kind][0]
    output=Path(output).absolute()
    if os.path.lexists(output):
        raise Refused('ecrasement refuse : '+output.name)
    keys=authorities(public_dir)
    try:
        request=decode(read(request_path))
    except (ValueError,RecursionError):
        raise Refused('JSON invalide') from None
    body=validate(kind,request)
    payload_of(kind,body,minutes,datetime.now(timezone.utc))
    show(summary(kind,body,pin_of(keys[role]),minutes))
    word='SIGNER '+kind.upper()+' '+body['transaction_id'][:8]
    if ask('Taper exactement "%s" pour signer : '%word)!=word:
        raise Refused('signature annulee')
    key=unlock(read(key_path,private=True),passphrase())
    if not hmac.compare_digest(public_of(key),keys[role]):
        raise Refused("cette cle privee n'est pas celle du role "+role)
    if kind!='business':
        reserve_nonce(key_path,body['nonce'])
    payload=payload_of(kind,body,minutes,datetime.now(timezone.utc))
    envelope=dict(payload=payload,signature=base64.b64encode(key.sign(canonical(payload))).decode())
    if not check(kind,envelope,keys):
        raise Refused('enveloppe refusee par le verificateur')
    write_new(output,canonical(envelope)+b'\n')
    return envelope


def main(argv=None):
    parser=argparse.ArgumentParser(description='Autorites REC, hors ligne uniquement.',allow_abbrev=False)
    commands=parser.add_subparsers(dest='command',required=True)
    a=commands.add_parser('keygen',allow_abbrev=False)
    a.add_argument('--role',required=True,choices=sorted(FILES))
    a.add_argument('--key',required=True)
    a.add_argument('--public-dir',required=True)
    a=commands.add_parser('fingerprint',allow_abbrev=False)
    a.add_argument('--public',required=True)
    a.add_argument('--expect')
    a=commands.add_parser('sign',allow_abbrev=False)
    a.add_argument('--type',required=True,choices=sorted(TYPES))
    for option in ('--request','--key','--public-dir','--output'):
        a.add_argument(option,required=True)
    a.add_argument('--minutes',type=int,default=MAX_MINUTES)
    args=parser.parse_args(argv)
    try:
        if args.command=='keygen':
            print('EMPREINTE '+args.role+' '+keygen(args.role,args.key,args.public_dir))
        elif args.command=='fingerprint':
            print(fingerprint(args.public,expect=args.expect))
        else:
            envelope=sign(args.type,args.request,args.key,args.public_dir,args.output,minutes=args.minutes)
            payload=envelope['payload']
            print('ENVELOPPE SHA-256  '+hashlib.sha256(canonical(envelope)).hexdigest())
            if args.type=='business':
                print('RAPPORT   SHA-256  '+digest(payload['report']))
                print('EVIDENCE  SHA-256  '+digest(envelope))
            else:
                print('NONCE              '+payload['nonce'])
            print('EXPIRE             '+payload['expires_at'])
        return 0
    except Refused as error:
        print('REFUSE : '+str(error),file=sys.stderr)
    except FileNotFoundError as error:
        print('REFUSE : fichier absent : '+str(error.filename),file=sys.stderr)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,EOFError,KeyboardInterrupt) as error:
        print('REFUSE : '+type(error).__name__,file=sys.stderr)
    return 1


if __name__=='__main__':
    raise SystemExit(main())
