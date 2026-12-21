/** Starter questions that fit the panel the person is looking at. */
export function suggestionsFor(pathname: string): string[] {
  if (pathname.startsWith("/city") || pathname.startsWith("/place")) {
    return [
      "Why does this place rank the way it does?",
      "What are the downsides of living here?",
      "Which of my goals does this place suit best?",
    ];
  }
  if (pathname.startsWith("/compare")) {
    return ["Why do these places differ?", "Which one balances career and love better?"];
  }
  if (pathname.startsWith("/map")) {
    return ["Explain my strongest planetary lines in simple language", "What does Venus setting mean?"];
  }
  if (pathname.startsWith("/ranking")) {
    return [
      "Find somewhere that balances career and relationships",
      "What if I put family ahead of career?",
    ];
  }
  return [
    "Where does my chart point for career?",
    "Which places balance career and relationships?",
    "Explain my strongest planetary lines",
  ];
}
