"""Acknowledgement e-mail sent to the visitor after a contact request (PROD, 21/12/2026).

Owner's brief: a message adapted to the type of request, with a signature, the website link,
the contact details and the LinkedIn page. No text typed by the visitor is copied into the
e-mail (no name, no message, no internal identifier): the form cannot be used to send
arbitrary content to a third party. Contact details come from the operator's private
configuration, validated here; nothing is invented in code.
"""
import re
from html import escape

WEBSITE = 'https://dsig-consulting.com'
VIOLET, GOLD, INK, MIST = '#35104e', '#c9a227', '#201038', '#f5f2fa'

# Public form values (contact_form.PUBLIC_NEEDS) and the older ones still accepted by the service.
# value: (French label, English label, French next step, English next step, French delay, English delay)
MESSAGES = {
    'Demande de devis': ('Demande de devis', 'Quote request',
        'Un consultant étudie votre besoin pour préparer une proposition chiffrée. Si des précisions sont utiles (périmètre, délais, budget indicatif), nous vous contacterons avant de l’établir.',
        'A consultant is reviewing your needs to prepare a priced proposal. If we need more detail (scope, timeline, indicative budget), we will contact you before drawing it up.'),
    'Demande de démonstration': ('Demande de démonstration', 'Demonstration request',
        'Nous vous proposerons un créneau de démonstration en visioconférence ou dans vos locaux, adapté à votre activité et aux personnes concernées.',
        'We will offer you a demonstration slot, online or at your premises, tailored to your business and the people involved.'),
    'Partenariat': ('Partenariat', 'Partnership',
        'Nous étudions les complémentarités entre nos activités et reviendrons vers vous pour un premier échange.',
        'We are looking at how our activities complement each other and will get back to you for an initial discussion.'),
    'Conseil & expertise': ('Conseil & expertise', 'Consulting & expertise',
        'Nous identifions le consultant le plus adapté à votre contexte (data, systèmes d’information, IA, gestion) pour un premier échange de cadrage.',
        'We are identifying the consultant best suited to your context (data, information systems, AI, management) for an initial scoping call.'),
    'Formation': ('Formation', 'Training',
        'Nous étudions les publics, les objectifs et le format souhaités afin de vous proposer un programme adapté.',
        'We are reviewing the audience, objectives and format you need in order to propose a suitable programme.'),
    'Autre demande': ('Autre demande', 'Other request',
        'Votre demande est transmise à l’interlocuteur le plus approprié, qui reviendra vers vous.',
        'Your request has been passed to the most appropriate person, who will get back to you.'),
    'Mission en régie': ('Mission en régie', 'Staff augmentation',
        'Nous étudions les compétences, la disponibilité et la durée de la mission pour vous proposer un profil adapté.',
        'We are reviewing the skills, availability and duration required to propose a suitable profile.'),
    'Projet au forfait': ('Projet au forfait', 'Fixed-price project',
        'Nous étudions le périmètre, les livrables et les contraintes pour préparer un échange de cadrage.',
        'We are reviewing the scope, deliverables and constraints to prepare a scoping discussion.'),
}
# Owner's commitment (21/12/2026): answer within 24 to 48 hours, 48 hours at most.
DELAY = ('Nous revenons vers vous sous 24 à 48 heures.', 'We will get back to you within 24 to 48 hours.')

