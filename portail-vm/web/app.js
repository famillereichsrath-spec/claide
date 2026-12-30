'use strict';
const $ = (id) => document.getElementById(id);
const ICONES = {
  accueil: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z', jellyfin: 'M4 5h16v14H4zM10 9l5 3-5 3z',
  navidrome: 'M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  medias: 'M12 4v10M8 10l4 4 4-4M4 16v4h16v-4', uptime: 'M3 12h4l3-7 4 14 3-7h4', fail2ban: 'M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z',
  sauvegarde: 'M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6', adresses: 'M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1',
  raccourci: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M10 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0M12 6a6 6 0 0 1 6 6',
  comptes: 'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8M2 21c0-4 3-7 7-7s7 3 7 7M16 3.5a4 4 0 0 1 0 7M18 14.5c2.5 1 4 3.5 4 6.5',
  reglages: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4',
};
const MENU = [['accueil', 'Accueil'], ['jellyfin', 'Jellyfin'], ['navidrome', 'Navidrome'], ['medias', 'Médias'], ['uptime', 'Uptime'], ['fail2ban', 'Fail2ban'],
  ['sauvegarde', 'Sauvegarde', 1], ['adresses', 'Adresses', 1], ['comptes', 'Comptes', 1], ['reglages', 'Réglages', 1]];
const MEDIAS = [['prowlarr', 'Trackers', 'Prowlarr'], ['media2hub', 'Rechercher', 'Media2Hub'], ['mediahub', 'Ranger', 'Media hub']];
const DUREES = [[0, 'À chaque action'], [5, '5 minutes'], [10, '10 minutes'], [30, '30 minutes'], [60, '1 heure']];
let groupes = null; // comptes : même règle que les adresses
let liens = null, liensFin = 0; // adresses : gardées en mémoire tant que le portail est déverrouillé
let conf = null, etat = null, lectures = null, vue = '', onglet = 'media2hub', filtre = '';

// ---------- outils ----------
function h(balise, props, ...enfants) {
  const e = document.createElement(balise);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'class') e.className = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...enfants.flat().filter((x) => x != null && x !== false));
  return e;
}
function icone(d) {
  const s = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p);
  return s;
}
const garde = { lire(k) { try { return localStorage.getItem(k); } catch { return null; } }, ecrire(k, v) { try { localStorage.setItem(k, v); } catch { /* sans importance */ } } };
const taille = (o) => o >= 1e9 ? (o / 1e9).toLocaleString('fr', { maximumFractionDigits: 1 }) + ' Go' : Math.max(1, Math.round(o / 1e6)) + ' Mo';
const espace = (o) => o >= 1e12 ? (o / 1e12).toLocaleString('fr', { maximumFractionDigits: 1 }) + ' To' : Math.round(o / 1e9) + ' Go';
const go = (o) => (o / 2 ** 30).toLocaleString('fr', { maximumFractionDigits: 1 });
function quand(t) {
  const d = new Date(t * 1000), j = new Date(), hier = new Date(j.getFullYear(), j.getMonth(), j.getDate() - 1);
  const heure = d.toLocaleTimeString('fr', { hour: '2-digit', minute: '2-digit' });
  if (d.toDateString() === j.toDateString()) return "Aujourd'hui, " + heure;
  if (d.toDateString() === hier.toDateString()) return 'Hier, ' + heure;
  return d.toLocaleDateString('fr', { day: 'numeric', month: 'long' }) + ', ' + heure;
}
function dans(t) {
  if (t == null) return 'Jamais';
  const m = Math.max(1, Math.round((t - Date.now() / 1000) / 60));
  return 'Dans ' + (m < 60 ? m + ' min' : m < 2880 ? Math.round(m / 60) + ' h' : Math.round(m / 1440) + ' jours');
}
let minuterie;
function note(texte) { $('note').textContent = texte; clearTimeout(minuterie); minuterie = setTimeout(() => { $('note').textContent = ''; }, 5000); }

async function api(chemin, corps) {
  let r;
  try {
    r = await fetch('/api/' + chemin, corps ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) } : { cache: 'no-store' });
    r = await r.json();
  } catch { throw new Error('Le portail ne répond pas.'); }
  if (!r.ok) throw new Error(r.erreur);
  return r.data;
}

// ---------- deverrouillage ----------
let cle = null;
try { cle = JSON.parse(sessionStorage.getItem('cle')); } catch { cle = null; }
const ouvert = () => cle && cle.fin > Date.now();
function garderCle(c) { cle = c; if (!c) { liens = groupes = null; if (vue === 'adresses' || vue === 'comptes') dessinerPage(); } try { c ? sessionStorage.setItem('cle', JSON.stringify(c)) : sessionStorage.removeItem('cle'); } catch { /* memoire seule */ } dessinerVerrou(); }
function dessinerVerrou() {
  $('verrou').hidden = !ouvert();
  if (groupes && liensFin < Date.now()) { groupes = null; if (vue === 'comptes') dessinerPage(); }
  if (liens && liensFin < Date.now()) { liens = null; if (vue === 'adresses') dessinerPage(); }
  if (ouvert()) $('reste').textContent = 'Déverrouillé, encore ' + Math.ceil((cle.fin - Date.now()) / 60000) + ' min';
}
async function deverrouiller(mdp) {
  const r = await api('ouvrir', { mdp });
  if (r.unique) return r.jeton;
  garderCle({ jeton: r.jeton, fin: Date.now() + r.secondes * 1000 });
  return r.jeton;
}

// ---------- thème ----------
// Gardé dans un cookie, propre à l'appareil : le serveur l'applique dès la première image, et les pages de connexion directes le suivent.
const THEMES = { sombre: ['Sombre', '#070b14'], bresil: ['Brésil', '#011232'] };
const theme = () => document.documentElement.dataset.theme || 'sombre';
function changerTheme(t) {
  if (t === 'sombre') delete document.documentElement.dataset.theme; else document.documentElement.dataset.theme = t;
  document.querySelector('meta[name=theme-color]').content = THEMES[t][1];
  document.cookie = `portail_theme=${t}; path=/; max-age=31536000; samesite=strict`;
  dessinerTheme();
}
function dessinerTheme() {
  const t = 'Thème : ' + THEMES[theme()][0];
  $('theme').title = t; $('theme').setAttribute('aria-label', t + '. Changer');
  for (const b of document.querySelectorAll('.choix-theme')) b.textContent = t;
  if ($('choix-theme')) $('choix-theme').value = theme();
}
const autreTheme = () => changerTheme(theme() === 'sombre' ? 'bresil' : 'sombre');
const boutonTheme = () => h('button', { class: 'b mobile choix-theme', 'data-k': 'theme', onclick: autreTheme }, 'Thème : ' + THEMES[theme()][0]);
$('theme').addEventListener('click', autreTheme);

