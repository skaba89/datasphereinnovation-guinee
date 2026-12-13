"""Private encrypted PDF vault for local acceptance testing."""
import base64,binascii,hashlib,json,os,re,sqlite3,uuid
from urllib.parse import urlsplit,parse_qs
from cryptography.fernet import Fernet,InvalidToken,MultiFernet
from datetime import date
import accounts
import antivirus
import document_publications

MAX_FILE=1024*1024
MIB=1024*1024
DEFAULT_MAX=20
# Documents live in the SQLite file as Fernet text (4/3 of their size) and one encrypted backup holds 64 MiB
# (operations.MAX_DB_BYTES). 32 MiB of PDF use two thirds of it; the rest stays available for business data.
MAX_CONFIGURABLE=32
WARNING=0.8
TARGETS={'CONTRAT':'missions','CV':'consultants','DEVIS':'quotes','JUSTIFICATIF':'expenses'}

def schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS documents(id TEXT PRIMARY KEY, category TEXT NOT NULL, entity_id TEXT NOT NULL, title TEXT NOT NULL, size INTEGER NOT NULL, sha256 TEXT NOT NULL, ciphertext BLOB NOT NULL, actor TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(category,entity_id,sha256))''')
    db.execute('''CREATE TABLE IF NOT EXISTS document_history(document_id TEXT PRIMARY KEY, previous_id TEXT UNIQUE, version INTEGER NOT NULL, review_date TEXT NOT NULL DEFAULT '')''')

def limits():
    """(total, per organisation or None) in bytes. Called at start-up: an invalid value stops the server."""
    values=[]
    for name,highest in (('DSIG_DOCUMENT_MAX_MIB',MAX_CONFIGURABLE),('DSIG_DOCUMENT_ORG_MAX_MIB',None)):
        raw=os.environ.get(name,'')
        highest=highest or values[0]
        if raw and (not re.fullmatch(r'[1-9][0-9]{0,2}',raw) or int(raw)>highest):raise ValueError(f'{name} : nombre entier de Mio attendu, de 1 à {highest}.')
        values.append(int(raw) if raw else DEFAULT_MAX if not values else None)
    return values[0]*MIB,values[1]*MIB if values[1] else None

def owner(db,category,entity):
    """Organisation the file belongs to, or None for internal categories and unlinked opportunities."""
    sql=document_publications.OWNERS.get(category)
    row=db.execute('SELECT o.id,o.name FROM organizations o WHERE o.id=('+sql.replace('documents.entity_id','?')+')',(entity,)).fetchone() if sql else None
    return tuple(row) if row else None

def per_organization(db):
    """Bytes stored per organisation, every version included."""
    return {r[0]:(r[1],r[2]) for r in db.execute(f'SELECT o.id,o.name,sum(documents.size) FROM documents JOIN organizations o ON o.id=({document_publications.OWNER}) GROUP BY o.id ORDER BY 3 DESC,o.id')}

def usage(db):
    total,organization=limits()
    used=db.execute('SELECT coalesce(sum(size),0) FROM documents').fetchone()[0]
    rows=[{'id':oid,'name':name,'used':size,'warning':size>=organization*WARNING} for oid,(name,size) in per_organization(db).items()][:10] if organization else []
    return {'used':used,'limit':total,'warning':used>=total*WARNING,'organization_limit':organization,'organizations':rows}

def refusal(db,category,entity,size):
    """Why this file cannot be stored, or ''. Nothing is ever deleted to make room."""
    total,organization=limits()
    used=db.execute('SELECT coalesce(sum(size),0) FROM documents').fetchone()[0]
    mib=lambda n:f'{n/MIB:.1f}'.replace('.',',')
    if used+size>total:
        return f'Coffre documentaire plein : {mib(used)} Mio utilisés sur {total//MIB} Mio. Aucun fichier n’est supprimé automatiquement : demandez à l’exploitation de relever le plafond.'
    client=owner(db,category,entity) if organization else None
    if client:
        held=per_organization(db).get(client[0],('',0))[1]
        if held+size>organization:
            return f'Plafond documentaire atteint pour {client[1]} : {mib(held)} Mio utilisés sur {organization//MIB} Mio. Demandez à l’exploitation de relever le plafond par organisation.'
    return ''

def cipher():
    current=Fernet(os.environ.get('DSIG_DOCUMENT_KEY','').encode())
    previous=os.environ.get('DSIG_DOCUMENT_PREVIOUS_KEY','')
    return MultiFernet([current,Fernet(previous.encode())]) if previous else MultiFernet([current])

def rotate(db):
    """Rotate atomically; integrity failure rolls back all document changes."""
    if not os.environ.get('DSIG_DOCUMENT_PREVIOUS_KEY'):raise ValueError('Ancienne clé obligatoire.')
    key=cipher();current=Fernet(os.environ['DSIG_DOCUMENT_KEY'].encode())
    with db:
        db.execute('BEGIN IMMEDIATE')
        rows=db.execute('SELECT id,ciphertext,sha256,size FROM documents').fetchall()
        for oid,encrypted,digest,size in rows:
            data=key.decrypt(encrypted)
            if len(data)!=size or hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Intégrité documentaire invalide.')
            db.execute('UPDATE documents SET ciphertext=? WHERE id=?',(current.encrypt(data),oid))
        accounts.event(db,'maintenance','DOCUMENT_ROTATION','documents')
    return len(rows)

def safe_scan(h,connect,data,resource):
    try:antivirus.scan(data);return True
    except (antivirus.Infected,antivirus.Unavailable) as exc:
        infected=isinstance(exc,antivirus.Infected)
        with connect() as db:accounts.event(db,h.actor,'DOCUMENT_SCAN_REJETE' if infected else 'DOCUMENT_SCAN_INDISPONIBLE',resource)
        h.json_response(422 if infected else 503,{'error':'Document refusé par le contrôle antivirus.' if infected else 'Contrôle antivirus indisponible. Réessayez ultérieurement.'})
        return False

def send(h,connect,row,action):
    """Decrypt, verify, scan, audit, then send one stored document the caller has already authorised."""
    try:data=cipher().decrypt(row['ciphertext'])
    except (ValueError,TypeError):return h.json_response(503,{'error':'Clé documentaire non configurée.'})
    except InvalidToken:return h.json_response(503,{'error':'Document illisible.'})
    if hashlib.sha256(data).hexdigest()!=row['sha256'] or len(data)!=row['size']:return h.json_response(503,{'error':'Intégrité documentaire invalide.'})
    if not safe_scan(h,connect,data,row['id']):return
    with connect() as db:accounts.event(db,h.actor,action,row['id'])
    h.send_response(200);h.send_header('Content-Type','application/octet-stream');h.send_header('Content-Disposition',f'attachment; filename="{row["id"]}.pdf"');h.send_header('Cache-Control','no-store');h.send_header('Content-Length',str(len(data)));h.end_headers();h.wfile.write(data);return

def handle(h,connect,method):
    if not h.admin_authorized():return
    if h.headers.get('Sec-Fetch-Site')=='cross-site' or (h.headers.get('Origin') and h.headers['Origin']!=h.expected_origin()):return h.json_response(403,{'error':'Origine non autorisée.'})
    path=urlsplit(h.path).path
    if method=='GET' and path=='/api/admin/documents':
        query=parse_qs(urlsplit(h.path).query)
        try:
            page=max(1,min(10000,int(query.get('page',['1'])[0])))
            size=int(query.get('page_size',['25'])[0])
            if size not in (10,25,50):raise ValueError()
        except ValueError:return h.json_response(400,{'error':'Page invalide.'})
        with connect() as db:
            db.row_factory=sqlite3.Row
            search=query.get('q',[''])[0].strip()[:120]
            source=' FROM documents d LEFT JOIN document_history h ON h.document_id=d.id WHERE instr(lower(d.title),lower(?))>0 OR instr(lower(d.category),lower(?))>0 OR instr(lower(d.entity_id),lower(?))>0 OR instr(lower(d.id),lower(?))>0'
            args=(search,)*4
            rows=[dict(r) for r in db.execute('''SELECT d.id,d.category,d.entity_id,d.title,d.size,d.sha256,d.actor,d.created_at,coalesce(h.version,1) AS version,coalesce(h.previous_id,'') AS previous_id,coalesce(h.review_date,'') AS review_date,NOT EXISTS(SELECT 1 FROM document_history n WHERE n.previous_id=d.id) AS current'''+source+' ORDER BY d.created_at DESC,d.id LIMIT ? OFFSET ?',(*args,size,(page-1)*size))]
            for r in rows:r['review_due']=bool(r['review_date'] and r['review_date']<=date.today().isoformat())
            return h.json_response(200,{'items':rows,'total':db.execute('SELECT count(*)'+source,args).fetchone()[0],'usage':usage(db)})
    try:key=cipher()
    except (ValueError,TypeError):return h.json_response(503,{'error':'Clé documentaire non configurée.'})
    if method=='GET':
        oid=path.split('/')[-1]
        with connect() as db:
            db.row_factory=sqlite3.Row;r=db.execute('SELECT * FROM documents WHERE id=?',(oid,)).fetchone()
            if not r:return h.json_response(404,{'error':'Document introuvable.'})
        return send(h,connect,r,'DOCUMENT_TELECHARGE')
    try:
        n=int(h.headers.get('Content-Length','0'))
        if not 0<n<=MAX_FILE*4//3+4096 or h.headers.get_content_type()!='application/json':raise ValueError()
        v=json.loads(h.rfile.read(n))
        required={'category','entity_id','title','content'}
        if not isinstance(v,dict) or not required<=set(v) or set(v)-required-{'previous_id','review_date'} or any(not isinstance(x,str) for x in v.values()):raise ValueError()
        category=v['category'];entity=v['entity_id'];title=v['title'].strip()
        previous=v.get('previous_id','');review=v.get('review_date','')
        if previous and str(uuid.UUID(previous))!=previous:raise ValueError()
        if review and date.fromisoformat(review).isoformat()!=review:raise ValueError()
        if category not in TARGETS or str(uuid.UUID(entity))!=entity or not 0<len(title)<=180 or any(ord(c)<32 for c in title):raise ValueError()
        data=base64.b64decode(v['content'],validate=True)
        if not 0<len(data)<=MAX_FILE or not data.startswith(b'%PDF-') or not data.rstrip().endswith(b'%%EOF'):raise ValueError()
        digest=hashlib.sha256(data).hexdigest()
        if not safe_scan(h,connect,data,category):return
        with connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute('SELECT 1 FROM '+TARGETS[category]+' WHERE id=?',(entity,)).fetchone():raise ValueError()
            version=1
            if previous:
                prior=db.execute('SELECT d.category,d.entity_id,coalesce(h.version,1) FROM documents d LEFT JOIN document_history h ON h.document_id=d.id WHERE d.id=?',(previous,)).fetchone()
                if not prior or prior[:2]!=(category,entity):raise ValueError()
                if db.execute('SELECT 1 FROM document_history WHERE previous_id=?',(previous,)).fetchone():return h.json_response(409,{'error':'Version déjà remplacée.'})
                version=prior[2]+1
            full=refusal(db,category,entity,len(data))
            if full:return h.json_response(409,{'error':full})
            oid=str(uuid.uuid4());db.execute('INSERT INTO documents(id,category,entity_id,title,size,sha256,ciphertext,actor) VALUES(?,?,?,?,?,?,?,?)',(oid,category,entity,title,len(data),digest,key.encrypt(data),h.actor));accounts.event(db,h.actor,'DOCUMENT_DEPOSE',oid)
            db.execute('INSERT INTO document_history(document_id,previous_id,version,review_date) VALUES(?,?,?,?)',(oid,previous or None,version,review))
            if previous:accounts.event(db,h.actor,'DOCUMENT_VERSION',oid)
        return h.json_response(201,{'id':oid,'sha256':digest,'version':version})
    except (ValueError,TypeError,UnicodeError,binascii.Error):return h.json_response(400,{'error':'Document invalide (PDF, 1 Mio maximum, dossier existant).'} )
    except sqlite3.IntegrityError:return h.json_response(409,{'error':'Document identique déjà enregistré.'})
