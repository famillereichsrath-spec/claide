'use strict';
const $ = (id) => document.getElementById(id);
const ICONES = {
  accueil: 'M4 11l8-7 8 7v9h-5v-6H9v6H4z', jellyfin: 'M4 5h16v14H4zM10 9l5 3-5 3z',
  navidrome: 'M9 18V5l11-2v13M9 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0M20 16a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
  medias: 'M12 4v10M8 10l4 4 4-4M4 16v4h16v-4', uptime: 'M3 12h4l3-7 4 14 3-7h4', fail2ban: 'M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z',
  sauvegarde: 'M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6', adresses: 'M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1',
  raccourci: 'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M10 12a2 2 0 1 0 4 0 2 2 0 1 0-4 0M12 6a6 6 0 0 1 6 6',
  reglages: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4',
};
const MENU = [['accueil', 'Accueil'], ['jellyfin', 'Jellyfin'], ['navidrome', 'Navidrome'], ['medias', 'Médias'], ['uptime', 'Uptime'], ['fail2ban', 'Fail2ban'],
  ['sauvegarde', 'Sauvegarde', 1], ['adresses', 'Adresses', 1], ['reglages', 'Réglages', 1]];
const MEDIAS = [['prowlarr', 'Trackers', 'Prowlarr'], ['media2hub', 'Rechercher', 'Media2Hub'], ['mediahub', 'Ranger', 'Media hub']];
const DUREES = [[0, 'À chaque action'], [5, '5 minutes'], [10, '10 minutes'], [30, '30 minutes'], [60, '1 heure']];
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
function garderCle(c) { cle = c; if (!c) { liens = null; if (vue === 'adresses') dessinerPage(); } try { c ? sessionStorage.setItem('cle', JSON.stringify(c)) : sessionStorage.removeItem('cle'); } catch { /* memoire seule */ } dessinerVerrou(); }
function dessinerVerrou() {
  $('verrou').hidden = !ouvert();
  if (liens && liensFin < Date.now()) { liens = null; if (vue === 'adresses') dessinerPage(); }
  if (ouvert()) $('reste').textContent = 'Déverrouillé, encore ' + Math.ceil((cle.fin - Date.now()) / 60000) + ' min';
}
async function deverrouiller(mdp) {
  const r = await api('ouvrir', { mdp });
  if (r.unique) return r.jeton;
  garderCle({ jeton: r.jeton, fin: Date.now() + r.secondes * 1000 });
  return r.jeton;
}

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
  if (!etat?.recuperation) return boite({ titre: 'Mot de passe oublié', texte: "La récupération par courriel n'est pas encore active. Connecte-toi à la VM en SSH, puis lance portail-motdepasse pour choisir un nouveau mot de passe, ou portail-courriel pour activer la récupération." });
  boite({ titre: 'Mot de passe oublié', texte: "Saisis l'adresse courriel enregistrée. Aucune autre adresse ne fonctionne.", cta: 'Recevoir un code',
    champs: champ('adresse', 'Adresse courriel', { type: 'email', autocomplete: 'email', required: true }), faire: async () => {
      const r = await api('oubli', { adresse: $('adresse').value });
      boite({ titre: 'Choisir un nouveau mot de passe', texte: r.message + ' Il est valable 15 minutes.', cta: 'Changer',
        champs: [...champ('code', 'Code reçu', { type: 'text', inputmode: 'numeric', autocomplete: 'one-time-code', maxlength: 12, required: true }), ...champ('n1', 'Nouveau mot de passe, 12 caractères minimum', { autocomplete: 'new-password', minlength: 12, required: true }), ...champ('n2', 'Encore une fois', { autocomplete: 'new-password', required: true })],
        faire: async () => {
          if ($('n1').value !== $('n2').value) throw new Error('Les deux nouveaux mots de passe sont différents.');
          const x = await api('reinitialiser', { code: $('code').value, nouveau: $('n1').value });
          garderCle(null); retirerPasse(); $('boite').close(); note(x.message); actualiser();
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
    $('boite').close(); note(r.message); actualiser();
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
        h('button', { class: 'b mobile', onclick: () => aller('sauvegarde') }, 'Sauvegarde'), h('button', { class: 'b mobile', onclick: () => aller('adresses') }, 'Adresses'), h('button', { class: 'b mobile', onclick: () => aller('reglages') }, 'Réglages'))),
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
      h('tbody', {}, liens.liens.map((l) => h('tr', {}, h('th', { scope: 'row' }, l.nom, conf.applis.some((a) => a.protege && a.nom === l.nom) && h('div', { class: 'doux petit' }, 'Demande le mot de passe admin')), cellule(l.local, 'Maison ou VPN'), cellule(l.externe, 'Depuis Internet')))))),
    h('p', { class: 'doux' }, "Fail2ban n'a pas de page web : il se gère seulement depuis ce portail. Accès technique à la VM : ", h('code', {}, liens.ssh)),
  ];
}
function pageReglages() {
  const duree = h('select', { id: 'duree', 'data-k': 'duree' }, DUREES.map(([v, t]) => h('option', { value: v }, t)));
  duree.value = etat.duree;
  duree.addEventListener('change', () => { const v = Number(duree.value); regler({ verbe: 'duree', titre: 'Changer la durée ?', texte: v ? `Le mot de passe sera redemandé après ${DUREES.find((d) => d[0] === v)[1]}.` : 'Le mot de passe sera demandé à chaque action.', corps: () => ({ duree: v }), annuler: () => { duree.value = etat.duree; } }); });
  const auto = h('input', { type: 'checkbox', id: 'auto' });
  auto.checked = garde.lire('auto') !== '0';
  auto.addEventListener('change', () => garde.ecrire('auto', auto.checked ? '1' : '0'));
  return [
    h('div', {}, h('h1', {}, 'Réglages'), h('p', { class: 'doux' }, 'Les réglages de sécurité demandent toujours le mot de passe admin.')),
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
// Appli protégée : le navigateur doit avoir un passe, obtenu avec le mot de passe admin.
let passe = false;
function demanderAcces() {
  const a = conf.applis.find((x) => x.cle === active());
  agir({ verbe: 'acces', titre: `Ouvrir ${a.nom}`, texte: "L'accès se referme après 30 minutes sans utilisation.", cta: 'Ouvrir', direct: true, corps: () => ({}),
    fini: () => { passe = true; $('boite').close(); if (enAppli()) montrerCadre(); } });
}
function retirerPasse() { passe = false; for (const a of conf.applis) if (a.protege) $('c-' + a.cle)?.remove(); if (enAppli()) montrerCadre(); }
async function verifierPasse() {
  if (!conf?.applis.some((a) => a.protege)) return;
  let v;
  try { v = (await api('acces')).valide; } catch { return; }
  if (v && !passe) { passe = true; if (enAppli()) montrerCadre(); } else if (!v && passe) retirerPasse();
}
$('entrer').addEventListener('click', demanderAcces);
function montrerCadre() {
  const a = conf.applis.find((x) => x.cle === active()), ferme = Boolean(a.protege && !passe);
  let c = $('c-' + a.cle);
  $('ferme').hidden = !ferme; $('f-titre').textContent = a.nom + ' est protégé';
  if (!c && !ferme) { c = h('iframe', { id: 'c-' + a.cle, title: a.nom, allow: 'fullscreen *; autoplay *; picture-in-picture *; clipboard-write *; encrypted-media *', src: adresse(a, a.cadre) }); $('cadres').append(c); }
  for (const f of $('cadres').children) f.hidden = f !== c;
  $('titre').textContent = vue === 'medias' ? 'Médias' : a.nom;
  $('ouvrir').href = adresse(a, a.protege ? a.cadre : a.port);
  $('onglets').replaceChildren(...(vue === 'medias' ? MEDIAS.filter(([k]) => conf.applis.some((x) => x.cle === k)).map(([k, t, n]) => h('button', { 'aria-pressed': String(k === onglet), onclick: () => { onglet = k; montrerCadre(); } }, innerWidth > 800 ? `${t} (${n})` : t)) : []));
  if (ferme && ouvert()) demanderAcces();
}
function afficher() {
  const v = location.hash.slice(1);
  if (v === 'oubli') { history.replaceState(null, '', '#accueil'); afficher(); return oubli(); }
  vue = MENU.some((m) => m[0] === v) ? v : 'accueil';
  fenetre(false);
  for (const b of $('menu').children) b.dataset.v === vue ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current');
  for (const p of document.querySelectorAll('.page')) p.hidden = p.id !== 'v-' + vue;
  $('v-appli').hidden = !enAppli();
  document.title = MENU.find((m) => m[0] === vue)[1] + ' · Portail maison';
  if (enAppli()) montrerCadre(); else { $('principal').scrollTop = 0; dessinerPage(); if (vue === 'adresses' && !liens && ouvert()) voirAdresses(); }
}
function dessinerPage() {
  if (vue === 'adresses') dessiner('v-adresses', liens, pageAdresses);
  if (!etat) return;
  const { machine: m, ...reste } = etat, minute = Math.floor(Date.now() / 60000);
  if (vue === 'accueil') { dessiner('v-accueil', [reste, lectures], accueil); machine(); }
  if (vue === 'fail2ban') dessiner('v-fail2ban', [reste.bans, reste.confiance, minute], pageFail2ban);
  if (vue === 'sauvegarde') dessiner('v-sauvegarde', reste.sauvegarde, pageSauvegarde);
  if (vue === 'reglages') dessiner('v-reglages', [reste.duree, reste.jellyfin, reste.recuperation], pageReglages);
}
function dessinerMenu() {
  if (!$('menu').children.length) {
    $('menu').append(...MENU.map(([k, t, b]) => h('button', { 'data-v': k, class: b ? 'bureau' : '', onclick: () => aller(k) }, icone(ICONES[k]), h('span', {}, t), h('span', { class: 'pastille' }))));
  }
  if (conf?.raccourcis?.length && !$('menu').querySelector('a')) {
    $('menu').querySelector('[data-v=navidrome]').after(...conf.raccourcis.map((r) => h('a', { class: 'bureau', href: r.url, target: '_blank', rel: 'noopener', title: "S'ouvre dans un nouvel onglet" }, icone(ICONES.raccourci), h('span', {}, r.nom), h('span', { class: 'pastille', 'aria-hidden': 'true' }, '↗'))));
  }
  if (!etat) return;
  for (const b of $('menu').querySelectorAll('button')) {
    const cles = b.dataset.v === 'medias' ? MEDIAS.map((m) => m[0]) : [b.dataset.v], mal = etat.applis.some((a) => cles.includes(a.cle) && a.statut !== 'ok'), p = b.lastChild;
    const n = new Set(etat.bans.map((x) => x.ip)).size;
    p.textContent = mal || (b.dataset.v === 'sauvegarde' && soucis().some((x) => x[0] === 'Sauvegarde')) || (b.dataset.v === 'accueil' && soucis().length) ? '!' : b.dataset.v === 'fail2ban' && n ? n : '';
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
  try { etat = await api('etat'); $('alerte').hidden = true; } catch (e) { $('alerte').textContent = e.message; $('alerte').hidden = false; return; }
  dessinerMenu(); if (!enAppli()) dessinerPage(); verifierPasse();
  if (etat.infra?.en_cours) { clearTimeout(suite); suite = setTimeout(actualiser, 3000); }
}
function menuCache(oui) { document.body.classList.toggle('menu-cache', oui); garde.ecrire('menu', oui ? '0' : '1'); }
$('cacher').addEventListener('click', () => { menuCache(true); $('montrer').focus(); });
$('montrer').addEventListener('click', () => { menuCache(false); $('cacher').focus(); });
$('recharger').addEventListener('click', () => { $('c-' + active())?.remove(); montrerCadre(); });
$('verrouiller').addEventListener('click', () => { api('fermer', { jeton: cle?.jeton }).catch(() => {}); garderCle(null); retirerPasse(); note('Portail verrouillé.'); });
addEventListener('hashchange', afficher);
document.addEventListener('visibilitychange', actualiser);
(async () => {
  document.body.classList.toggle('menu-cache', garde.lire('menu') === '0');
  dessinerMenu(); dessinerVerrou();
  try { conf = await api('config'); } catch (e) { $('alerte').textContent = e.message; $('alerte').hidden = false; return; }
  await verifierPasse(); await actualiser(); afficher(); suivreFilm();
  setInterval(actualiser, 10000); setInterval(suivreFilm, 3000); setInterval(dessinerVerrou, 5000);
})();
