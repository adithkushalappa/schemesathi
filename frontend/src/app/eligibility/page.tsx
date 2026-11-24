"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import Frame from "../../components/Frame";
import { PixelIcon } from "../../components/ui/mosaic-prompt-template";
import { handOff } from "../../lib/handoff";
import { SCHEMES, type Profile, type Scheme, type Verdict } from "../../data/schemes";

const START: Profile = {
  age: 30,
  gender: "female",
  area: "rural",
  occupation: "farmer",
  ownsFarmland: false,
  poorHousehold: false,
  incomeTaxPayer: false,
  bankAccount: true,
  govtEmployee: false,
  daughterUnder10: false,
  widow: false,
  disability: false,
  scSt: false,
  pukkaHouse: true,
  hasLpg: true,
};

const FLAGS: [keyof Profile, string][] = [
  ["bankAccount", "Has a bank or post office account"],
  ["ownsFarmland", "Family owns farmland"],
  ["poorHousehold", "Poor household (BPL / ration card)"],
  ["pukkaHouse", "Family owns a pucca house"],
  ["hasLpg", "Household has an LPG connection"],
  ["daughterUnder10", "Has a daughter under 10"],
  ["incomeTaxPayer", "Pays income tax"],
  ["govtEmployee", "Government employee"],
  ["scSt", "SC / ST"],
  ["widow", "Widow"],
  ["disability", "Person with a disability"],
];

const VERDICT: Record<Verdict, string> = { likely: "Likely eligible", maybe: "Check details", no: "Probably not" };

function describe(p: Profile) {
  const bits = [
    `I am ${p.age} years old`,
    p.gender === "other" ? "" : p.gender,
    `living in a ${p.area} area`,
    `working as ${p.occupation.replace("_", " ")}`,
    ...FLAGS.filter(([k]) => p[k] === true).map(([, l]) => l.toLowerCase()),
  ].filter(Boolean);
  return bits.join(", ");
}

export default function EligibilityPage() {
  const router = useRouter();
  const [p, setP] = useState<Profile>(START);
  const [done, setDone] = useState(false);
  const set = <K extends keyof Profile>(k: K, v: Profile[K]) => setP((cur) => ({ ...cur, [k]: v }));

  const results = SCHEMES.map((s) => ({ s, ...s.check(p) })).sort(
    (x, y) => ["likely", "maybe", "no"].indexOf(x.verdict) - ["likely", "maybe", "no"].indexOf(y.verdict),
  );

  const askWhy = (s: Scheme) => {
    handOff({ q: `Am I eligible for ${s.name}? ${describe(p)}. Which conditions apply to me?`.slice(0, 500), corpus: "schemes" });
    router.push("/chat");
  };

  return (
    <Frame
      title="Which schemes fit me?"
      lede="Answer a few questions for a quick, indicative screen across 15 central schemes. Then ask SchemeSathi to check any result against the official rules, with citations."
    >
      <form
        className="sc-card sc-elig-form"
        onSubmit={(e) => {
          e.preventDefault();
          setDone(true);
        }}
      >
        <div className="sc-elig-grid">
          <label className="sc-field">
            <span>Age</span>
            <input type="number" min={0} max={110} value={p.age} onChange={(e) => set("age", Math.max(0, Math.min(110, +e.target.value || 0)))} />
          </label>
          <label className="sc-field">
            <span>Gender</span>
            <select value={p.gender} onChange={(e) => set("gender", e.target.value as Profile["gender"])}>
              <option value="female">Female</option>
              <option value="male">Male</option>
              <option value="other">Other</option>
            </select>
          </label>
          <label className="sc-field">
            <span>Where you live</span>
            <select value={p.area} onChange={(e) => set("area", e.target.value as Profile["area"])}>
              <option value="rural">Village / rural</option>
              <option value="urban">Town / city</option>
            </select>
          </label>
          <label className="sc-field">
            <span>Main work</span>
            <select value={p.occupation} onChange={(e) => set("occupation", e.target.value as Profile["occupation"])}>
              <option value="farmer">Farmer</option>
              <option value="artisan">Artisan / craftsperson</option>
              <option value="street_vendor">Street vendor</option>
              <option value="worker">Daily-wage / unorganised worker</option>
              <option value="business">Own business</option>
              <option value="salaried">Salaried job</option>
              <option value="other">Other / not working</option>
            </select>
          </label>
        </div>
        <fieldset className="sc-flags">
          <legend className="sc-sr">About your household</legend>
          {FLAGS.map(([k, label]) => (
            <label key={k} className="sc-check">
              <input type="checkbox" checked={p[k] as boolean} onChange={(e) => set(k, e.target.checked as never)} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        <div className="sc-elig-actions">
          <button className="sc-solid" type="submit">
            Show matching schemes
          </button>
          <span className="sc-muted">Nothing you enter leaves this page unless you press “Ask why”.</span>
        </div>
      </form>

      {done && (
        <section aria-label="Results" className="sc-results">
          <p className="sc-results-note">
            Indicative only: this checks the main published conditions. Use <b>Ask why</b> to have the official documents checked for your
            situation.
          </p>
          <ul className="sc-grid">
            {results.map(({ s, verdict, why }) => (
              <li key={s.id} className="sc-scheme" data-verdict={verdict}>
                <div className="sc-scheme-top">
                  <PixelIcon name={s.icon} />
                  <h2>{s.name}</h2>
                  <span className="sc-badge" data-verdict={verdict}>
                    {VERDICT[verdict]}
                  </span>
                </div>
                <p className="sc-scheme-short">{s.short}</p>
                <p className="sc-scheme-for">{why}</p>
                <div className="sc-scheme-actions">
                  <button className={verdict === "no" ? "sc-ghost" : "sc-solid"} onClick={() => askWhy(s)}>
                    Ask why
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Frame>
  );
}
