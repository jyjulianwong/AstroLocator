import { useAstro } from "../lib/AstroContext";
import { BODY_NAMES, OBJECTIVE_NAMES, lineName } from "../lib/format";
import { OBJECTIVES } from "../lib/types";

export function MethodPanel() {
  const { framework, chart } = useAstro();
  return (
    <article className="h-full space-y-6 overflow-y-auto p-4">
      <h2 className="text-xl">How this works</h2>

      <section className="prose-reading space-y-3">
        <h3 className="font-sans text-lg">What is calculated, and what is interpreted</h3>
        <p>
          <strong>Calculated:</strong> where each planet was in the sky at the moment you were born,
          and from that, the lines on Earth where a planet was rising, setting, or directly overhead
          or underfoot. A place's distance from each line is measured on the real shape of the Earth.
          These steps are astronomy and geometry. Given the same birth details, they give the same
          answer every time.
        </p>
        <p>
          <strong>Interpreted:</strong> what a line near a place is said to mean. These readings come
          from the traditional astrocartography literature and are written down as an editable list
          of rules. They are not scientifically validated, and they don't predict how life will go in
          any place. Treat the rankings as a structured way to explore a tradition, not as advice.
        </p>
        <p>
          The assistant, when it is on, only explains results the calculation already produced. It
          doesn't work out positions, distances or rankings.
        </p>
      </section>

      <section className="prose-reading space-y-2">
        <h3 className="font-sans text-lg">The four angles</h3>
        <ul className="list-disc pl-5">
          <li>Midheaven: the planet is highest in the sky, linked to career and public life.</li>
          <li>Lower midheaven: the planet is directly beneath you, linked to home and roots.</li>
          <li>Rising: the planet is on the eastern horizon, linked to identity.</li>
          <li>Setting: the planet is on the western horizon, linked to partnerships.</li>
        </ul>
      </section>

      <section className="prose-reading space-y-2">
        <h3 className="font-sans text-lg">Reading a ranking</h3>
        <p>
          Strength compares a place with the reference cities for your chart only: "Stronger than 96%
          of reference cities" means 96 of every 100 reference cities have weaker lines for that goal.
          It is not a probability. Influence fades with distance; the reading uses a decay of about{" "}
          {framework ? `${framework.decay.lambda_km} km` : "a few hundred kilometres"}, a modelling
          choice rather than an established range.
        </p>
        <p>
          Friction is shown separately from strength. A place can have strong supportive lines and
          challenging ones at once, and you should see both.
        </p>
      </section>

      {chart && (
        <section className="prose-reading">
          <h3 className="font-sans text-lg">Your chart</h3>
          <p className="tabular text-ink-soft">Reference: {chart.chart.chart_id}</p>
          <p className="text-ink-soft">
            The reference identifies this calculation (birth instant, ephemeris and engine version).
            It contains no place or name.
          </p>
        </section>
      )}

      {framework && (
        <section>
          <h3 className="text-lg">The interpretation rules</h3>
          <p className="prose-reading text-ink-soft">
            Version {framework.version}, status: {framework.status.replace("-", ", ")}. Fingerprint{" "}
            <span className="tabular">{framework.hash.slice(0, 12)}</span>.
          </p>
          {OBJECTIVES.map((objective) => (
            <details key={objective} className="mt-2">
              <summary className="cursor-pointer font-medium">{OBJECTIVE_NAMES[objective]}</summary>
              <ul className="rule-list mt-1">
                {framework.rules
                  .filter((r) => r.objective === objective)
                  .map((r) => (
                    <li key={r.id} className="py-1.5">
                      <span className="font-medium">{lineName(r.body, r.angle)}</span>{" "}
                      <span className={r.valence === "supportive" ? "text-lagoon-deep" : "text-madder-deep"}>
                        ({r.valence === "supportive" ? "supportive" : "friction"}, weight {r.weight})
                      </span>
                      <p className="font-serif text-ink-soft">{r.theme}</p>
                    </li>
                  ))}
              </ul>
            </details>
          ))}
          <p className="mt-2 text-xs text-ink-soft">
            Planets covered: {Object.values(BODY_NAMES).join(", ")}.
          </p>
        </section>
      )}

      <section className="prose-reading space-y-2">
        <h3 className="font-sans text-lg">Data and limits</h3>
        <p>
          Planet positions come from NASA JPL's DE440s ephemeris, checked against JPL Horizons and
          Swiss Ephemeris. Cities come from GeoNames (CC BY 4.0); place search uses Open-Meteo. Base
          maps are by OpenFreeMap and OpenStreetMap contributors. Positions are geocentric with no
          atmospheric refraction, as is standard for astrocartography.
        </p>
        <p>
          Birth times before 1970 depend on historical time zone records, which can be incomplete.
          When a date is affected, a warning appears next to your chart.
        </p>
      </section>
    </article>
  );
}
