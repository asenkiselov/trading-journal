import type { Provisional as State } from './types';

/** Named reasons the figures may still change (D-015, D9a-7). */
export function Provisional({ state }: { state: State | undefined }) {
  if (!state?.provisional) return null;
  return (
    <div
      data-testid="statistics-provisional"
      role="status"
      className="border-warn bg-warn-soft rounded-md border p-3 text-sm"
    >
      <p className="font-semibold">Provisional: these figures may still change.</p>
      <ul className="list-disc pl-5">
        {state.reasons.map((reason, index) => (
          <li key={index}>{reason}</li>
        ))}
      </ul>
    </div>
  );
}
