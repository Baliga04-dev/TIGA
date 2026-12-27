import { motion } from "framer-motion";
import { MapPin } from "@phosphor-icons/react";
import { DemoBar, spring } from "../shared/ui";
import { useJson } from "../shared/useJson";
import { Flower, Footer, Pic, SHOP, type Service } from "./parts";

/* A page about one service, the way people search for it: "bridal makeup in Indiranagar". It is the example for shops
   whose whole site is one page. The times come from the same list as the salon's main page. */

const HOME = `${import.meta.env.BASE_URL}mallige-salon/`;
const BOOK_TRIAL = `${HOME}?add=b-trial#book`;

const STEPS = [
  { when: "Three weeks before", id: "b-trial", title: "The trial",
    text: "Bring the saree, the jewellery and a photo of a look you like. Lakshmi does your hair and make-up in full, you wear it home, and tell us what to change." },
  { when: "The evening before", id: "b-mehndi", title: "Mehndi",
    text: "Both hands, front and back, to the elbow. Keep the evening free afterwards: the colour deepens the longer you leave it on." },
  { when: "The morning", id: "b-saree", title: "Hair, make-up and draping",
    text: "In the order that keeps the saree crisp: hair, face, then the drape in your style, Mysore, Coorg or Nivi. The jasmine goes in last, fresh from that morning." },
];

const QUESTIONS = [
  ["Do you come to the wedding hall?", "Yes, anywhere in Bengaluru. Tell us the hall and the muhurtham time at the trial, and we plan the morning backwards from it."],
  ["My skin reacts to things. What do you use?", "Tell us before the trial. We test on your jaw first and use the same products on the day, so nothing is new on the morning."],
  ["Can you do my mother and sister too?", "Yes. Tell us how many at the trial, so a second pair of hands comes along and nobody is rushed."],
  ["What if I don't like the trial?", "Then we do it again another day, before you decide anything."],
];