_TEXT = re.compile(r'[^\x00-\x1f<>]{1,80}')
_PHONE = re.compile(r'\+?[0-9][0-9 ().-]{5,28}')
_EMAIL = re.compile(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+')
_LINKEDIN = re.compile(r'https://(www\.)?linkedin\.com/(company|in)/[A-Za-z0-9_%-]{2,100}/?')


def signature(config):
    """Validated signature block from the private configuration. Raises ValueError."""
    sig = config.get('signature')
    if not isinstance(sig, dict):
        raise ValueError('signature absente')
    out = {}
    for key, pattern, required in (('name', _TEXT, True), ('title', _TEXT, False), ('email', _EMAIL, True),
                                   ('phone', _PHONE, False), ('linkedin', _LINKEDIN, True)):
        value = sig.get(key, '')
        if not isinstance(value, str) or (value and not pattern.fullmatch(value)) or (required and not value):
            raise ValueError(f'signature.{key} invalide')
        out[key] = value
    phones = sig.get('phones', [])
    if not isinstance(phones, list) or len(phones) > 3 or not all(isinstance(p, str) and _PHONE.fullmatch(p) for p in phones):
        raise ValueError('signature.phones invalide')
    out['phones'] = ([out['phone']] if out['phone'] else []) + phones
    if sig.get('whatsapp', False) not in (True, False):
        raise ValueError('signature.whatsapp invalide')
    out['whatsapp'] = sig.get('whatsapp', False)
    return out


def render(category, language, sig):
    """Return (subject, text, html). Only fixed texts and validated configuration values."""
    en = language == 'en'
    fr_label, en_label, fr_step, en_step = MESSAGES.get(category, MESSAGES['Autre demande'])
    label, step, delay = (en_label, en_step, DELAY[1]) if en else (fr_label, fr_step, DELAY[0])
    subject = f'DSIG Consulting — {label}: we have received your request' if en else f'DSIG Consulting — {label} : nous avons bien reçu votre demande'
    hello = 'Hello,' if en else 'Bonjour,'
    thanks = (f'Thank you for contacting DSIG Consulting. We have received your request ({label}).' if en
              else f'Merci d’avoir contacté DSIG Consulting. Nous avons bien reçu votre demande ({label}).')
    next_title = 'What happens next' if en else 'La suite'
    reply = ('You can reply directly to this e-mail to add any information.' if en
             else 'Vous pouvez répondre directement à cet e-mail pour compléter votre demande.')
    regards = 'Kind regards,' if en else 'Bien cordialement,'
    site_label = 'Website' if en else 'Site'
    phone_label = ('Phone' if en else 'Téléphone') + (' / WhatsApp' if sig.get('whatsapp') else '')
    auto = ('This is an automatic acknowledgement. Your data is used only to answer your request (see the privacy notice on our website).' if en
            else 'Accusé de réception automatique. Vos données servent uniquement à répondre à votre demande (voir la politique de confidentialité sur notre site).')
    who = sig['name'] + (f' — {sig["title"]}' if sig['title'] else '')
    contact_lines = [f'{site_label} : {WEBSITE}' if not en else f'{site_label}: {WEBSITE}',
                     f'E-mail : {sig["email"]}' if not en else f'E-mail: {sig["email"]}']
    contact_lines += [(f'{phone_label}: {p}' if en else f'{phone_label} : {p}') for p in sig['phones']]
    contact_lines.append(f'LinkedIn : {sig["linkedin"]}' if not en else f'LinkedIn: {sig["linkedin"]}')
    text = '\n\n'.join((hello, thanks, f'{next_title}\n{step}\n{delay}', reply,
                        f'{regards}\n\n{who}\nDSIG Consulting — DataSphere Innovation Guinée\n' + '\n'.join(contact_lines), '—\n' + auto))
    e = escape
    phones = ''.join(f'<br>{e(phone_label)} : <a href="tel:{e(re.sub(r"[^0-9+]", "", p))}" style="color:{INK}">{e(p)}</a>' for p in sig['phones'])
    html = f"""<!doctype html><html lang="{'en' if en else 'fr'}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;background:{MIST};font-family:Arial,Helvetica,sans-serif;color:{INK}">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0"><tr><td align="center" style="padding:24px 12px">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:600px;background:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e3d9ee">
<tr><td style="background:{VIOLET};padding:22px 28px;border-bottom:4px solid {GOLD}"><a href="{WEBSITE}" style="color:#ffffff;text-decoration:none;font-size:22px;font-weight:bold;letter-spacing:.5px">DSIG <span style="color:{GOLD}">Consulting</span></a></td></tr>
<tr><td style="padding:28px;font-size:15px;line-height:1.6">
<p style="margin:0 0 14px">{e(hello)}</p>
<p style="margin:0 0 18px">{e(thanks)}</p>
<p style="margin:0 0 6px;font-weight:bold;color:{VIOLET}">{e(next_title)}</p>
<p style="margin:0 0 6px">{e(step)}</p>
<p style="margin:0 0 18px">{e(delay)}</p>
<p style="margin:0 0 22px">{e(reply)}</p>
<p style="margin:0 0 18px">{e(regards)}</p>
<table role="presentation" cellspacing="0" cellpadding="0"><tr><td style="border-left:3px solid {GOLD};padding-left:14px;font-size:14px;line-height:1.6">
<strong>{e(sig['name'])}</strong>{('<br>' + e(sig['title'])) if sig['title'] else ''}<br><span style="color:{VIOLET};font-weight:bold">DSIG Consulting</span> — DataSphere Innovation Guinée<br>
<a href="{WEBSITE}" style="color:{VIOLET}">dsig-consulting.com</a><br>
<a href="mailto:{e(sig['email'])}" style="color:{INK}">{e(sig['email'])}</a>{phones}<br>
<a href="{e(sig['linkedin'])}" style="color:{VIOLET}">LinkedIn — DSIG Consulting</a>
</td></tr></table>
</td></tr>
<tr><td style="background:{MIST};padding:14px 28px;font-size:12px;color:#5b5068">{e(auto)}</td></tr>
</table></td></tr></table></body></html>"""
    return subject, text, html
