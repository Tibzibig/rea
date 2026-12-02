// Strings for the signed-out pages, where the language selector lives.
import { getLanguage } from "./store.js";

const STRINGS = {
  en: {
    signIn: "Sign in",
    heroTitle: "Stories that glow long after the credits.",
    heroSub:
      "Thousands of original series and films. Watch anywhere. Cancel anytime.",
    emailPrompt: "Enter your email to create or restart your membership.",
    email: "Email address",
    start: "Get started",
    trending: "Trending now",
    faq: "Questions? We have answers.",
    reasons: "More reasons to join",
    footerQuestion: "Need help? Visit the help center.",
  },
  fr: {
    signIn: "Connexion",
    heroTitle: "Des histoires qui brillent bien après le générique.",
    heroSub:
      "Des milliers de séries et films originaux. Partout. Sans engagement.",
    emailPrompt:
      "Saisissez votre e-mail pour créer ou réactiver votre abonnement.",
    email: "Adresse e-mail",
    start: "Commencer",
    trending: "Tendances actuelles",
    faq: "Des questions ? Nous avons les réponses.",
    reasons: "Encore plus de raisons de s'abonner",
    footerQuestion: "Besoin d'aide ? Consultez le centre d'aide.",
  },
  es: {
    signIn: "Iniciar sesión",
    heroTitle: "Historias que brillan mucho después de los créditos.",
    heroSub:
      "Miles de series y películas originales. Donde quieras. Cancela cuando quieras.",
    emailPrompt: "Escribe tu email para crear o reiniciar tu membresía.",
    email: "Email",
    start: "Comenzar",
    trending: "Tendencias",
    faq: "¿Preguntas? Tenemos respuestas.",
    reasons: "Más motivos para unirte",
    footerQuestion: "¿Necesitas ayuda? Visita el centro de ayuda.",
  },
};

export const LANGUAGES = [
  ["en", "English"],
  ["fr", "Français"],
  ["es", "Español"],
];

export function t(key) {
  return STRINGS[getLanguage()]?.[key] ?? STRINGS.en[key];
}