// ---------- boite de dialogue ----------
function champ(id, libelle, props) { return [h('label', { for: id }, libelle), h('input', { id, type: 'password', ...props })]; }
const champMdp = () => [...champ('mdp', 'Mot de passe admin', { autocomplete: 'current-password', required: true }),
  h('button', { type: 'button', class: 'lien-simple', onclick: oubli }, 'Mot de passe oublié ?')];
let valider = null;
function boite({ titre, texte = '', champs = [], cta, large, pre, faire }) {
  $('b-titre').textContent = titre; $('b-texte').textContent = texte; $('b-erreur').textContent = '';
  $('b-champs').replaceChildren(...champs); $('b-pre').hidden = pre == null; $('b-pre').textContent = pre || '';
  $('b-oui').textContent = cta || ''; $('b-oui').hidden = !cta; $('b-non').textContent = cta ? 'Annuler' : 'Fermer';
  $('boite').className = large ? 'large' : ''; valider = faire;
  if (!$('boite').open) $('boite').showModal();
  ($('b-champs').querySelector('input:not([type=checkbox])') || $('b-non')).focus();
  if (pre != null) $('b-pre').scrollTop = $('b-pre').scrollHeight;
}
$('b-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!valider || $('b-oui').disabled) return;
  $('b-oui').disabled = true; $('b-erreur').textContent = '';
  try { await valider(); } catch (err) { $('b-erreur').textContent = err.message; } finally { $('b-oui').disabled = false; }
});
$('b-non').addEventListener('click', () => $('boite').close());
$('boite').addEventListener('close', () => { $('b-champs').replaceChildren(); $('b-pre').textContent = ''; valider = null; });

// Mot de passe oublié : un code part à l'adresse enregistrée, et seulement à elle.
function oubli() {
  if (!conf?.recuperation) return boite({ titre: 'Mot de passe oublié', texte: "La récupération par courriel n'est pas encore active. Connecte-toi à la VM en SSH, puis lance portail-motdepasse pour choisir un nouveau mot de passe, ou portail-courriel pour activer la récupération." });
  boite({ titre: 'Mot de passe oublié', texte: "Saisis l'adresse courriel enregistrée. Aucune autre adresse ne fonctionne.", cta: 'Recevoir un code',
    champs: champ('adresse', 'Adresse courriel', { type: 'email', autocomplete: 'email', required: true }), faire: async () => {
      const r = await api('oubli', { adresse: $('adresse').value });
      boite({ titre: 'Choisir un nouveau mot de passe', texte: r.message + ' Il est valable 15 minutes.', cta: 'Changer',
        champs: [...champ('code', 'Code reçu', { type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: 12, required: true }), ...champ('n1', 'Nouveau mot de passe, 12 caractères minimum', { autocomplete: 'new-password', minlength: 12, required: true }), ...champ('n2', 'Encore une fois', { autocomplete: 'new-password', required: true })],
        faire: async () => {
          if ($('n1').value !== $('n2').value) throw new Error('Les deux nouveaux mots de passe sont différents.');
          const x = await api('reinitialiser', { code: $('code').value, nouveau: $('n1').value });
          $('boite').close(); await demarrer(); note(x.message);
        } });
    } });
}

// Action d'administration : confirmation, et mot de passe si le portail est verrouille.
function agir({ verbe, titre, texte, cta, extra = [], corps, fini, direct }) {
  const envoyer = async (jeton) => {
    const r = await api(verbe, { ...corps(), jeton });
    if (fini) fini(r); else { $('boite').close(); note(r.message); }
    actualiser();
  };
  const afficher = (mdp) => boite({ titre, texte, cta, champs: [...extra, ...(mdp ? champMdp() : [])], faire: async () => {
    const jeton = mdp ? await deverrouiller($('mdp').value) : cle && cle.jeton;
    try { await envoyer(jeton); } catch (e) {
      if (e.message !== 'verrouille') throw e;
      garderCle(null); afficher(true); $('b-erreur').textContent = 'Le portail est verrouillé, saisis le mot de passe.';
    }
  } });
  if (direct && ouvert()) envoyer(cle.jeton).catch((e) => { if (e.message === 'verrouille') { garderCle(null); afficher(true); } else note(e.message); });
  else afficher(!ouvert());
}
// Reglage de securite : toujours le mot de passe.
function regler({ verbe, titre, texte, cta = 'Enregistrer', extra = [], corps, avant, annuler }) {
  boite({ titre, texte, cta, champs: [...champMdp(), ...extra], faire: async () => {
    if (avant) avant();
    const r = await api(verbe, { ...corps(), mdp: $('mdp').value });
    if (verbe !== 'jellyfin') garderCle(null);
    $('boite').close(); if (verbe === 'mdp') await demarrer(); note(r.message); actualiser();
  } });
  if (annuler) $('boite').addEventListener('close', annuler, { once: true });
}

// ---------- pages ----------
const memo = {};
function dessiner(id, donnees, faire) {
  const s = JSON.stringify(donnees);
  if (memo[id] === s) return;
  memo[id] = s;
  const zone = $(id), actif = zone.contains(document.activeElement) && document.activeElement.dataset.k;
  zone.replaceChildren(...[faire()].flat());
  if (actif) zone.querySelector(`[data-k="${CSS.escape(actif)}"]`)?.focus();
}
const STATUTS = { ok: 'En ligne', panne: 'Ne répond pas', arrete: 'Arrêté', demarrage: 'Démarrage en cours' };
const nom = (cle) => conf.applis.find((a) => a.cle === cle).nom;

