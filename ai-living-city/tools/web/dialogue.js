// Habitants de la page web et moteur de dialogue local (hors ligne).
// Le moteur lit la phrase une seule fois (lirePhrase), reconnaît son sujet (prénom, âge, famille,
// métier, un autre habitant, un lieu…) et répond selon la personnalité et la mémoire de l'habitant,
// sans répéter la même réponse. Ce qu'il ne connaît pas, il le reprend avec les mots du joueur.

export const normalize = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[’`]/g, "'");
const pick = (r, key, list) => {
  r._used ||= {};
  const used = (r._used[key] ||= []);
  let options = list.filter((x) => !used.includes(x));
  if (!options.length) { used.length = 0; options = list; }
  const x = options[Math.floor(Math.random() * options.length)];
  used.push(x);
  return x;
};
const PLACES = [
  [/ parc /, "Le parc ? Juste au coin du carrefour, avec les grands arbres."],
  [/ (clinique|hopital|medecin|docteur|pharmacie) /, "La clinique est un peu plus loin, après le parc."],
  [/ (boulangerie|pain|croissants?|baguettes?) /, "La boulangerie Moreau est au coin de la rue. Suis l'odeur du pain chaud !"],
  [/ (bibliotheque|livres?) /, "La bibliothèque est de l'autre côté du parc, dans le vieux bâtiment en briques."],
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

// Sujets en plus de « answers » : réponses par sujet, ce que chacun pense des autres, sa spécialité.
const MORE = {
  nadia: {
    tu: true, passion: "la mer",
    age: ["J'ai trente-quatre ans. Les nuits de garde m'en donnent dix de plus !", "Trente-quatre ans. Et toi ?"],
    family: ["Pas d'enfants pour l'instant. Mes parents habitent toujours la rue d'à côté.", "Je vis seule, mais avec Mme Roussel à côté, je ne m'ennuie jamais."],
    home: ["J'habite juste là, au deuxième étage, au-dessus de l'ancienne épicerie de mes parents."],
    plans: ["Ce soir ? Je suis de garde, comme presque tous les soirs.", "Ce week-end, je dors. Et si je me réveille, j'irai au parc."],
    food: ["Le couscous de ma mère, sans hésiter. Et un croissant de chez Luc après une nuit de garde.", "Je mange souvent n'importe quoi à trois heures du matin… mais j'adore le couscous."],
    likes: ["J'adore la mer. Je n'y vais jamais, mais j'en rêve.", "Mon temps libre ? Dormir ! Et lire des romans policiers."],
    weather: ["Je ne sais même pas, je dormais ! Il fait beau ?", "Quand on travaille la nuit, le temps qu'il fait, c'est surtout froid ou pas froid."],
    joke: ["Tu sais pourquoi les infirmières ont toujours un stylo ? Parce que les médecins perdent toujours le leur !", "Un patient m'a demandé si je dormais la journée. Je lui ai dit : « Seulement quand je travaille de nuit. »"],
    help: ["Si tu es malade, passe à la clinique. Et bois de l'eau, c'est déjà la moitié du traitement !", "Dis-moi ce qui ne va pas, je t'écoute."],
    me: ["Je te trouve sympa. Tu prends le temps de discuter, c'est rare.", "Tu as l'air quelqu'un de bien."],
    sad: ["Oh… tu veux en parler ? Je suis infirmière, j'ai l'habitude d'écouter.", "Prends soin de toi. Une bonne nuit de sommeil, ça aide plus qu'on croit."],
    why: ["Pourquoi ? Bonne question. Parfois il n'y a pas de raison, c'est la vie.", "Parce que c'est comme ça à Valmont !"],
    ok: ["D'accord !", "Ça marche.", "Ah, je vois."],
    knows: { luc: "Luc ? Le boulanger. Ses croissants me sauvent après chaque garde.", samira: "Samira, c'est la mémoire du quartier. Elle a eu mes parents comme élèves !", nadia: "C'est moi !" },
    special: [[/ (malade|mal a|fievre|soign|sante|medicament|blesse|douleur|tousse) /, "Si tu as mal, passe à la clinique. Et si c'est grave, appelle le 15, ne traîne pas."],
      [/ (nuit|garde|horaires?|dormir|dors|sommeil|fatigue) /, "Je travaille de nuit, de vingt heures à six heures. Le jour, j'essaie de dormir… quand le quartier me laisse."],
      [/ (roussel|voisine) /, "Mme Roussel a quatre-vingt-sept ans. Je lui fais ses courses, et elle me raconte sa jeunesse."]],
    offTopic: ["{Sujet} ? Ah, là tu me poses une colle. Moi, à part la clinique…", "{Sujet} ? Je n'y connais pas grand-chose. Demande à Samira, elle sait tout.", "Tu me parles de {sujet} ? Je n'ai pas d'avis, désolée. Raconte-moi, toi !"],
  },
  luc: {
    tu: true, passion: "le pain aux noix",
    age: ["Quarante et un ans, dont vingt devant le four !", "J'ai quarante et un ans. Je me lève à quatre heures, ça conserve !"],
    family: ["J'ai deux enfants, Léo et Manon. Et ma femme, Claire, tient la caisse le samedi.", "Mes enfants préfèrent les croissants au pain. Je ne leur en veux pas."],
    home: ["J'habite au-dessus de la boulangerie. Pratique, le trajet fait douze marches."],
    plans: ["Ce soir je prépare la pâte, et au lit tôt : réveil à quatre heures.", "Le lundi, c'est fermé. Je vais pêcher au bord du canal."],
    food: ["Mon pain aux noix avec du fromage. Rien ne bat ça.", "Un bon jambon-beurre, sur une baguette tradition. Simple et parfait."],
    likes: ["La pêche, le lundi. Et le foot à la télé, quand je ne dors pas.", "Mon truc, c'est le pain aux noix. Et la pêche."],
    weather: ["Il fait un temps à manger de la soupe avec du bon pain.", "Quand il fait humide, la pâte lève plus vite. Alors moi, la météo, je la sens au fournil !"],
    joke: ["Tu sais ce que dit une baguette à une autre ? Rien, les baguettes ne parlent pas… mais elles croustillent !", "Mon pain est tellement bon que même les pigeons font la queue."],
    help: ["Si tu as faim, passe à la boutique, je te fais un prix.", "Je ne sais pas faire grand-chose à part le pain, mais dis toujours."],
    me: ["T'es un bon gars, toi. Passe à la boutique, je t'offre un croissant.", "Je t'aime bien. Tu poses des questions, c'est rare."],
    sad: ["Allez, ça va passer. Viens, je t'offre un pain au chocolat.", "Courage ! Un bon goûter, et ça ira mieux."],
    why: ["Pourquoi ? Parce que ! Comme dirait mon grand-père.", "Ça, faudrait demander à Samira, c'est elle la savante."],
    ok: ["Ça marche !", "D'accord, l'ami.", "Ah ouais, je vois."],
    knows: { nadia: "Nadia ? Elle travaille trop. Je lui garde toujours un croissant après sa garde.", samira: "Samira, c'était ma prof d'histoire ! Elle me fait encore peur, un peu.", luc: "C'est moi !" },
    special: [[/ (prix|combien|cher|coute|euros?) /, "La baguette, un euro vingt. Le croissant, un euro dix. Et pour toi, le sourire est gratuit !"],
      [/ (croissants?|baguettes?|pains?|patisseries?|gateaux?|chocolatine|pain au chocolat|brioche|tartes?|eclairs?) /, "Bien sûr ! Baguette, croissants, pains au chocolat, et le samedi mon pain aux noix. La baguette est à un euro vingt."],
      [/ (farine|four|fournil|recette|levain|pate) /, "Le secret, c'est le levain et le temps. Ma pâte repose toute la nuit."],
      [/ (cafe|terrasse) /, "Mon rêve, c'est un petit café juste à côté de la boulangerie, avec trois tables en terrasse."]],
    offTopic: ["{Sujet} ? Euh… je ne suis que boulanger, moi !", "{Sujet} ? Aucune idée, l'ami. Demande à Samira, elle sait tout.", "Tu me parles de {sujet} ? Moi, à part le pain, je n'y connais rien !"],
  },
  samira: {
    tu: false, passion: "les vieux livres",
    age: ["Soixante-sept ans, jeune homme. Et je n'en ai pas honte !", "J'ai soixante-sept ans. On ne demande pas son âge à une dame… mais je vous pardonne."],
    family: ["Mon mari, Ousmane, est décédé il y a cinq ans. J'ai une fille à Lyon et deux petits-enfants.", "Ma fille vit à Lyon. Mes petits-enfants viennent l'été."],
    home: ["J'habite la maison aux volets bleus, près du parc, depuis quarante ans."],
    plans: ["Ce soir, je relis un vieux livre sur Valmont.", "Samedi, j'organise une visite des vieilles rues. Vous êtes le bienvenu."],
    food: ["Le thiéboudienne de ma mère. Et le pain de Luc, évidemment.", "J'aime la cuisine de mon enfance, au Sénégal. Le mafé surtout."],
    likes: ["Les livres, l'histoire, et les gens qui posent des questions.", "J'aime me promener et deviner l'âge des maisons."],
    weather: ["Le temps ? Il y a cent ans, il a neigé en juin à Valmont. Alors aujourd'hui, ça va.", "Un temps parfait pour lire au parc."],
    joke: ["Un élève m'a dit un jour que l'histoire ne servait à rien. Il est devenu historien.", "Savez-vous pourquoi les livres d'histoire sont tristes ? Ils ont trop de problèmes… et de dates !"],
    help: ["Je peux vous aider pour l'histoire, la lecture ou les devoirs. Pour le reste, Nadia est plus utile.", "Dites-moi ce qui vous tracasse."],
    me: ["Vous me paraissez curieux et bien élevé. Ce sont deux qualités rares.", "Je vous trouve sympathique, jeune homme."],
    sad: ["Allons, ça passera. Tout passe, l'histoire me l'a appris.", "Venez marcher au parc avec moi, ça fait du bien de parler."],
    why: ["Pourquoi ? Toute bonne question commence par là.", "Il y a toujours une raison, il suffit de chercher dans l'histoire."],
    ok: ["Fort bien.", "Je vois.", "Entendu."],
    knows: { nadia: "Nadia ? J'ai eu ses parents comme élèves. C'est une fille en or.", luc: "Luc était mon élève. Pas très attentif, mais quel pain il fait aujourd'hui !", samira: "C'est moi-même !" },
    special: [[/ (histoire|autrefois|ancien|avant|siecle|guerre|marche aux chevaux) /, "Ce parc était un marché aux chevaux il y a cent ans. Et la rue principale s'appelait rue du Moulin."],
      [/ (livres?|lire|lecture|roman|lis) /, "Je lis tous les jours. En ce moment, un livre sur l'histoire des quartiers de France."],
      [/ (ecole|college|eleves?|devoirs|prof|enseign) /, "J'ai enseigné quarante ans au collège. Aujourd'hui j'aide les collégiens à faire leurs devoirs, le mercredi."],
      [/ (senegal|afrique|dakar) /, "Je suis née à Dakar. Je suis venue en France à vingt ans pour mes études."]],
    offTopic: ["{Sujet} ? Voilà une question que je ne me suis jamais posée.", "{Sujet} ? Je ne suis pas certaine de pouvoir vous répondre. Que voulez-vous savoir exactement ?", "Vous me parlez de {sujet} ? Je n'y connais pas grand-chose, j'en ai peur."],
  },
};
for (const r of RESIDENTS) {
  // Les champs de la fiche à part ; tout le reste rejoint les réponses par sujet (r.answers).
  const { tu, passion, knows, special, offTopic, plans, ...topics } = MORE[r.id];
  Object.assign(r, { tu, passion, knows, special, offTopic, plans });
  Object.assign(r.answers, topics);
}

// ------------------------------------------------------------------ lecture de la phrase
// Mots sans accents ni ponctuation, entourés d'espaces : « Comment tu t'appelles ? » -> " comment tu t appelles "
const words = (text) => " " + normalize(text).replace(/[^a-z0-9]+/g, " ").trim() + " ";
const STOP = new Set(("le la les l un une des de du d au aux a j je tu il elle on nous vous ils elles me m te t se s ma ta sa mon ton son "
  + "mes tes ses vos votre nos notre est es suis c ce ca cela quoi qui que qu quel quelle quels quelles comment pourquoi ou quand "
  + "combien et en dans pour sur avec pas ne n y fais fait faire peux peut veux sais connais connaissez penses pense pensez dis "
  + "aimes aime aimez parle parles parlez moi toi lui raconte racontez donc alors bien tres trop plus oui non hein bon ben euh "
  + "est-ce as avez sont etes connais-tu sais-tu t'as tas ya il-y-a si").split(" "));
const ARTICLES = new Set("le la les l un une du des au aux mon ton son ma ta sa mes tes ses votre vos".split(" "));
// Point de vue de l'habitant : « ton chien » devient « mon chien », et l'inverse.
const swap = (w, tu) => ({ ton: "mon", ta: "ma", tes: "mes", votre: "mon", vos: "mes", mon: tu ? "ton" : "votre",
  ma: tu ? "ta" : "votre", mes: tu ? "tes" : "vos", toi: "moi", moi: tu ? "toi" : "vous", te: "me", me: tu ? "te" : "vous" })[w.toLowerCase()] || w;

// Le sujet de la phrase, avec les mots du joueur : « tu connais le foot ? » -> « le foot ».
function topicOf(text, tu) {
  const toks = text.replace(/[?!.…;:,"«»()]/g, " ").split(/\s+|(?<=['’])/).filter(Boolean);
  const plain = toks.map((t) => normalize(t).replace(/['’]$/, ""));
  let i = plain.findIndex((t, k) => ARTICLES.has(t) && k + 1 < plain.length && !STOP.has(plain[k + 1]));
  if (i < 0) i = plain.findIndex((t) => !STOP.has(t));
  if (i < 0) return "";
  return toks.slice(i, i + 6).map((t) => swap(t, tu)).join(" ").replace(/(['’]) /g, "$1").trim();
}

// Ce que la phrase apprend sur le joueur, lu une seule fois pour le moteur local et pour Claude.
const BYE = / (au revoir|bonne (journee|soiree|nuit)|a plus|a bientot|a demain|ciao|bye|je dois y aller|je m en vais) /;
export function lirePhrase(text) {
  const w = words(text);
  const nm = text.match(/(?:je m['’ ]?appelle|mon (?:pré|pre)?nom (?:c['’ ]?est|est)|moi c['’ ]?est)\s+([A-Za-zÀ-ÿ-]{2,20})/i);
  const fact = text.match(/(?:je (?:suis|travaille|vis|habite|aime|adore|déteste|deteste)|j['’ ](?:aime|adore|habite))\b[^.!?]{3,60}/i);
  return {
    w,
    name: nm ? nm[1][0].toUpperCase() + nm[1].slice(1) : "",
    kind: / (idiot|imbecile|nul|con|conne|degage|ta gueule|moche|stupide|je te deteste|je vous deteste) /.test(w) ? "insult"
      : / (merci|sympa|gentil|gentille|genial|super|bravo|adorable|tu es (belle|beau|drole)|vous etes (belle|beau|drole)) /.test(w) ? "nice" : "",
    fact: fact ? fact[0] : "",
    bye: BYE.test(w),
  };
}

const INTENTS = [
  ["bye", BYE],
  ["insult", / (idiot|imbecile|nul|con|conne|degage|ta gueule|moche|stupide|je te deteste|je vous deteste) /],
  ["myname", / (je m appelle|mon (pre)?nom (c est|est)|moi c est) \S/],
  ["remember", / (souviens|rappelles|rappelez|on s est deja|on se connait|tu me connais|vous me connaissez) /],
  ["name", / (comment (tu t appelles|t appelles|vous vous appelez|tu t appel|tu t apelle)|t appelles comment|ton (pre)?nom|votre (pre)?nom|qui es tu|tu es qui|t es qui|vous etes qui|qui etes vous|c est quoi ton nom) /],
  ["age", / (quel age|ton age|votre age|tu as quel|t as quel|vous avez quel|tu as combien d annees|ne en|nee en) /],
  ["people", / (nadia|luc|samira) /],
  ["special", null],
  ["me", / (tu m aimes|tu me trouves|vous me trouvez|penses de moi|pense de moi|penses quoi de moi|pensez de moi|tu m apprecies) /],
  ["sad", / (je suis (triste|fatigue|fatiguee|malade|perdu|perdue|seul|seule|deprime)|j ai peur|je m ennuie|ca va pas|ca ne va pas|pas le moral) /],
  ["family", / (enfants?|famille|marie|mariee|mari|femme|epoux|copain|copine|celibataire|parents|frere|soeur|petits enfants) /],
  ["home", / (tu habites|vous habitez|tu vis ou|vous vivez ou|ta maison|votre maison|chez toi|chez vous|ton appart) /],
  ["where", / (ou est|ou se trouve|c est ou|ou il y a|comment (on va|aller|je vais)|ou je peux|ou trouver|je cherche) /],
  ["feel", / (ca va|comment tu vas|comment vas tu|comment allez vous|vous allez bien|tu vas bien|la forme|bien dormi|en forme) /],
  ["plans", / (ce soir|demain|ce week end|weekend|week end|vacances|tes projets|vos projets|apres le travail|lundi|samedi|dimanche) /],
  ["weather", / (meteo|il fait beau|il pleut|pluie|soleil|froid|chaud|neige|temps qu il fait|quel temps) /],
  ["job", / (travail|travailles|travaillez|metier|boulot|profession|dans la vie|tu bosses|ton job|emploi) /],
  ["now", / (en ce moment|tu fais quoi|qu est ce que tu fais|que fais tu|vous faites quoi|que faites vous|aujourd hui|maintenant|tu vas ou|vous allez ou) /],
  ["food", / (manger|mange|plat|cuisine|faim|repas|dessert|nourriture|gourmand) /],
  ["likes", / (tu aimes|vous aimez|t aimes|prefere|preferes|preferez|passion|loisirs?|hobby|temps libre|aimes faire|aimez faire|passe temps) /],
  ["news", / (quoi de neuf|des nouvelles|le quartier|ragots?|potins?|il se passe quoi|quoi de nouveau) /],
  ["joke", / (blague|drole|rigoler|rire|fais moi rire) /],
  ["life", / (raconte|ta vie|votre vie|histoire|parle moi de toi|parlez moi de vous|d ou (tu viens|venez vous)|qui es tu vraiment) /],
  ["help", / (aide|aider|conseil|besoin|probleme|tu peux m|vous pouvez m) /],
  ["thanks", / merci /],
  ["compliment", / (sympa|gentil|gentille|genial|super|bravo|adorable|j adore parler|tu es (belle|beau|drole)|vous etes (belle|beau|drole)) /],
  ["why", /^ pourquoi /],
  ["greet", / (bonjour|salut|coucou|bonsoir|hello|yo|hey|wesh) /],
  ["ok", /^ (oui|non|ok|okay|d accord|ah|ah bon|cool|bien|top|exactement|voila|je vois|moi aussi|moi non plus) $/],
];

// Le joueur parle de lui : l'habitant reprend ses mots.
const ABOUT_ME = [
  [/\bj['’ ]?(?:aime|adore) (?:bien )?(.+)/i, (x, r) => r.tu ? [`Tu aimes ${x} ? Je retiens ! Moi, c'est plutôt ${r.passion}.`, `Ah, ${x} ! Bon choix.`] : [`Vous aimez ${x} ? Je m'en souviendrai. Moi, ce sont plutôt ${r.passion}.`, `${cap(x)}, vraiment ? Voilà qui est intéressant.`]],
  [/\bje (?:deteste|déteste|n['’ ]?aime pas) (.+)/i, (x, r) => r.tu ? [`Tu n'aimes pas ${x} ? Chacun ses goûts !`] : [`Vous n'aimez pas ${x} ? Chacun ses goûts.`]],
  [/\bje travaille (.+)/i, (x, r) => r.tu ? [`Tu travailles ${x} ? Ça doit être intéressant. Ça te plaît ?`] : [`Vous travaillez ${x} ? Passionnant. Cela vous plaît ?`]],
  [/\bj['’ ]?habite (.+)/i, (x, r) => r.tu ? [`Tu habites ${x} ? Alors on se croisera souvent !`] : [`Vous habitez ${x} ? Alors nous serons voisins.`]],
  [/\bje suis (.+)/i, (x, r) => r.tu ? [`Tu es ${x} ? Je ne l'aurais pas deviné !`, `Ah, ${x} ! Raconte-moi.`] : [`Vous êtes ${x} ? Racontez-moi donc.`]],
];
// « parles de le foot » -> « parles du foot », « de un chien » -> « d'un chien ».
const grammar = (s) => s.replace(/\bde (le|les|au|aux|un|une) /g, (_, a) => ({ le: "du ", les: "des ", au: "du ", aux: "des ", un: "d'un ", une: "d'une " })[a]);
const cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : s;
const meToYou = (x, tu) => x.replace(/[.!?…]+$/, "").split(/\s+/).map((t) => swap(t, tu)).join(" ").trim();

