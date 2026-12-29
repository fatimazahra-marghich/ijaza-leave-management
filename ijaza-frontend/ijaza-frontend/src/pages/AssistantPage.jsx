import { useEffect, useRef, useState } from "react";
import api from "../api/axios";
import MainLayout from "../components/MainLayout";
import { useLanguage } from "../context/LanguageContext";

const MIN = 3;
const MAX = 500;
const CODES_ERREUR = ["index_vide", "cle_absente", "limite_atteinte", "llm_indisponible"];

function Sources({ sources, t }) {
  return (
    <div className="mt-4 border-t border-slate-100 dark:border-slate-700 pt-3">
      <p className="text-xs font-semibold text-slate-500 dark:text-slate-400">{t("assistantSources")}</p>
      <ul className="mt-2 space-y-2">
        {sources.map((s) => (
          <li key={s.ref}>
            <details className="rounded-xl border border-[#00efff]/40 dark:border-slate-700 px-3 py-2 text-xs">
              <summary className="cursor-pointer break-words font-medium text-[#0097ff] dark:text-[#00efff]">
                <bdi>[{s.ref}] {s.source}</bdi>, {t("assistantPage")} {s.page}
              </summary>
              <p dir="auto" className="mt-2 whitespace-pre-line leading-relaxed text-slate-600 dark:text-slate-300">
                {s.extrait}
              </p>
            </details>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function AssistantPage() {
  const { t } = useLanguage();
  const [question, setQuestion] = useState("");
  const [echanges, setEchanges] = useState([]);
  const [chargement, setChargement] = useState(false);
  const finRef = useRef(null);

  useEffect(() => {
    if (echanges.length) finRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [echanges]);

  const texte = question.trim();
  const valide = texte.length >= MIN && texte.length <= MAX;

  async function envoyer(e) {
    e.preventDefault();
    if (!valide || chargement) return;

    const id = Date.now();
    const completer = (ajout) =>
      setEchanges((liste) => liste.map((x) => (x.id === id ? { ...x, ...ajout } : x)));

    setEchanges((liste) => [...liste, { id, question: texte }]);
    setQuestion("");
    setChargement(true);
    try {
      const { data } = await api.post("/assistant/ask/", { question: texte });
      completer({ reponse: data });
    } catch (err) {
      const data = err.response?.data;
      const code = err.response?.status === 429 ? "limite_atteinte" : data?.code;
      const message = CODES_ERREUR.includes(code)
        ? t(`assistantErr_${code}`)
        : data?.question?.[0] || t("assistantErr_reseau");
      completer({ erreur: message });
    } finally {
      setChargement(false);
    }
  }

  function surTouche(e) {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) envoyer(e);
  }

  return (
    <MainLayout>
      <div className="mx-auto max-w-4xl space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#3c0038] dark:text-white lg:text-3xl">
            {t("assistant")}
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">{t("assistantIntro")}</p>
        </div>

        <p
          role="note"
          className="rounded-2xl border border-amber-200 dark:border-amber-800 bg-amber-50 dark:bg-amber-950/60 px-4 py-3 text-sm font-medium text-amber-800 dark:text-amber-200"
        >
          {t("assistantDisclaimer")}
        </p>

        <div aria-live="polite" className="space-y-6">
          {echanges.map((x) => (
            <div key={x.id} className="space-y-3">
              <p
                dir="auto"
                className="ms-auto w-fit max-w-[85%] whitespace-pre-line break-words rounded-2xl bg-[#93003f] px-4 py-3 text-sm text-white"
              >
                {x.question}
              </p>

              {x.reponse && (
                <div className="rounded-2xl border border-[#00efff]/30 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm">
                  <p dir="auto" className="whitespace-pre-line break-words text-sm leading-relaxed text-slate-800 dark:text-slate-100">
                    {x.reponse.answer}
                  </p>
                  {x.reponse.sources.length > 0 && <Sources sources={x.reponse.sources} t={t} />}
                </div>
              )}

              {x.erreur && (
                <p
                  role="alert"
                  className="rounded-2xl border border-red-200 dark:border-red-900 bg-red-50 dark:bg-red-950/60 px-4 py-3 text-sm text-red-700 dark:text-red-300"
                >
                  {x.erreur}
                </p>
              )}

              {!x.reponse && !x.erreur && (
                <p className="text-sm text-slate-500 dark:text-slate-400">{t("assistantLoading")}</p>
              )}
            </div>
          ))}
          <div ref={finRef} />
        </div>

        <form
          onSubmit={envoyer}
          className="rounded-2xl border border-[#00efff]/30 dark:border-slate-800 bg-white dark:bg-slate-900 p-5 shadow-sm"
        >
          <label htmlFor="question" className="text-sm font-semibold text-[#3c0038] dark:text-slate-100">
            {t("assistantQuestion")}
          </label>
          <textarea
            id="question"
            dir="auto"
            rows={3}
            maxLength={MAX}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={surTouche}
            placeholder={t("assistantPlaceholder")}
            aria-describedby="question-aide"
            className="mt-2 w-full resize-none rounded-xl border border-slate-200 p-3 text-sm text-slate-800 placeholder:text-slate-400 focus:border-[#0097ff] focus:outline-none focus:ring-2 focus:ring-[#0097ff]/20"
          />
          <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
            <p id="question-aide" className="text-xs text-slate-500 dark:text-slate-400">
              {t("assistantPrivacy")} <bdi>({question.length}/{MAX})</bdi>
            </p>
            <button
              type="submit"
              disabled={!valide || chargement}
              className="rounded-xl bg-[#93003f] px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#3c0038] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {t("assistantSend")}
            </button>
          </div>
        </form>
      </div>
    </MainLayout>
  );
}
