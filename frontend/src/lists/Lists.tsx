import { NameList } from './NameList';

/** The names the user picks from: setups, and what a review records. */
export function Lists() {
  return (
    <section aria-labelledby="lists-heading">
      <h2 id="lists-heading" className="mb-3 text-2xl font-semibold tracking-tight">
        Lists
      </h2>
      <div className="grid gap-6 xl:grid-cols-3">
        <NameList
          url="/api/setups"
          prefix="setup"
          title="Setups"
          addLabel="New setup"
          empty="No setups yet. Add the ones you trade."
        />
        <NameList
          url="/api/exit-reasons"
          prefix="exit-reason"
          title="Exit reasons"
          addLabel="New exit reason"
          empty="No exit reasons."
        />
        <NameList
          url="/api/mistake-tags"
          prefix="mistake-tag"
          title="Mistake tags"
          addLabel="New mistake tag"
          empty="No mistake tags."
        />
      </div>
    </section>
  );
}