// Ce qui n'est pas un service mais peut les faire tomber : accès, disques, sauvegarde.
function soucis() {
  const i = etat.infra, s = etat.sauvegarde, l = [];
  if (!i) l.push(['Disques', 'Contrôle impossible']);
  else if (!i.en_cours) {
    if (i.caddy && i.caddy !== 'ok') l.push(['Caddy', STATUTS[i.caddy]]);
    for (const d of i.disques) if (d.statut !== 'ok') l.push(['Disque ' + d.nom, 'Absent']);
  }
  if (etat.machine.disque_utilise / etat.machine.disque_total > 0.95) l.push(['Disque système', 'Plein']);
  if (s.dossier && (s.dernier.etat === 'erreur' || (s.archives[0] && Date.now() / 1000 - s.archives[0].t > 172800))) l.push(['Sauvegarde', s.dernier.etat === 'erreur' ? 'En échec' : 'Trop ancienne']);
  return l;
}
let deplie = '';
function deplier(e, c) {
  const l = e.currentTarget.closest('.service'), oui = !l.classList.contains('ouvert');
  for (const x of l.parentNode.querySelectorAll('.ouvert')) { x.classList.remove('ouvert'); x.querySelector('.deplier').setAttribute('aria-expanded', 'false'); }
  l.classList.toggle('ouvert', oui); e.currentTarget.setAttribute('aria-expanded', String(oui)); deplie = oui ? c : '';
}
function accueilGroupe() {
  const l = [...etat.applis.map((a) => h('div', { class: 'service raccourci' }, h('div', { class: 'nom' }, h('b', {}, nom(a.cle)), h('div', { class: a.statut === 'ok' ? '' : 'mal' }, STATUTS[a.statut])),
    h('div', { class: 'boutons' }, h('button', { class: 'b cyan', 'data-k': 'o' + a.cle, onclick: () => ouvrirAppli(a.cle) }, 'Ouvrir')))),
  ...conf.raccourcis.map((r) => h('div', { class: 'service raccourci' }, h('div', { class: 'nom' }, h('b', {}, r.nom), h('div', {}, "S'ouvre à part")), h('div', { class: 'boutons' }, h('a', { class: 'b cyan', href: r.url, target: '_blank', rel: 'noopener' }, 'Ouvrir'))))];
  return [h('div', {}, h('h1', {}, conf.nom), h('p', { class: 'doux' }, l.length ? `${l.length} application${l.length > 1 ? 's' : ''} disponible${l.length > 1 ? 's' : ''}` : "Aucune application n'est encore ouverte à ce compte.")),
    l.length > 0 && h('div', { class: 'carte services etroit' }, l),
    conf.droits.some((d) => d === 'jellyfin' || d === 'navidrome') && h('p', { class: 'doux' }, 'Jellyfin et Navidrome demandent ensuite ton propre compte.'),
    /PortailAndroid/.test(navigator.userAgent) && h('a', { class: 'b', href: 'portail://connexion' }, "Adresse et VPN de l'appli"),
    boutonTheme(), h('button', { class: 'b mobile', onclick: sortir }, 'Se déconnecter')].filter(Boolean);
}
function accueil() {
  const mal = etat.applis.filter((a) => a.statut !== 'ok'), n = etat.applis.length, ips = new Set(etat.bans.map((b) => b.ip)).size;
  const infos = { fail2ban: ips ? `${ips} IP bannie${ips > 1 ? 's' : ''}` : 'Aucune IP bannie', jellyfin: lectures == null ? '' : lectures ? `${lectures} lecture${lectures > 1 ? 's' : ''} en cours` : 'Aucune lecture en cours' };
  const noms = [...mal.map((a) => nom(a.cle)), ...soucis().map((x) => x[0])];
  return [
    h('div', { class: 'tete' }, h('div', {}, h('h1', {}, noms.length ? (noms.length > 1 ? `${noms.length} points à vérifier` : `À vérifier : ${noms[0]}`) : etat.infra.en_cours ? 'Contrôle en cours' : 'Tout fonctionne'),
      noms.length > 1 && h('p', {}, noms.join(', ')),
      h('p', { class: 'doux' }, `${n - mal.length} service${n - mal.length > 1 ? 's' : ''} en ligne sur ${n}`))),
    h('div', { class: 'colonnes' },
      h('div', { class: 'carte services' }, etat.applis.map((a) => h('div', { class: 'service' + (deplie === a.cle ? ' ouvert' : '') },
        h('button', { class: 'deplier mobile', 'data-k': 'd' + a.cle, 'aria-expanded': String(deplie === a.cle), 'aria-label': 'Actions pour ' + nom(a.cle), onclick: (e) => deplier(e, a.cle) }, icone('M6 9l6 6 6-6')),
        h('div', { class: 'nom' }, h('b', {}, nom(a.cle)), h('div', { class: a.statut === 'ok' ? '' : 'mal' }, (a.statut === 'ok' && infos[a.cle]) || STATUTS[a.statut])),
        h('div', { class: 'histo' }, a.histo ? [h('div', { class: 'barres', role: 'img', 'aria-label': 'Jours avec incident sur 30 : ' + a.histo.jours.filter((j) => j === 'panne').length },
          a.histo.jours.map((j) => h('i', { class: j }))), a.histo.pct.toLocaleString('fr') + ' % sur 30 jours'] : a.cle === 'fail2ban' ? '' : "Pas d'historique dans Uptime"),
        h('div', { class: 'boutons' },
          h('button', { class: 'b', 'data-k': 'j' + a.cle, disabled: !a.pilotable, onclick: () => journaux(a.cle) }, 'Journaux'),
          h('button', { class: 'b', 'data-k': 'r' + a.cle, disabled: !a.pilotable, onclick: () => agir({ verbe: 'redemarrer', titre: `Redémarrer ${nom(a.cle)} ?`, texte: 'Le service sera coupé un moment.', cta: 'Redémarrer', corps: () => ({ appli: a.cle }) }) }, 'Redémarrer'),
          h('button', { class: 'b cyan', 'data-k': 'o' + a.cle, onclick: () => ouvrirAppli(a.cle) }, 'Ouvrir')))),
        (conf.raccourcis || []).map((r) => h('div', { class: 'service raccourci' }, h('div', { class: 'nom' }, h('b', {}, r.nom), h('div', {}, "S'ouvre à part, hors de la VM")),
          h('div', { class: 'boutons' }, h('a', { class: 'b cyan', href: r.url, target: '_blank', rel: 'noopener' }, 'Ouvrir'))))),
      h('div', { class: 'lateral' }, h('div', { class: 'carte', id: 'machine' }), carteDisques(),
        h('div', { class: 'carte' }, h('h2', {}, 'Derniers événements'), h('div', { class: 'evs' }, etat.evenements.length ? etat.evenements.map((e) => h('div', {}, e.texte, h('div', { class: 'doux petit' }, quand(e.t)))) : h('div', { class: 'doux' }, 'Rien à signaler.'))),
        h('button', { class: 'b mobile', onclick: () => aller('sauvegarde') }, 'Sauvegarde'), h('button', { class: 'b mobile', onclick: () => aller('adresses') }, 'Adresses'), h('button', { class: 'b mobile', onclick: () => aller('comptes') }, 'Comptes'), h('button', { class: 'b mobile', onclick: () => aller('reglages') }, 'Réglages'), boutonTheme(), h('button', { class: 'b mobile', onclick: sortir }, 'Se déconnecter'))),
  ];
}
function carteDisques() {
  const i = etat.infra, s = etat.sauvegarde;
  const ligne = (n, v, mal) => h('div', { class: 'ligne' }, h('span', {}, n), h('b', { class: mal ? 'mal' : '' }, v));
  return h('div', { class: 'carte', id: 'disques' }, h('h2', {}, 'Accès et disques'),
    i?.caddy && ligne('Caddy (accès aux applis)', STATUTS[i.caddy], i.caddy !== 'ok'),
    s.dossier && ligne('Dernière sauvegarde', s.dernier.etat === 'erreur' ? 'En échec' : s.archives[0] ? quand(s.archives[0].t) : i?.en_cours ? 'Contrôle en cours' : 'Inconnue', soucis().some((x) => x[0] === 'Sauvegarde')),
    !i && ligne('Disques', 'Contrôle impossible', true), i?.en_cours && ligne('Disques', 'Contrôle en cours'),
    (i?.disques || []).map((d) => {
      if (d.statut !== 'ok') return ligne(d.nom, 'Absent', true);
      const p = 1 - d.libre / d.total, b = h('i', { class: p > 0.95 ? 'haut' : '' }); b.style.width = Math.round(p * 100) + '%';
      return h('div', { class: 'jauge' }, h('div', {}, h('span', {}, d.nom), h('b', {}, `${espace(d.libre)} libres sur ${espace(d.total)}`)), h('div', { class: 'piste' }, b));
    }));
}
function machine() {
  const m = etat.machine, l = [['Mémoire', `${go(m.mem_utilisee)} sur ${go(m.mem_totale)} Go`, m.mem_utilisee / m.mem_totale], ['Processeur', m.cpu + ' %', m.cpu / 100], ['Disque système', `${go(m.disque_utilise)} sur ${go(m.disque_total)} Go`, m.disque_utilise / m.disque_total]];
  $('machine')?.replaceChildren(h('h2', {}, 'Machine DietPi'), ...l.map(([n, v, p]) => {
    const i = h('i', { class: p > 0.8 ? 'haut' : '' }); i.style.width = Math.round(p * 100) + '%';
    return h('div', { class: 'jauge' }, h('div', {}, h('span', {}, n), h('b', {}, v)), h('div', { class: 'piste' }, i));
  }));
}
function journaux(c) {
  agir({ verbe: 'journaux', titre: `Journaux de ${nom(c)}`, texte: 'Ils peuvent contenir des adresses et des noms d\'utilisateurs.', cta: 'Afficher', direct: true, corps: () => ({ appli: c }),
    fini: (r) => boite({ titre: `Journaux de ${nom(c)}`, texte: 'Les 120 dernières lignes.', pre: r.texte, large: true }) });
}
function pageFail2ban() {
  const ips = new Set(etat.bans.map((b) => b.ip)).size;
  const q = h('input', { type: 'text', id: 'q', 'data-k': 'q', inputmode: 'decimal', autocomplete: 'off' });
  q.value = filtre;
  const corps = h('tbody', {}), vide = h('p', { class: 'doux' }, 'Aucune adresse à afficher.');
  const lignes = () => {
    const l = etat.bans.filter((b) => b.ip.includes(filtre.trim()));
    vide.hidden = l.length > 0;
    corps.replaceChildren(...l.map((b) => h('tr', {}, h('th', { scope: 'row' }, b.ip), h('td', { 'data-l': 'Règle' }, b.prison), h('td', { 'data-l': 'Échecs' }, b.echecs ?? 'inconnu'),
      h('td', { 'data-l': 'Bannie' }, quand(b.debut)), h('td', { 'data-l': 'Fin' }, dans(b.fin)),
      h('td', { class: 'fin' }, h('button', { class: 'b fort', 'data-k': b.ip + b.prison, onclick: () => debannir(b) }, 'Débannir')))));
  };
  q.addEventListener('input', () => { filtre = q.value; lignes(); });
  lignes();
  return [
    h('div', { class: 'tete' }, h('div', {}, h('h1', {}, ips ? `${ips} IP bannie${ips > 1 ? 's' : ''}` : 'Aucune IP bannie'), h('p', { class: 'doux' }, 'Débannir une adresse demande le mot de passe admin.')),
      h('div', {}, h('label', { for: 'q', class: 'doux petit' }, 'Rechercher une IP'), q)),
    h('div', { class: 'carte table' }, h('table', {}, h('thead', {}, h('tr', {}, ['Adresse IP', 'Règle', 'Échecs', 'Bannie', 'Fin du ban', 'Action'].map((t, i) => h('th', { scope: 'col', class: i === 5 ? 'fin' : '' }, t)))), corps), vide),
    h('div', {}, h('h2', {}, 'IP jamais bannies'), h('p', { class: 'doux' }, "À revoir de temps en temps : l'adresse d'un particulier peut changer."),
      h('div', { class: 'puces' }, etat.confiance.length ? etat.confiance.map((ip) => h('div', {}, ip, h('button', { class: 'b', 'data-k': 'c' + ip, onclick: () => agir({ verbe: 'retirer', titre: `Retirer ${ip} ?`, texte: 'Fail2ban pourra de nouveau bannir cette adresse.', cta: 'Retirer', corps: () => ({ adresse: ip }) }) }, 'Retirer'))) : h('span', { class: 'doux' }, 'Aucune.'))),
  ];
}
function debannir(b) {
  const coche = h('input', { type: 'checkbox', id: 'jamais' });
  agir({ verbe: 'debannir', titre: `Débannir ${b.ip} ?`, texte: 'Cette adresse pourra de nouveau se connecter à tes services.', cta: 'Débannir', extra: [h('label', { class: 'coche', for: 'jamais' }, coche, 'Ne plus jamais bannir cette IP')],
    corps: () => ({ adresse: b.ip, prison: b.prison, confiance: coche.checked }) });
}
function pageSauvegarde() {
  const s = etat.sauvegarde, d = s.dernier, encours = d.etat === 'en cours' || d.etat === 'restauration', a = s.archives[0];
  const titre = d.etat === 'en cours' ? 'Sauvegarde en cours' : d.etat === 'restauration' ? 'Restauration en cours' : d.etat === 'erreur' ? 'Dernière opération en échec' : a ? 'Sauvegardé' : 'Pas encore de sauvegarde';
  return [
    h('div', {}, h('h1', {}, titre), h('p', { class: 'doux' }, d.detail || (a ? 'Dernière copie : ' + quand(a.t) : s.dossier ? 'Dossier : ' + s.dossier : "Aucun dossier de sauvegarde n'est configuré."))),
    h('div', { class: 'colonnes' },
      h('div', { class: 'carte moitie' }, h('h2', {}, 'Réglages et données des applis'), h('p', {}, 'Pour revenir en arrière après une erreur. Sans coupure.'),
        h('p', { class: 'doux' }, s.dossier ? `Chaque nuit à ${s.heure}, ${s.garder} copies gardées sur le NAS` : 'Non configuré'),
        h('button', { class: 'b cyan', 'data-k': 'sv', disabled: encours || !s.dossier, onclick: () => agir({ verbe: 'sauvegarder', titre: 'Sauvegarder maintenant ?', texte: 'Les services restent en marche pendant la copie.', cta: 'Sauvegarder', corps: () => ({}) }) }, 'Sauvegarder maintenant')),
      h('div', { class: 'carte moitie' }, h('h2', {}, 'Image complète de la VM'), h('p', {}, "Pas encore automatique. En attendant, à la main dans Freebox OS :"),
        h('ol', {}, h('li', {}, 'Éteins la VM.'), h('li', {}, 'Dans « VMs », copie son fichier disque vers un autre disque ou le NAS.'), h('li', {}, 'Rallume la VM.')))),
    s.archives.length > 0 && h('div', { class: 'carte table' }, h('table', {}, h('thead', {}, h('tr', {}, ['Date', 'Taille', 'Restauration'].map((t, i) => h('th', { scope: 'col', class: i === 2 ? 'fin' : '' }, t)))),
      h('tbody', {}, s.archives.map((x) => h('tr', {}, h('th', { scope: 'row' }, quand(x.t)), h('td', { 'data-l': 'Taille' }, taille(x.taille)),
        h('td', { class: 'fin' }, h('button', { class: 'b', 'data-k': x.nom, disabled: encours, onclick: () => agir({ verbe: 'restaurer', titre: 'Restaurer cette copie ?', texte: `Les données des applis seront remplacées par celles du ${quand(x.t).replace("Aujourd'hui", "jour même")}. Les applis s'arrêtent pendant l'opération. L'état actuel est sauvegardé avant.`, cta: 'Restaurer', corps: () => ({ nom: x.nom }) }) }, 'Restaurer'))))))),
  ].filter(Boolean);
}
async function copier(texte) {
  try { await navigator.clipboard.writeText(texte); } catch {
    const t = h('textarea', { readonly: true }); t.value = texte; document.body.append(t); t.select();
    const ok = document.execCommand('copy'); t.remove();
    if (!ok) return note('Copie impossible : ' + texte);
  }
  note('Copié : ' + texte);
}
function voirAdresses() {
  agir({ verbe: 'adresses', titre: 'Afficher les adresses', texte: 'Elles montrent comment joindre tes services.', cta: 'Afficher', direct: true, corps: () => ({}),
    fini: (r) => { liens = r; liensFin = ouvert() ? cle.fin : Date.now() + 60000; $('boite').close(); dessinerPage(); } });
}
function pageAdresses() {
  const cellule = (u, l) => h('td', { 'data-l': u ? null : l }, u ? h('div', { class: 'lien' }, h('a', { href: u, target: '_blank', rel: 'noopener' }, u), h('button', { class: 'b', 'aria-label': 'Copier ' + u, onclick: () => copier(u) }, 'Copier')) : h('span', { class: 'doux' }, 'Non, VPN uniquement'));
  if (!liens) {
    return [h('div', {}, h('h1', {}, 'Adresses'), h('p', { class: 'doux' }, 'Protégées par le mot de passe admin.')),
      h('div', {}, h('button', { class: 'b cyan', 'data-k': 'voir', onclick: voirAdresses }, 'Afficher les adresses'))];
  }
  return [
    h('div', {}, h('h1', {}, 'Adresses'), h('p', { class: 'doux' }, 'Pour ouvrir chaque application sans passer par le portail.')),
    h('div', { class: 'carte table' }, h('table', {}, h('thead', {}, h('tr', {}, ['Application', 'À la maison ou par VPN', 'Depuis Internet'].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, liens.liens.map((l) => h('tr', {}, h('th', { scope: 'row' }, l.nom, conf.applis.some((a) => a.protege && a.nom === l.nom) && h('div', { class: 'doux petit' }, 'Selon le compte')), cellule(l.local, 'Maison ou VPN'), cellule(l.externe, 'Depuis Internet')))))),
    h('p', { class: 'doux' }, "Fail2ban n'a pas de page web : il se gère seulement depuis ce portail. Accès technique à la VM : ", h('code', {}, liens.ssh)),
  ];
}
// ---------- comptes ----------
function majComptes(r) { groupes = r; liensFin = ouvert() ? cle.fin : Date.now() + 60000; if ($('boite').open) $('boite').close(); if (r.message) note(r.message); dessinerPage(); }
function voirComptes() { agir({ verbe: 'comptes', titre: 'Ouvrir les comptes', texte: "Seul l'admin peut les voir et les changer.", cta: 'Ouvrir', direct: true, corps: () => ({}), fini: majComptes }); }
const choixDuree = (garder) => {
  const s = h('select', { id: 'jours' }, garder && h('option', { value: '' }, 'Garder la durée actuelle'), [[0, 'Sans limite'], [1, '1 jour'], [3, '3 jours'], [7, '7 jours']].map(([v, t]) => h('option', { value: v }, t)));
  return [h('label', { for: 'jours' }, 'Accès ouvert pendant'), s];
};
const champNouveau = (exige) => champ('nouveau', exige ? 'Mot de passe, 12 caractères minimum' : 'Nouveau mot de passe (vide pour garder l\'actuel)', { autocomplete: 'new-password', minlength: 12, maxlength: 200, required: exige });
function ajouterGroupe() {
  agir({ verbe: 'compte_ajouter', titre: 'Ajouter un groupe', texte: 'Il ne voit rien tant que tu ne coches aucune application.', cta: 'Ajouter',
    extra: [...champ('g-nom', 'Nom du groupe', { type: 'text', autocomplete: 'off', maxlength: 30, required: true }), ...champNouveau(true), ...choixDuree(false)],
    corps: () => ({ nom: $('g-nom').value, mdp: $('nouveau').value, jours: Number($('jours').value) }), fini: majComptes });
}
function gererGroupe(g) {
  const ferme = g.statut !== 'ouvert';
  const desactiver = () => agir({ verbe: 'compte_modifier', titre: `Désactiver ${g.nom} ?`, texte: 'Ses appareils sont déconnectés du portail. Son mot de passe et ses droits sont gardés. Les comptes Jellyfin et Navidrome de chacun ne changent pas.', cta: 'Désactiver', corps: () => ({ id: g.id, actif: false }), fini: majComptes });
  const supprimer = () => agir({ verbe: 'compte_supprimer', titre: `Supprimer ${g.nom} ?`, texte: 'Ses droits et son mot de passe sont effacés, et ses appareils déconnectés du portail. Les comptes Jellyfin et Navidrome de chacun ne changent pas.', cta: 'Supprimer', corps: () => ({ id: g.id }), fini: majComptes });
  agir({ verbe: 'compte_modifier', titre: (ferme ? 'Ouvrir ' : 'Gérer ') + g.nom, texte: ferme ? 'Une fois ouvert, ce groupe peut se connecter au portail.' : 'Changer le mot de passe déconnecte tous les appareils du groupe.', cta: ferme ? 'Ouvrir' : 'Enregistrer',
    extra: [...champNouveau(!g.mdp), ...choixDuree(!ferme), h('div', { class: 'double' }, !ferme && h('button', { type: 'button', class: 'b', onclick: desactiver }, 'Désactiver'), h('button', { type: 'button', class: 'b danger', onclick: supprimer }, 'Supprimer'))],
    corps: () => ({ id: g.id, ...($('nouveau').value && { mdp: $('nouveau').value }), ...($('jours').value !== '' && { jours: Number($('jours').value) }), ...(ferme && { actif: true }) }), fini: majComptes });
}
function pageComptes() {
  const titre = h('div', {}, h('h1', {}, 'Comptes'), h('p', { class: 'doux' }, groupes ? 'Un compte par groupe. Coche les applications que chaque groupe peut ouvrir.' : "Réservés à l'admin."));
  if (!groupes) return [titre, h('div', {}, h('button', { class: 'b cyan', 'data-k': 'voirc', onclick: voirComptes }, 'Afficher les comptes'))];
  const etats = (g) => g.statut === 'expire' ? ['Accès terminé', 1] : g.statut === 'ferme' ? [g.mdp ? 'Désactivé' : 'Mot de passe à choisir', 1] : [g.fin ? "Ouvert jusqu'au " + new Date(g.fin * 1000).toLocaleString('fr', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' }) : 'Ouvert, sans limite', 0];
  const changer = (g, a) => (e) => { const c = e.currentTarget, oui = c.checked; c.checked = !oui; agir({ verbe: 'compte_modifier', titre: `${g.nom} : ${a.nom}`, texte: 'Le changement s\'applique tout de suite.', cta: 'Appliquer', direct: true, corps: () => ({ id: g.id, appli: a.cle, oui }), fini: majComptes }); };
  return [
    h('div', { class: 'tete' }, titre, h('button', { class: 'b cyan', 'data-k': 'gplus', onclick: ajouterGroupe }, 'Ajouter un groupe')),
    h('div', { class: 'carte table' }, h('table', { class: 'droits' }, h('thead', {}, h('tr', {}, ['Groupe', ...groupes.applis.map((a) => a.nom), 'Compte'].map((t) => h('th', { scope: 'col' }, t)))),
      h('tbody', {}, h('tr', { class: 'admin' }, h('th', { scope: 'row' }, 'Admin', h('div', { class: 'doux petit' }, 'Toi, toujours actif')), groupes.applis.map((a) => h('td', { 'data-l': a.nom }, h('span', { class: 'oui', role: 'img', 'aria-label': 'Toujours autorisé' }, icone('M5 12.5l5 5L19 7')))), h('td', { class: 'fin' }, h('button', { class: 'b', onclick: () => aller('reglages') }, 'Réglages'))),
        groupes.groupes.map((g) => { const [t, mal] = etats(g); return h('tr', {}, h('th', { scope: 'row' }, g.nom, h('div', { class: mal ? 'mal petit' : 'doux petit' }, t)),
          groupes.applis.map((a) => { const c = h('input', { type: 'checkbox', 'data-k': g.id + a.cle, 'aria-label': `${a.nom} pour ${g.nom}` }); c.checked = g.droits.includes(a.cle); c.addEventListener('change', changer(g, a)); return h('td', { 'data-l': a.nom }, h('label', {}, c)); }),
          h('td', { class: 'fin' }, h('button', { class: 'b' + (g.statut === 'ouvert' ? '' : ' cyan'), 'data-k': 'g' + g.id, 'aria-label': `${g.statut === 'ouvert' ? 'Gérer' : 'Ouvrir'} ${g.nom}`, onclick: () => gererGroupe(g) }, g.statut === 'ouvert' ? 'Gérer' : 'Ouvrir'))); })))),
    h('p', { class: 'doux' }, "Pour Jellyfin et Navidrome, la case affiche seulement l'application : chacun s'y connecte avec son propre compte. Le DJ mixer est un site public, la case affiche seulement son lien."),
    h('p', { class: 'doux' }, "Redémarrages, journaux, Fail2ban, sauvegarde, adresses, réglages et comptes restent réservés à l'admin."),
  ];
}
function pageReglages() {
  const duree = h('select', { id: 'duree', 'data-k': 'duree' }, DUREES.map(([v, t]) => h('option', { value: v }, t)));
  duree.value = etat.duree;
  duree.addEventListener('change', () => { const v = Number(duree.value); regler({ verbe: 'duree', titre: 'Changer la durée ?', texte: v ? `Le mot de passe sera redemandé après ${DUREES.find((d) => d[0] === v)[1]}.` : 'Le mot de passe sera demandé à chaque action.', corps: () => ({ duree: v }), annuler: () => { duree.value = etat.duree; } }); });
  const auto = h('input', { type: 'checkbox', id: 'auto' });
  auto.checked = garde.lire('auto') !== '0';
  const couleurs = h('select', { id: 'choix-theme', 'data-k': 'choix-theme' }, Object.entries(THEMES).map(([k, [t]]) => h('option', { value: k }, t)));
  couleurs.value = theme(); couleurs.addEventListener('change', () => changerTheme(couleurs.value));
  auto.addEventListener('change', () => garde.ecrire('auto', auto.checked ? '1' : '0'));
  return [
    h('div', {}, h('h1', {}, 'Réglages'), h('p', { class: 'doux' }, 'Les réglages de sécurité demandent toujours le mot de passe admin.')),
    h('div', { class: 'carte reglage' }, h('div', {}, h('h2', {}, h('label', { for: 'choix-theme' }, 'Thème')), h('p', {}, 'Propre à cet appareil. Brésil reprend les couleurs du DJ mixer.')), couleurs),
    h('div', { class: 'carte reglage' }, h('div', {}, h('h2', {}, h('label', { for: 'duree' }, 'Rester déverrouillé')), h('p', {}, "Durée pendant laquelle le mot de passe admin n'est plus redemandé.")), duree),
    h('div', { class: 'carte reglage' }, h('div', {}, h('h2', {}, 'Mot de passe admin'), h('p', {}, etat.recuperation ? 'Récupération par courriel active.' : ['Récupération par courriel à activer : lance ', h('code', {}, 'portail-courriel'), ' sur la VM.'])),
      h('button', { class: 'b', 'data-k': 'mdp', onclick: () => regler({ verbe: 'mdp', titre: 'Changer le mot de passe', texte: '12 caractères minimum. Tous les appareils seront reverrouillés.', extra: [...champ('n1', 'Nouveau mot de passe', { autocomplete: 'new-password', minlength: 12, required: true }), ...champ('n2', 'Encore une fois', { autocomplete: 'new-password', required: true })],
        avant: () => { if ($('n1').value !== $('n2').value) throw new Error('Les deux nouveaux mots de passe sont différents.'); }, corps: () => ({ nouveau: $('n1').value }) }) }, 'Changer')),
    h('div', { class: 'carte reglage' }, h('div', {}, h('h2', {}, 'Clé API Jellyfin'), h('p', {}, etat.jellyfin ? 'Enregistrée. Le portail voit les lectures en cours.' : 'À créer dans Jellyfin, Tableau de bord, Clés API. Sert à afficher les lectures et à passer en pleine fenêtre.')),
      h('button', { class: 'b', 'data-k': 'jf', onclick: () => regler({ verbe: 'jellyfin', titre: 'Clé API Jellyfin', texte: 'Laisse le champ vide pour supprimer la clé.', extra: champ('jf', 'Clé API', { autocomplete: 'off' }), corps: () => ({ cle: $('jf').value }) }) }, etat.jellyfin ? 'Remplacer' : 'Ajouter')),
    h('div', { class: 'carte reglage' }, h('div', {}, h('h2', {}, h('label', { for: 'auto' }, 'Pleine fenêtre pendant un film')), h('p', {}, etat.jellyfin ? "Masque le menu dès qu'une vidéo démarre dans Jellyfin. Réglage propre à cet appareil." : 'Demande la clé API Jellyfin ci-dessus.')), auto),
    /PortailAndroid/.test(navigator.userAgent) && h('div', { class: 'carte reglage' }, h('div', {}, h('h2', {}, 'Application Android'), h('p', {}, 'Adresse du portail, VPN et mise à jour de l\'appli.')), h('a', { class: 'b', href: 'portail://connexion' }, 'Ouvrir')),
  ].filter(Boolean);
}

// ---------- navigation et applis ----------
const enAppli = () => ['jellyfin', 'navidrome', 'medias', 'uptime'].includes(vue);
const active = () => (vue === 'medias' ? onglet : vue);
const adresse = (a, port) => `http://${location.hostname}:${port}/`;
function ouvrirAppli(c) { if (MEDIAS.some((m) => m[0] === c)) { onglet = c; aller('medias'); } else aller(c); }
function aller(v) { if (location.hash.slice(1) === v) afficher(); else location.hash = v; }
const menu = () => MENU.filter(([k, , b]) => conf?.admin || k === 'accueil' || (k === 'medias' ? MEDIAS.some((m) => conf?.droits?.includes(m[0])) : !b && conf?.droits?.includes(k)));
function montrerCadre() {
  if (vue === 'medias' && !conf.droits.includes(onglet)) onglet = MEDIAS.find((m) => conf.droits.includes(m[0]))[0];
  const a = conf.applis.find((x) => x.cle === active());
  let c = $('c-' + a.cle);
  if (!c) { c = h('iframe', { id: 'c-' + a.cle, title: a.nom, allow: 'fullscreen *; autoplay *; picture-in-picture *; clipboard-write *; encrypted-media *', src: adresse(a, a.cadre) }); $('cadres').append(c); }
  for (const f of $('cadres').children) f.hidden = f !== c;
  $('titre').textContent = vue === 'medias' ? 'Médias' : a.nom;
  $('ouvrir').href = adresse(a, a.protege ? a.cadre : a.port);
  $('onglets').replaceChildren(...(vue === 'medias' ? MEDIAS.filter(([k]) => conf.applis.some((x) => x.cle === k)).map(([k, t, n]) => h('button', { 'aria-pressed': String(k === onglet), onclick: () => { onglet = k; montrerCadre(); } }, innerWidth > 800 ? `${t} (${n})` : t)) : []));
}
function afficher() {
  const v = location.hash.slice(1);
  if (v === 'oubli') { history.replaceState(null, '', '#accueil'); afficher(); return oubli(); }
  if (!conf?.connecte) return;
  vue = menu().some((m) => m[0] === v) ? v : 'accueil';
  fenetre(false);
  for (const b of $('menu').children) b.dataset.v === vue ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
  for (const p of document.querySelectorAll('.page')) p.hidden = p.id !== 'v-' + vue;
  $('v-appli').hidden = !enAppli();
  document.title = MENU.find((m) => m[0] === vue)[1] + ' · Portail maison';
  if (enAppli()) montrerCadre(); else { $('principal').scrollTop = 0; dessinerPage(); if (vue === 'adresses' && !liens && ouvert()) voirAdresses(); if (vue === 'comptes' && !groupes && ouvert()) voirComptes(); }
}
function dessinerPage() {
  if (vue === 'comptes') dessiner('v-comptes', groupes, pageComptes);
  if (vue === 'adresses') dessiner('v-adresses', liens, pageAdresses);
  if (!etat) return;
  if (!conf.admin) { if (vue === 'accueil') dessiner('v-accueil', [conf, etat.applis], accueilGroupe); return; }
  const { machine: m, ...reste } = etat, minute = Math.floor(Date.now() / 60000);
  if (vue === 'accueil') { dessiner('v-accueil', [reste, lectures], accueil); machine(); }
  if (vue === 'fail2ban') dessiner('v-fail2ban', [reste.bans, reste.confiance, minute], pageFail2ban);
  if (vue === 'sauvegarde') dessiner('v-sauvegarde', reste.sauvegarde, pageSauvegarde);
  if (vue === 'reglages') dessiner('v-reglages', [reste.duree, reste.jellyfin, reste.recuperation], pageReglages);
}
function dessinerMenu() {
  if (!$('menu').children.length) {
    $('menu').append(...menu().map(([k, t, b]) => h('button', { 'data-v': k, class: b ? 'bureau' : '', onclick: () => aller(k) }, icone(ICONES[k]), h('span', {}, t), h('span', { class: 'pastille' }))));
  }
  if (conf?.raccourcis?.length && !$('menu').querySelector('a')) {
    ($('menu').querySelector('[data-v=navidrome]') || $('menu').lastChild).after(...conf.raccourcis.map((r) => h('a', { class: 'bureau', href: r.url, target: '_blank', rel: 'noopener', title: "S'ouvre dans un nouvel onglet" }, icone(ICONES.raccourci), h('span', {}, r.nom), h('span', { class: 'pastille', 'aria-hidden': 'true' }, '↗'))));
  }
  if (!etat) return;
  for (const b of $('menu').querySelectorAll('button')) {
    const cles = b.dataset.v === 'medias' ? MEDIAS.map((m) => m[0]) : [b.dataset.v], mal = etat.applis.some((a) => cles.includes(a.cle) && a.statut !== 'ok'), p = b.lastChild;
    const n = conf.admin ? new Set(etat.bans.map((x) => x.ip)).size : 0;
    p.textContent = mal || (conf.admin && b.dataset.v === 'sauvegarde' && soucis().some((x) => x[0] === 'Sauvegarde')) || (conf.admin && b.dataset.v === 'accueil' && soucis().length) ? '!' : b.dataset.v === 'fail2ban' && n ? n : '';
    p.className = 'pastille' + (p.textContent === '!' ? ' mal' : '');
    p.title = p.textContent === '!' ? 'À vérifier' : '';
  }
}

// ---------- pleine fenetre ----------
let auto = false, suspendu = false;
function fenetre(oui, parFilm = false) { document.body.classList.toggle('plein', oui); auto = oui && parFilm; }
$('plein').addEventListener('click', async () => { fenetre(true); try { await $('scene').requestFullscreen(); } catch { /* pleine fenetre seulement */ } });
$('quitter').addEventListener('click', () => { suspendu = auto; if (document.fullscreenElement) document.exitFullscreen(); fenetre(false); });
document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && !auto) fenetre(false); });
async function suivreFilm() {
  if (!etat?.jellyfin || document.hidden || !(vue === 'jellyfin' || vue === 'accueil')) return;
  let r;
  try { r = await api('lecture', {}); } catch { return; }
  lectures = r.connu ? r.nombre : null;
  if (vue === 'accueil') dessinerPage();
  if (vue !== 'jellyfin') return;
  if (!r.ici) { suspendu = false; if (auto) fenetre(false); }
  else if (!suspendu && !document.body.classList.contains('plein') && garde.lire('auto') !== '0') fenetre(true, true);
}

