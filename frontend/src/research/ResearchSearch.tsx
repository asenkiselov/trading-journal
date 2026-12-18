/** A search box over research (API-P1-002, D10dc-2): every word must be in the latest version's
 * title or text. Enter searches; Clear shows everything again. */
import { useId, useState } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';

const WORDS = 10;
const LONGEST = 200;

/** The words searched for ('' when none) and the form that sets them. */
export function useResearchSearch(label: string) {
  const [typed, setTyped] = useState('');
  const [words, setWords] = useState('');
  const [error, setError] = useState<string | null>(null);
  const errorId = useId();
  const search = (event: React.FormEvent) => {
    event.preventDefault();
    const wanted = typed.trim().split(/\s+/).filter(Boolean);
    if (typed.trim().length > LONGEST) {
      setError(`Search for at most ${LONGEST} characters.`);
      return;
    }
    if (wanted.length > WORDS) {
      setError(`Search for 1 to ${WORDS} words.`);
      return;
    }
    setError(null);
    setWords(wanted.join(' '));
  };
  const clear = () => {
    setTyped('');
    setWords('');
    setError(null);
  };
  const form = (
    <form role="search" onSubmit={search} className="space-y-1">
      <div className="flex flex-wrap gap-2">
        <Input
          type="search"
          data-testid="research-search"
          aria-label={label}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? errorId : undefined}
          placeholder="Words to find"
          value={typed}
          onChange={(event) => {
            setTyped(event.target.value);
            setError(null);
          }}
          className="max-w-xs"
        />
        <Button type="submit" data-testid="research-search-go">
          Search
        </Button>
        {(words || typed) && (
          <Button
            variant="secondary"
            type="button"
            data-testid="research-search-clear"
            onClick={clear}
          >
            Clear
          </Button>
        )}
      </div>
      {error && (
        <p
          id={errorId}
          role="alert"
          data-testid="research-search-error"
          className="text-destructive text-sm"
        >
          {error}
        </p>
      )}
    </form>
  );
  return { words, form };
}

/** The list's query with the words, if any. */
export const withWords = (path: string, words: string) =>
  words ? `${path}&q=${encodeURIComponent(words)}` : path;

export function NothingFound({ words }: { words: string }) {
  return (
    <p data-testid="research-search-empty" className="text-muted-foreground text-sm">
      {`Nothing found for “${words}”.`}
    </p>
  );
}