// Réponse de l'habitant. understood=false : il n'a pas reconnu le sujet et répond de façon générale.
export function localReply(r, m, text, opening) {
  const A = r.answers;
  const nom = m.playerName ? " " + m.playerName : "";
  const f = (s) => s.replace(/\{nom\}/g, nom).replace(/ {2,}/g, " ");
  const say = (s, understood = true) => ({ text: f(s), understood });
  if (opening) {
    if (m.affinity < -10) return say(pick(r, "cold", r.tu ? ["Ah… c'est toi.", "Encore toi ? Qu'est-ce que tu veux ?"] : ["Ah… c'est vous.", "Encore vous ? Qu'est-ce que vous voulez ?"]));
    return say(pick(r, m.met ? "again" : "first", m.met ? A.again : A.first));
  }
  const w = words(text);
  for (const [intent, re] of INTENTS) {
    if (intent === "special") {
      const hit = r.special.find(([sre]) => sre.test(w));
      if (hit) return say(hit[1]);
      continue;
    }
    if (!re.test(w)) continue;
    switch (intent) {
      case "myname": {
        const e = r.gender === "f" ? "e" : "";
        return say(m.playerName ? pick(r, "nice", r.tu ? [`Enchanté${e}, ${m.playerName} !`, `${m.playerName}, je retiens. Ravi${e} de te connaître.`]
          : [`Enchanté${e}, ${m.playerName}.`, `${m.playerName}… je retiens. Ravi${e} de vous connaître.`]) : (r.tu ? "Enchanté !" : "Enchanté."));
      }
      case "people": {
        const who = ["nadia", "luc", "samira"].find((id) => w.includes(` ${id} `));
        return say(r.knows[who]);
      }
      case "now": {
        const h = new Date().getHours();
        return say(r.dayMe[h < 7 ? 3 : h < 12 ? 0 : h < 18 ? 1 : h < 22 ? 2 : 3]);
      }
      case "where": {
        const place = PLACES.find(([pre]) => pre.test(w));
        if (place) return say(place[1]);
        break;                                               // lieu inconnu : on cherche un autre sujet
      }
      case "plans": return say(r.plans[/ (ce soir|demain|apres le travail) /.test(w) ? 0 : 1]);
      case "bye": return say(pick(r, "bye", r.bye));
      default: {
        if (A[intent]) return say(pick(r, intent, A[intent]));
      }
    }
  }
  // La spécialité d'un autre habitant : on y renvoie le joueur.
  const expert = RESIDENTS.find((o) => o !== r && o.special.some(([sre]) => sre.test(w)));
  if (expert) return say(r.tu ? `Ça, c'est ${expert.first} qu'il faut aller voir. ${cap(expert.job)}, ${expert.gender === "f" ? "elle" : "il"} saura te répondre !`
    : `Pour cela, allez voir ${expert.first}. ${cap(expert.job)}, ${expert.gender === "f" ? "elle" : "il"} vous répondra mieux que moi.`);
  for (const [re, make] of ABOUT_ME) {
    const hit = text.match(re);
    if (hit) return say(pick(r, "aboutme", make(meToYou(hit[1], r.tu), r)));
  }
  const sujet = topicOf(text, r.tu);
  const question = /\?\s*$/.test(text) || /^ (combien|comment|pourquoi|quand|ou|qui|quel|quelle|quels|quelles|est ce|c est quoi|qu est|tu|vous|t as|as tu|avez vous|connais|sais|peux|pouvez) /.test(w);
  if (sujet && sujet.length < 50 && question) {
    return say(grammar(pick(r, "offTopic", r.offTopic).replace(/\{Sujet\}/g, cap(sujet)).replace(/\{sujet\}/g, sujet)), false);
  }
  return say(pick(r, "chat", A.chat), false);
}
