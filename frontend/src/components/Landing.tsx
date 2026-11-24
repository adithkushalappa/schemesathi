"use client";

import { useRouter } from "next/navigation";
import MosaicPromptTemplate, {
  type MosaicPlan,
} from "./ui/mosaic-prompt-template";
import evalData from "../data/eval.json";
import { PENDING_KEY, type Pending } from "./Console";

const CORPUS = { "Welfare schemes": "schemes", "SEBI rules": "sebi" } as const;
const MODES = {
  "Hybrid + rerank": "hybrid+rerank",
  Hybrid: "hybrid",
  Dense: "dense",
} as const;

// Hand the question to /chat through sessionStorage (not the URL), so it runs exactly once.
function handOff(p: Pending) {
  try {
    sessionStorage.setItem(PENDING_KEY, JSON.stringify(p));
  } catch {}
}

// Real Recall@5 from the latest SEBI eval run, counted up like prices.
const recall = (config: string) =>
  Math.round(
    100 *
      (evalData.retrieval.find(
        (r) => r.config === config && r.variant === "structure",
      )?.["recall@5"] ?? 0),
  );

const PLANS: MosaicPlan[] = [
  {
    name: "Dense",
    price: recall("dense"),
    blurb: "Meaning-based search with bge-small embeddings. Finds paraphrases.",
    features: [
      "Matches “time limit” to “within 30 days”",
      "Fastest retrieval",
      "Weak on exact scheme names",
    ],
    cta: "Try dense",
  },
  {
    name: "Hybrid",
    price: recall("hybrid"),
    blurb:
      "BM25 keywords and dense vectors, merged with Reciprocal Rank Fusion.",
    features: [
      "Catches exact names like PMJJBY",
      "No score tuning needed",
      "One extra index lookup",
    ],
    cta: "Try hybrid",
  },
  {
    name: "Hybrid + rerank",
    price: recall("hybrid+rerank"),
    blurb:
      "Hybrid, then a cross-encoder re-reads the top 10 passages with your question.",
    features: [
      "Best ranking (highest MRR)",
      "Powers the “not found” gate",
      "Default for every answer",
    ],
    cta: "Ask a question",
    featured: true,
    badge: "Default",
  },
];

export default function Landing() {
  const router = useRouter();
  return (
    <MosaicPromptTemplate
      brand="SchemeSathi"
      accent="lime"
      headline={["Ask any scheme", "Get cited answers"]}
      prompts={[
        "Who is eligible for PM-KISAN and how much do farmers get?",
        "How can a poor household get a free LPG connection?",
        "What does Ayushman Bharat cover for people above 70?",
        "How much pension does Atal Pension Yojana pay?",
      ]}
      platforms={[
        { label: "Welfare schemes", icon: "spark" },
        { label: "SEBI rules", icon: "bars" },
      ]}
      models={Object.keys(MODES)}
      suggestions={[
        "Who is eligible for PM-KISAN?",
        "What is the premium and cover under PMJJBY?",
        "How do I get a free LPG connection under Ujjwala?",
        "What does PM-JAY cover for people above 70?",
      ]}
      featuresTitle="Built to be trusted"
      featuresLede="Every answer comes from official government documents, and every sentence points to the passage it came from."
      features={[
        {
          icon: "eye",
          title: "Cited, sentence by sentence",
          body: "Each claim carries a [n] that opens the exact passage and the official PDF.",
        },
        {
          icon: "chat",
          title: "Says when it doesn't know",
          body: "If the documents don't cover a question, a relevance gate answers “not found” instead of guessing.",
        },
        {
          icon: "window",
          title: "Official sources only",
          body: "Scheme guidelines, FAQs and factsheets from .gov.in sites, plus SEBI circulars.",
        },
        {
          icon: "code",
          title: "Hybrid retrieval",
          body: "Keyword and meaning-based search, fused, then reranked by a cross-encoder.",
        },
        {
          icon: "bolt",
          title: "Answers in seconds",
          body: "Groq serves the language model, with Gemini and Gemma as automatic fallbacks.",
        },
        {
          icon: "bars",
          title: "Measured, not guessed",
          body: "Recall, MRR and refusal accuracy come from a real evaluation run.",
        },
      ]}
      pricingLabel="Accuracy"
      pricingTitle="Search modes"
      pricingLede={`Recall@5 on ${evalData.n_questions} reviewed SEBI questions: how often the right passage is in the top five. The schemes corpus is not evaluated yet.`}
      plans={PLANS}
      currency=""
      yearlyDiscount={0}
      priceUnit={
        <>
          % Recall@5<small>SEBI eval, {evalData.generated.slice(0, 10)}</small>
        </>
      }
      footerNote="Answers from official documents. Not legal or financial advice."
      onSubmit={({ prompt, platform, model }) => {
        handOff({
          q: prompt,
          corpus: CORPUS[platform as keyof typeof CORPUS] ?? "schemes",
          mode: MODES[model as keyof typeof MODES] ?? "hybrid+rerank",
        });
        router.push("/chat");
      }}
      onGetStarted={() => router.push("/chat")}
      onPlanSelect={(plan) => {
        handOff({ mode: MODES[plan.name as keyof typeof MODES] ?? "hybrid+rerank" });
        router.push("/chat");
      }}
    />
  );
}
