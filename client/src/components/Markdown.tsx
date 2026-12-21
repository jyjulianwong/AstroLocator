import { renderMarkdown } from "@a2ui/markdown-it";
import { useEffect, useState } from "react";

interface Props {
  text: string;
  /** Called with n when a [n] citation marker is clicked. */
  onCite?: (n: number) => void;
}

/**
 * Assistant replies: Markdown through A2UI's sanitising renderer (DOMPurify). Citation
 * markers like [2] become buttons afterwards; the only HTML we add ourselves is those digits.
 */
export function Markdown({ text, onCite }: Props) {
  const [html, setHtml] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    renderMarkdown(text).then((rendered) => live && setHtml(rendered));
    return () => {
      live = false;
    };
  }, [text]);

  // Until the sanitising renderer resolves, show the text escaped. Citations become buttons
  // only after that, so nothing the model wrote is ever inserted as HTML unsanitised.
  const base = html ?? escapeText(text);
  const withCitations = base.replace(
    /\[(\d{1,2})\]/g,
    (_, n: string) =>
      `<button type="button" class="cite" data-cite="${n}" aria-label="Show evidence ${n}">${n}</button>`,
  );
  return (
    <div
      className="prose-chat"
      onClick={(event) => {
        const target = (event.target as HTMLElement).closest<HTMLElement>("[data-cite]");
        if (target && onCite) onCite(Number(target.dataset.cite));
      }}
      dangerouslySetInnerHTML={{ __html: withCitations }}
    />
  );
}

function escapeText(text: string): string {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
