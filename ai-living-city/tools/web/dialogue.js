// Habitants de la page web et moteur de dialogue local (hors ligne).
// Le moteur reconnaît l'intention de la phrase (salut, prénom, métier, question sur sa vie…), répond
// selon la personnalité et la mémoire de l'habitant, et évite de répéter la même réponse.

export const normalize = (s) => s.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[’`]/g, "'");
const pick = (r, key, list) => {
  r._used ||= {};
  const used = (r._used[key] ||= []);
  let options = list.filter((x) => !used.includes(x));
  if (!options.length) { used.length = 0; options = list; }
  const x = options[Math.floor(Math.random() * options.length)];
  used.push(x);
  return x;
};
const fill = (s, m) => s.replace(/\{nom\}/g, m.playerName || "").replace(/ {2,}/g, " ");
const PLACES = [
  [/parc/, "Le parc ? Juste au coin du carrefour, avec les grands arbres."],
  [/clinique|hopital|medecin|docteur/, "La clinique est un peu plus loin, après le parc."],
  [/boulangerie|pain|croissant/, "La boulangerie Moreau est au coin de la rue. Suis l'odeur du pain chaud !"],
  [/bibliotheque|livre/, "La bibliothèque est de l'autre côté du parc, dans le vieux bâtiment en briques."],
];

export const RESIDENTS = [
  {
    id: "nadia", name: "Nadia Benali", first: "Nadia", age: 34, gender: "f", job: "infirmière",
    color: 0x4c9d93, skin: 0xc68f6c, hair: 0x2a1d17, legs: 0x26374a, pitch: 1.1, rate: 1.0, voiceIndex: 0,
    path: [[-6, 8], [-6, 20]],
    story: "Nadia a grandi à Valmont. Elle est infirmière de nuit à la clinique du quartier et aide sa voisine âgée, Mme Roussel, à faire ses courses.",
    traits: "chaleureuse, directe, fatiguée mais pleine d'humour",
    style: "phrases simples, tutoie vite, petites touches d'humour sur ses horaires de nuit",
    hello: "Bonjour !",
    day: ["Elle dort un peu après sa garde de nuit.", "Elle fait les courses de sa voisine.", "Elle se prépare pour sa garde de nuit.", "Elle est de garde à la clinique."],
    dayMe: ["Je rentre de ma garde, je vais dormir un peu.", "Je fais les courses de ma voisine, Mme Roussel.", "Je me prépare, je suis de garde cette nuit.", "Je suis en pause, ma garde n'est pas finie."],
    bye: ["À plus tard !", "Bonne journée, prends soin de toi.", "Allez, j'y vais, bisous à la famille !"],
    answers: {
      greet: ["Salut{nom} ! Ça fait plaisir de croiser une tête connue.", "Bonjour{nom} ! Tu tombes bien, j'avais besoin d'une pause."],
      first: ["Bonjour ! On ne s'est jamais parlé, je crois. Moi c'est Nadia, j'habite juste là.", "Tiens, un nouveau visage ! Je suis Nadia, l'infirmière du quartier."],
      again: ["Ah, re-bonjour{nom} ! Tu reviens me voir ?", "Coucou{nom} ! Je me souviens de toi, on a déjà discuté."],
      name: ["Je m'appelle Nadia, Nadia Benali.", "Nadia ! Tout le monde ici me connaît, à force de soigner les genoux des gamins."],
      job: ["Je suis infirmière de nuit à la clinique. Je vis à l'envers de tout le monde !", "Infirmière. Les nuits sont longues, mais j'aime vraiment mon métier."],
      life: ["J'ai grandi dans cette rue. Mes parents tenaient l'épicerie au coin, avant qu'elle ferme.", "J'aide ma voisine, Mme Roussel, elle a quatre-vingt-sept ans et un caractère en or… enfin, presque."],
      feel: ["Fatiguée, mais ça va ! Une bonne sieste et je serai neuve.", "Ça va bien, merci de demander. Et toi ?"],
      news: ["Il paraît que Luc veut ouvrir un café à côté de sa boulangerie. Ça me ferait du bien, un bon café le matin !", "Samira organise une visite des vieilles rues samedi. Tu devrais venir."],
      where: ["La clinique est un peu plus loin, après le parc. Tu ne peux pas la rater.", "Le parc ? Juste au coin, avec les grands arbres."],
      thanks: ["Avec plaisir !", "De rien, c'est normal entre voisins."],
      compliment: ["Oh, merci, c'est gentil. Ça me change des patients grincheux !", "Tu es adorable. Ça fait du bien d'entendre ça."],
      insult: ["Hé, doucement. Je ne te parle pas comme ça, moi.", "Je suis trop fatiguée pour ce genre de remarque. Bonne journée."],
      remember: ["Bien sûr que je me souviens de toi{nom} !", "Évidemment, on a déjà parlé ensemble."],
      unknown: ["Je ne suis pas sûre de comprendre… tu peux le dire autrement ?", "Ah ça, aucune idée. Demande à Samira, elle sait tout sur le quartier."],
      chat: ["Tu sais, la nuit à la clinique, on voit de tout. Le quartier est plus vivant qu'on croit.", "Moi, ce qui me manque, c'est le temps. Un jour je partirai voir la mer.", "Tu habites dans quel coin, toi ?"],
    },
  },
  {
    id: "luc", name: "Luc Moreau", first: "Luc", age: 41, gender: "m", job: "boulanger",
    color: 0xc57942, skin: 0xe0b08f, hair: 0x6b4a2f, legs: 0x3b3b44, pitch: 0.85, rate: 0.98, voiceIndex: 0,
    path: [[8, 6], [20, 6]],
    story: "Luc a repris la boulangerie de son grand-père. Il se lève à quatre heures pour préparer le pain et rêve d'ouvrir un petit café à côté.",
    traits: "jovial, bavard, fier de son pain, un peu râleur sur les prix de la farine",
    style: "familier, enthousiaste, parle volontiers de pain et de recettes",
    hello: "Salut !",
    day: ["Il livre le pain aux restaurants.", "Il fait sa pause après le rush de midi.", "Il prépare la pâte pour demain.", "Il dort : il se lève à quatre heures."],
    dayMe: ["Je livre le pain aux restaurants du quartier.", "Je souffle un peu, le rush de midi est passé.", "Je prépare la pâte pour demain matin.", "Je devrais dormir, je me lève à quatre heures !"],
    bye: ["Allez, à demain pour le pain !", "Salut ! Passe à la boutique, je te garde une baguette.", "Bonne journée !"],
    answers: {
      greet: ["Salut{nom} ! Alors, toujours en forme ?", "Hé, bonjour{nom} ! Tu as goûté ma nouvelle baguette ?"],
      first: ["Bonjour ! Luc, le boulanger. Si tu sens le pain chaud le matin, c'est moi.", "Salut ! On ne se connaît pas encore : Luc, de la boulangerie Moreau."],
      again: ["Ah, te revoilà{nom} ! Content de te revoir.", "Tiens, encore toi{nom} ! Tu vas devenir un habitué."],
      name: ["Luc. Luc Moreau, comme la boulangerie !", "Moi c'est Luc. Troisième génération de boulangers Moreau."],
      job: ["Boulanger, depuis vingt ans. Mon grand-père m'a tout appris.", "Je fais le pain du quartier. Lever à quatre heures, tous les jours sauf le lundi."],
      life: ["J'ai repris la boutique de mon grand-père. Mon rêve, c'est d'ouvrir un petit café juste à côté.", "J'ai deux enfants, ils préfèrent les croissants au pain. Je ne leur en veux pas."],
      feel: ["Ça va, ça va ! Un peu fatigué, la farine a encore augmenté.", "Très bien ! La fournée de ce matin était parfaite."],
      news: ["Paraît que Nadia a encore fait trois nuits d'affilée. Elle devrait se reposer.", "On parle de rénover la place du parc. J'espère qu'ils mettront des bancs."],
      where: ["La boulangerie ? Juste là, au coin de la rue. L'odeur te guidera.", "Le parc est tout près, de l'autre côté du carrefour."],
      thanks: ["De rien, c'est normal !", "Avec plaisir, l'ami !"],
      compliment: ["Merci ! Viens goûter mon pain aux noix, tu vas encore plus m'aimer.", "Ah, ça fait plaisir ! Tu as bon goût."],
      insult: ["Oh là, calme-toi. Je n'ai rien fait, moi.", "Si c'est pour être désagréable, va acheter ton pain ailleurs."],
      remember: ["Bien sûr{nom} ! Je n'oublie jamais un client.", "Évidemment que je me souviens, on a déjà bien discuté."],
      unknown: ["Euh… je ne suis que boulanger, moi !", "Là tu me poses une colle. Demande à Samira, elle sait tout."],
      chat: ["Le secret d'un bon pain, c'est le temps. On ne presse pas une pâte.", "Tu aimes le pain bien cuit ou plutôt blanc ?", "Un jour j'aurai mon café, avec trois tables en terrasse. Tu viendras ?"],
    },
  },
  {
    id: "samira", name: "Samira Diallo", first: "Samira", age: 67, gender: "f", job: "professeure d'histoire à la retraite",
    color: 0x8c6aaa, skin: 0x8d5a3b, hair: 0x9a9a9a, legs: 0x3d2f4f, pitch: 0.95, rate: 0.92, voiceIndex: 1,
    path: [[-8, -6], [-20, -6]],
    story: "Samira a enseigné l'histoire pendant quarante ans au collège du quartier. Elle connaît l'histoire de chaque rue et aide les jeunes à faire leurs devoirs.",
    traits: "posée, cultivée, curieuse des gens, un brin malicieuse",
    style: "vouvoie au début, phrases soignées, aime raconter des anecdotes sur le quartier",
    hello: "Bonjour, jeune homme.",
    day: ["Elle lit le journal au parc.", "Elle est à la bibliothèque.", "Elle aide des collégiens à faire leurs devoirs.", "Elle lit chez elle."],
    dayMe: ["Je vais lire mon journal au parc, comme chaque matin.", "Je vais à la bibliothèque rendre mes livres.", "J'attends des collégiens pour leurs devoirs.", "Je ne dors pas beaucoup, alors je me promène."],
    bye: ["Au revoir, et prenez soin de vous.", "À bientôt, j'ai encore mille histoires à vous raconter.", "Bonne journée, jeune homme."],
    answers: {
      greet: ["Bonjour{nom}. Quel plaisir de vous voir.", "Ah, bonjour{nom} ! Vous avez l'air en forme."],
      first: ["Bonjour, jeune homme. Je ne crois pas que nous nous connaissions. Samira Diallo.", "Bonjour ! Vous êtes nouveau ? Je suis Samira, j'ai enseigné l'histoire ici pendant quarante ans."],
      again: ["Re-bonjour{nom}. Vous revenez écouter mes vieilles histoires ?", "Tiens{nom} ! Je me souvenais de vous."],
      name: ["Samira Diallo. Mes anciens élèves m'appellent encore « Madame Diallo ».", "Je m'appelle Samira."],
      job: ["J'ai enseigné l'histoire au collège pendant quarante ans. Maintenant, j'aide les jeunes à faire leurs devoirs.", "Je suis à la retraite, mais je n'ai jamais vraiment arrêté d'enseigner."],
      life: ["Saviez-vous que ce parc était un marché aux chevaux il y a cent ans ? Chaque rue de Valmont a une histoire.", "Je suis arrivée à Valmont à vingt-cinq ans, pour un poste d'un an. J'y suis restée toute ma vie."],
      feel: ["Très bien, merci. Les genoux grincent un peu, mais la tête va bien.", "Bien, merci. Et vous, comment allez-vous ?"],
      news: ["Luc veut ouvrir un café. Je lui ai promis d'y animer des soirées d'histoire du quartier.", "La bibliothèque cherche des bénévoles le samedi, si cela vous tente."],
      where: ["La bibliothèque est de l'autre côté du parc, dans le vieux bâtiment en briques.", "Le parc ? Juste à côté, je viens d'y lire mon journal."],
      thanks: ["Je vous en prie.", "Avec plaisir, c'est tout naturel."],
      compliment: ["Vous êtes bien aimable. On ne me dit plus ça très souvent !", "Merci, jeune homme. Vous êtes bien élevé."],
      insult: ["Quarante ans de collège m'ont appris à ignorer ce genre de remarque.", "Je vous croyais mieux élevé. Bonne journée."],
      remember: ["Je n'oublie jamais un visage{nom}. Nous nous sommes déjà parlé.", "Bien sûr. Ma mémoire est mon métier !"],
      unknown: ["Hmm, je ne suis pas certaine de vous suivre. Expliquez-moi ?", "Voilà une question que je ne me suis jamais posée."],
      chat: ["Vous savez, l'histoire d'un quartier, ce sont surtout les gens qui y vivent.", "Vous lisez, vous ? Je vous prêterai un livre sur l'histoire de Valmont.", "Racontez-moi plutôt ce que vous faites dans la vie."],
    },
  },
];

const INTENTS = [
  ["bye", /\b(au revoir|bonne (journee|soiree|nuit)|a plus|a bientot|ciao|bye)\b/],
  ["insult", /\b(idiot|imbecile|nul|con|conne|deteste|degage|ta gueule|moche|stupide)\b/],
  ["thanks", /\bmerci\b/],
  ["compliment", /\b(sympa|gentil|gentille|genial|super|bravo|j'adore|tu es (belle|beau|drole)|vous etes (belle|beau|drole))\b/],
  ["myname", /(je m'appelle|mon (pre)?nom (c'est|est)|moi c'est)\s+\S+/],
  ["remember", /(souviens|rappelles|rappelez|on s'est deja|on se connait|tu me connais|vous me connaissez)/],
  ["name", /(comment (tu t'appelles|vous vous appelez|t'appelles)|ton nom|votre nom|qui es[- ]tu|tu es qui|vous etes qui|qui etes[- ]vous)/],
  ["feel", /(ca va|comment (tu vas|vas[- ]tu|allez[- ]vous|vous allez)|la forme|bien dormi)/],
  ["now", /(en ce moment|tu fais quoi la|qu'est[- ]ce que tu fais|vous faites quoi la|tu vas ou|vous allez ou|aujourd'hui)/],
  ["job", /(travail|metier|boulot|profession|tu fais quoi dans la vie|vous faites quoi dans la vie|tu bosses)/],
  ["life", /(raconte|ta vie|votre vie|histoire|parle[- ]moi de toi|parlez[- ]moi de vous|d'ou (tu viens|venez[- ]vous)|famille|enfants)/],
  ["news", /(quoi de neuf|des nouvelles|le quartier|ragot|potin|il se passe quoi)/],
  ["where", /(ou est|ou se trouve|c'est ou|comment (on va|aller)|ou je peux)/],
  ["greet", /\b(bonjour|salut|coucou|bonsoir|hello|yo|hey)\b/],
];

export function localReply(r, m, text, opening) {
  const A = r.answers;
  const nom = m.playerName ? " " + m.playerName : "";
  const f = (s) => fill(s.replace(/\{nom\}/g, nom), m);   // « Salut{nom} ! » -> « Salut Alex ! » ou « Salut ! »
  if (opening) {
    if (m.affinity < -10) return f(pick(r, "cold", ["Ah… c'est vous.", "Encore vous ? Qu'est-ce que vous voulez ?"]));
    return f(pick(r, m.met ? "again" : "first", m.met ? A.again : A.first));
  }
  const n = normalize(text);
  const intent = (INTENTS.find(([, re]) => re.test(n)) || ["other"])[0];
  switch (intent) {
    case "myname":
      return m.playerName ? f(pick(r, "nice", [`Enchanté${r.gender === "f" ? "e" : ""}, ${m.playerName} !`, `${m.playerName}, je retiens. Ravi${r.gender === "f" ? "e" : ""} de vous connaître.`]))
        : f(pick(r, "nice", ["Enchanté !", "Ravi de vous connaître !"]));
    case "now": {
      const h = new Date().getHours();
      return f(r.dayMe[h < 7 ? 3 : h < 12 ? 0 : h < 18 ? 1 : h < 22 ? 2 : 3]);
    }
    case "where": {
      const place = PLACES.find(([re]) => re.test(n));
      return f(place ? place[1] : pick(r, "where", A.where));
    }
    case "bye": return f(pick(r, "bye", r.bye));
    case "other": {
      if (/\?\s*$/.test(text)) return f(pick(r, "unknown", A.unknown));
      return f(pick(r, "chat", A.chat));
    }
    default:
      return f(pick(r, intent, A[intent] || A.chat));
  }
}
