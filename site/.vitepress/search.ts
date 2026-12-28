const words = new Intl.Segmenter('ja', { granularity: 'word' })

export function tokenize(text: string) {
  return Array.from(words.segment(text))
    .filter(part => part.isWordLike)
    .map(part => part.segment.toLowerCase())
}
