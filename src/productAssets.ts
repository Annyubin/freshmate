const assets: [RegExp, string, string][] = [
  [/BANANA|바나나/i, "banana", "과일"],
  [/CARROT|당근/i, "carrot", "채소"],
  [/CUCUMBER|오이/i, "cucumber", "채소"],
  [/ORANGE|오렌지/i, "orange", "과일"],
  [/POTATO|감자/i, "potato", "채소"],
];

export function productPhoto(name = "", category = "") {
  const match = assets.find(([pattern]) => pattern.test(name));
  if (match) return `/category-photos/${match[1]}.png`;
  const label = `${category} ${name}`.toUpperCase();
  if (/EGG/.test(label)) return "/category-photos/eggs.png";
  if (/DELI|CHEESE|CHEESES/.test(label)) return "/category-photos/deli.png";
  if (/DAIRY|MILK|YOGURT|CREAM/.test(label)) return "/category-photos/dairy.png";
  return "/category-photos/produce.png";
}

export function productAsset(name = "") {
  const match = assets.find(([pattern]) => pattern.test(name));
  return match ? { src: `/category-photos/${match[1]}.png`, category: match[2] } : null;
}
