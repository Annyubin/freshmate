const assets: [RegExp, string, string][] = [
  [/BANANA|바나나/i, "banana", "과일"],
  [/CARROT|당근/i, "carrot", "채소"],
  [/CUCUMBER|오이/i, "cucumber", "채소"],
  [/ORANGE|오렌지/i, "orange", "과일"],
  [/POTATO|감자/i, "potato", "채소"],
];

export function productAsset(name = "") {
  const match = assets.find(([pattern]) => pattern.test(name));
  return match ? { src: `/products/${match[1]}.svg`, category: match[2] } : null;
}
