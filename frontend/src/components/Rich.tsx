/** Text with its web links clickable (the R&D bot lists its sources as plain URLs). */
export function Rich({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/[^\s<>"')]+)/g);
  return (
    <p className="mt-1 whitespace-pre-line break-words text-ink-2">
      {parts.map((part, i) => (/^https?:\/\//.test(part)
        ? <a key={i} className="text-pen underline" href={part} target="_blank" rel="noreferrer">{part.replace(/^https?:\/\/(www\.)?/, '').slice(0, 60)}</a>
        : <span key={i}>{part}</span>))}
    </p>
  );
}