export default function Bridal() {
  const [menu] = useJson<{ services: Service[] }>("mallige-services.json");
  const minutes = (id: string) => (menu.status === "ok" ? menu.data.services.find((s) => s.id === id)?.minutes : undefined);

  return (
    <div>
      <DemoBar shop={SHOP} />
      <header className="sticky top-0 z-20 border-b border-line bg-ground/90 backdrop-blur-md">
        <div className="page flex h-16 items-center justify-between gap-6">
          <a href={HOME} className="flex items-center gap-2 font-display text-[1.7rem] italic leading-none">
            <Flower className="h-7 w-7 text-field" /> Mallige
          </a>
          <nav aria-label="Salon pages" className="hidden md:block">
            <ul className="flex items-center gap-7 text-[15px]">
              {[["#services", "All services"], ["#stylists", "Stylists"], ["#visit", "Visit"]].map(([h, l]) => (
                <li key={h}><a href={HOME + h} className="underline-offset-8 hover:underline">{l}</a></li>
              ))}
            </ul>
          </nav>
          <a href={BOOK_TRIAL} className="btn-accent min-h-[40px] shrink-0 whitespace-nowrap px-4 py-1.5">Book a trial</a>
        </div>
      </header>

      <main>
        <section className="page grid items-center gap-10 pb-16 pt-10 md:pt-14 lg:grid-cols-[1.1fr_0.9fr] lg:gap-16 lg:pb-24">
          <motion.div initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={spring}>
            <h1 className="text-5xl leading-[1.02] md:text-7xl">Bridal makeup in Indiranagar</h1>
            <p className="mt-6 max-w-[48ch] text-lg leading-relaxed text-soft md:text-xl">
              One person looks after you from the trial to the wedding morning: hair, make-up, mehndi and draping. You see
              the whole look three weeks before, so the day itself holds no surprises.
            </p>
            <div className="mt-9 flex flex-wrap gap-3">
              <a href={BOOK_TRIAL} className="btn-accent px-7 text-lg">Book a trial</a>
              <a href="#days" className="btn-line px-6 text-lg">See how it goes</a>
            </div>
          </motion.div>
          <motion.div className="grid grid-cols-2 gap-4" initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }}
            transition={{ ...spring, delay: 0.1 }}>
            <Pic name="jasmine-hair" eager sizes="(min-width: 1024px) 22vw, 50vw" alt="Long hair, seen from behind, with a string of jasmine and a rose pinned in"
              className="aspect-[3/4] w-full rounded-[1.5rem] object-cover" />
            <Pic name="mehndi" sizes="(min-width: 1024px) 22vw, 50vw" alt="Fine henna patterns on the back of a hand"
              className="mt-14 aspect-[3/4] w-full rounded-[1.5rem] object-cover" />
          </motion.div>
        </section>

        <section id="days" aria-labelledby="days-title" className="bg-tint">
          <div className="page py-20 md:py-24">
            <h2 id="days-title" className="max-w-[18ch] text-4xl md:text-6xl">Three visits, none of them rushed</h2>
            <ol className="mt-12 divide-y divide-line border-y border-line">
              {STEPS.map((s) => (
                <li key={s.id} className="grid gap-x-10 gap-y-2 py-7 md:grid-cols-[13rem_minmax(0,1fr)_7rem] md:items-baseline">
                  <p className="text-[15px] text-soft">{s.when}</p>
                  <div>
                    <h3 className="font-display text-3xl italic">{s.title}</h3>
                    <p className="mt-2 max-w-[58ch] text-lg leading-relaxed text-soft">{s.text}</p>
                  </div>
                  <p className="text-sm tabular-nums text-soft md:text-right">
                    {s.id === "b-saree" ? "Planned at the trial" : minutes(s.id) ? `${minutes(s.id)} minutes` : "\u00a0"}
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section aria-labelledby="who-title" className="bg-field text-on-field">
          <div className="page grid gap-x-14 gap-y-6 py-20 md:py-24 lg:grid-cols-[0.8fr_1.2fr] lg:items-baseline">
            <h2 id="who-title" className="text-4xl md:text-5xl">Lakshmi does the brides</h2>
            <p className="max-w-[56ch] text-lg leading-relaxed text-on-field/85">
              Fourteen years in the chair. She does your trial and she is the one who turns up on the morning, so nobody
              has to explain your look twice. She is off on Thursdays; everything else is in the diary.
            </p>
          </div>
        </section>

        <section aria-labelledby="ask-title" className="page grid gap-10 py-20 md:py-24 lg:grid-cols-[0.8fr_1.2fr] lg:gap-14">
          <h2 id="ask-title" className="text-4xl md:text-5xl">What brides ask first</h2>
          <dl className="divide-y divide-line border-y border-line">
            {QUESTIONS.map(([q, a]) => (
              <div key={q} className="py-6">
                <dt className="text-xl font-medium">{q}</dt>
                <dd className="mt-2 max-w-[60ch] text-[17px] leading-relaxed text-soft">{a}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="near-title" className="bg-tint">
          <div className="page grid items-center gap-10 py-20 md:grid-cols-[1.1fr_0.9fr]">
            <div>
              <h2 id="near-title" className="text-4xl md:text-5xl">Five minutes from Indiranagar metro</h2>
              <p className="mt-5 flex max-w-[52ch] items-start gap-3 text-lg"><MapPin size={24} className="mt-1 shrink-0" aria-hidden />
                100 Feet Road, first floor, above the pharmacy, Bengaluru 560038. Brides come from Domlur, HAL and Ulsoor for the trial; on the
                day we come to you.</p>
              <a href={BOOK_TRIAL} className="btn-accent mt-8 px-7 text-lg">Book a trial</a>
            </div>
            <Pic name="salon-floor" sizes="(min-width: 768px) 40vw, 100vw" alt="A bright salon with styling chairs, mirrors and a wooden floor"
              className="aspect-[4/3] w-full rounded-[1.5rem] object-cover" />
          </div>
        </section>
      </main>
      <Footer />
    </div>
  );
}