// ---------- demarrage ----------
let suite;
async function actualiser() {
  if (document.hidden) return;
  if (!conf?.connecte) return;
  try {
    etat = await api('etat'); $('alerte').hidden = true;
    if (etat.droits.join() !== conf.droits.join() || etat.admin !== conf.admin) return demarrer(); // droits changés par l'admin
  } catch (e) { if (e.message === 'deconnecte') return demarrer(); $('alerte').textContent = e.message; $('alerte').hidden = false; return; }
  dessinerMenu(); if (!enAppli()) dessinerPage();
  if (etat.infra?.en_cours) { clearTimeout(suite); suite = setTimeout(actualiser, 3000); }
}
function menuCache(oui) { document.body.classList.toggle('menu-cache', oui); garde.ecrire('menu', oui ? '0' : '1'); }
$('cacher').addEventListener('click', () => { menuCache(true); $('montrer').focus(); });
$('montrer').addEventListener('click', () => { menuCache(false); $('cacher').focus(); });
$('recharger').addEventListener('click', () => { $('c-' + active())?.remove(); montrerCadre(); });
$('verrouiller').addEventListener('click', () => { api('fermer', { jeton: cle?.jeton }).catch(() => {}); garderCle(null); note('Portail verrouillé.'); });
addEventListener('hashchange', afficher);
document.addEventListener('visibilitychange', actualiser);
// Connexion : un compte par groupe, et l'admin.
function sortir() { api('deconnexion', { jeton: cle?.jeton }).catch(() => {}).finally(demarrer); }
$('sortir').addEventListener('click', sortir);
$('c-compte').addEventListener('change', () => { garde.ecrire('compte', $('c-compte').value); $('c-oubli').hidden = $('c-compte').value !== 'admin'; $('c-mdp').value = ''; $('c-erreur').textContent = ''; });
$('c-oubli').addEventListener('click', oubli);
$('c-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  if ($('c-oui').disabled) return;
  $('c-oui').disabled = true; $('c-erreur').textContent = '';
  try {
    const r = await api('connexion', { compte: $('c-compte').value, mdp: $('c-mdp').value });
    await demarrer();
    if (r.cle) garderCle({ jeton: r.cle.jeton, fin: Date.now() + r.cle.secondes * 1000 });
  } catch (err) { $('c-erreur').textContent = err.message; $('c-mdp').select(); } finally { $('c-oui').disabled = false; }
});
/** Relit le compte connecté et redessine tout : au départ, à la connexion, à la déconnexion, et quand l'admin change les droits. */
async function demarrer() {
  let c;
  try { c = await api('config'); $('alerte').hidden = true; } catch (e) { $('alerte').textContent = e.message; $('alerte').hidden = false; return; }
  const autre = !conf?.connecte || !c.connecte || conf.nom !== c.nom;
  conf = c;
  for (const f of [...$('cadres').children]) if (autre || !conf.applis.some((a) => 'c-' + a.cle === f.id)) f.remove();
  $('menu').replaceChildren(); document.body.classList.toggle('dehors', !conf.connecte); $('v-connexion').hidden = conf.connecte;
  if (autre) { etat = null; lectures = null; for (const k of Object.keys(memo)) delete memo[k]; for (const p of document.querySelectorAll('.page')) p.replaceChildren(); }
  if (!conf.connecte || !conf.admin) garderCle(null);
  if (!conf.connecte) {
    fenetre(false); vue = ''; $('v-appli').hidden = true; for (const p of document.querySelectorAll('.page')) p.hidden = true;
    const choix = garde.lire('compte');
    $('c-compte').replaceChildren(...conf.comptes.map((x) => h('option', { value: x.id }, x.nom)));
    if (conf.comptes.some((x) => x.id === choix)) $('c-compte').value = choix;
    $('c-oubli').hidden = $('c-compte').value !== 'admin'; $('c-mdp').value = ''; document.title = 'Connexion · Portail maison';
    if (location.hash === '#oubli') { history.replaceState(null, '', '#accueil'); oubli(); } else if (!$('boite').open) $('c-mdp').focus();
    return;
  }
  $('m-nom').textContent = 'Connecté : ' + conf.nom;
  dessinerMenu(); await actualiser(); afficher(); suivreFilm();
}
(async () => {
  document.body.classList.toggle('menu-cache', garde.lire('menu') === '0');
  dessinerTheme(); dessinerVerrou(); await demarrer();
  setInterval(actualiser, 10000); setInterval(suivreFilm, 3000); setInterval(dessinerVerrou, 5000);
})();
