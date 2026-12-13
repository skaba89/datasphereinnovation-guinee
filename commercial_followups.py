"""Internal reminders for steps of the sales cycle that nobody has closed (V293).

Computed from existing records: no table, no e-mail, no change to a customer file.
Each reminder disappears as soon as the step is recorded.
"""
DELAY_DAYS = 7
OPEN = ('PROSPECT', 'QUALIFIE', 'PROPOSITION', 'NEGOCIATION')
MARKS = ','.join('?' * len(OPEN))

# kind -> (what to do, query returning id, label, due date). Parameters: named, see reminders().
SOURCES = {
    'DEVIS_SANS_REPONSE': ('Devis transmis sans décision enregistrée', '''
        SELECT q.id,q.title,date(t.created_at,:delay) AS due FROM quotes q
        JOIN quote_transmissions t ON t.quote_id=q.id AND t.version=q.version
        JOIN opportunities o ON o.id=q.opportunity_id
        WHERE q.status='PROPOSE' AND o.status IN ('PROSPECT','QUALIFIE','PROPOSITION','NEGOCIATION')'''),
    'CONTRAT_A_ENREGISTRER': ('Devis accepté sans contrat signé enregistré', '''
        SELECT q.id,q.title,date(d.created_at,:delay) AS due FROM quotes q
        JOIN quote_decisions d ON d.quote_id=q.id AND d.decision='ACCEPTE'
        WHERE q.status='ACCEPTE' AND NOT EXISTS(SELECT 1 FROM signed_contracts c WHERE c.quote_id=q.id)
        AND NOT EXISTS(SELECT 1 FROM missions m WHERE m.quote_id=q.id)'''),
    'MISSION_A_CREER': ('Contrat signé sans mission créée', '''
        SELECT q.id,c.reference,date(c.created_at,:delay) AS due FROM signed_contracts c
        JOIN quotes q ON q.id=c.quote_id
        WHERE NOT EXISTS(SELECT 1 FROM missions m WHERE m.quote_id=q.id OR m.opportunity_id=q.opportunity_id)'''),
    'RDV_A_CLOTURER': ('Rendez-vous passé, ni terminé ni annulé', '''
        SELECT a.id,a.title,date(a.ends,'+1 day') AS due FROM appointments a WHERE a.status='PLANIFIE' '''),
    'OPPORTUNITE_SANS_SUITE': ('Opportunité ouverte sans relance, tâche ni rendez-vous prévus', '''
        SELECT o.id,o.title,date(o.created_at,:delay) AS due FROM opportunities o
        WHERE o.status IN ('PROSPECT','QUALIFIE','PROPOSITION','NEGOCIATION') AND o.followup=''
        AND NOT EXISTS(SELECT 1 FROM crm_tasks t WHERE t.opportunity_id=o.id AND t.status='A_FAIRE')
        AND NOT EXISTS(SELECT 1 FROM appointments a WHERE a.opportunity_id=o.id AND a.status='PLANIFIE')
        AND NOT EXISTS(SELECT 1 FROM quotes q JOIN quote_transmissions t ON t.quote_id=q.id AND t.version=q.version
            WHERE q.opportunity_id=o.id AND q.status='PROPOSE')'''),
}


def reminders(db, today):
    """Steps due today or earlier. The due date is stable, so a daily run never repeats a notification."""
    values = {'delay': f'+{DELAY_DAYS} days', 'today': today.isoformat()}
    items = []
    for kind, (details, query) in SOURCES.items():
        for oid, label, due in db.execute(f'SELECT * FROM ({query}) WHERE due<=:today ORDER BY due', values):
            items.append(dict(kind=kind, id=oid, label=label, due=due, priority='A_TRAITER', details=details))
    return items


def duplicate(db, values, organization_id=None):
    """Open opportunity with the same title for the same e-mail address (or company when there is none).

    Two records explicitly linked to different organisations are never duplicates, even under the same name.
    """
    if values['status'] not in OPEN:
        return False
    field = 'email' if values['email'].strip() else 'company'
    wanted = (values[field].strip().casefold(), values['title'].strip().casefold())
    return any((value.strip().casefold(), title.strip().casefold()) == wanted
               and not (organization_id and linked and linked != organization_id)
               for value, title, linked in db.execute(f"""SELECT o.{field},o.title,l.organization_id FROM opportunities o
                   LEFT JOIN organization_links l ON l.opportunity_id=o.id WHERE o.status IN ({MARKS})""", OPEN))
